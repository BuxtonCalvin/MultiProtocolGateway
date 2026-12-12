# Description: PostgreSQL integration test for the TimescaleDB scale-conversion flow (skipped unless MPG_TEST_PG_URL is set).
# File: test_timescale_scale_conversion_pg.py
#
# Copyright 2026 Kevin Burke
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://apache.org
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Integration test for the scale-conversion flow against a real PostgreSQL.

Skipped unless ``MPG_TEST_PG_URL`` is set, for example::

    MPG_TEST_PG_URL=postgresql+psycopg2://postgres:pw@localhost/mpg pytest pytests/test_timescale_scale_conversion_pg.py

Plain PostgreSQL is enough: the tables are ordinary tables and ``show_chunks`` is shimmed to return no chunks.  What this proves
is the real SQL: the detection hook in ``_ensure_columns_for_metrics``, the persisted state table, ALTER COLUMN TYPE ... USING,
the protocol-scoped narrow UPDATE, the catalog update, atomic rollback on failure and idempotency.  What it cannot prove is
TimescaleDB-specific behavior (compressed chunks, continuous aggregates, ``convert_to_rowstore``); test that on a copy of a
real database before relying on it.
"""

# pyright: strict
# pyright: reportPrivateUsage=false
# White-box testing of the manager and bridge internals is the point of these tests, not a bug.

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, cast

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine, RootTransaction
from sqlalchemy.orm import Session, sessionmaker

from classes.timescale_scale_conversion import (
    DEFERRED,
    DONE,
    PENDING,
    ScaleChange,
    ScaleConversionManager,
)
from classes.transports.timescaledb import MigrationGate, timescaledb

if TYPE_CHECKING:
    from classes.transports.timescaledb import HyperTableManager, RollupManager

PG_URL: str | None = os.environ.get("MPG_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="MPG_TEST_PG_URL not set")

WIDE: str = "device_metrics_wide__eg4_18kpv"

SCHEMA: str = """
DROP TABLE IF EXISTS narrow_scale_registry, scale_conversion_state, device_metrics_wide__eg4_18kpv, device_metrics_wide__my_custom_map, device_metrics_narrow, device_info, metric_catalog, protocol_registry CASCADE;
CREATE TABLE protocol_registry (protocol_id serial PRIMARY KEY, protocol_name text UNIQUE NOT NULL, wide_table_name text,
    metric_count int DEFAULT 0, rollup_setup_complete boolean DEFAULT false, updated_at timestamptz DEFAULT now());
CREATE TABLE metric_catalog (catalog_id serial PRIMARY KEY, protocol_id int NOT NULL REFERENCES protocol_registry, metric_name text NOT NULL,
    clean_column_name text NOT NULL, data_type text NOT NULL DEFAULT 'double precision', unit_mod double precision, notes text,
    created_at timestamptz DEFAULT now(), UNIQUE (protocol_id, metric_name), UNIQUE (protocol_id, clean_column_name));
CREATE TABLE device_info (device_info_id serial PRIMARY KEY, protocol_id int REFERENCES protocol_registry);
CREATE TABLE device_metrics_narrow (m_time timestamptz NOT NULL, device_info_id int NOT NULL, metric_name text NOT NULL,
    metric_value double precision, metric_ascii text, PRIMARY KEY (m_time, device_info_id, metric_name));
CREATE TABLE device_metrics_wide__eg4_18kpv (m_time timestamptz NOT NULL, device_info_id int NOT NULL, PRIMARY KEY (m_time, device_info_id));
CREATE OR REPLACE FUNCTION show_chunks(t regclass) RETURNS SETOF regclass LANGUAGE sql AS 'SELECT NULL::regclass WHERE false';
INSERT INTO protocol_registry (protocol_name, wide_table_name) VALUES ('eg4_18kpv', 'device_metrics_wide__eg4_18kpv'), ('lxp_other', 'device_metrics_wide__lxp_other');
INSERT INTO device_info (protocol_id) VALUES (1), (2);
"""

BIG: dict[str, float] = {"epv1_all": 1.0, "eload_all": 1.0, "vbat": 1.0}   # numeric metrics of a >160-metric protocol, per the OLD map
LISTED_BIG: set[str] = {"epv1_all", "eload_all"}                           # the metrics the project documented a scale change for


def recognize_big(manager: ScaleConversionManager) -> None:
    """Pretend protocols/scale_history.json lists the test protocol ``eg4_big``: only listed protocols are ever converted."""
    manager._history = {"eg4_big": {metric: ScaleChange(1.0, 0.1) for metric in LISTED_BIG}}


class FakeTimescaleManagers:
    """Stands in for the HyperTableManager and RollupManager calls that need TimescaleDB itself, and records them."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.fail_refresh: set[str] = set()                # views whose refresh should raise

    def pause_compression_job_for_table(self, session: Session, table: str) -> list[int]:
        self.calls.append(f"pause:{table}")
        return []

    def resume_compression_job_for_table(self, session: Session, job_ids: list[int]) -> None:
        return None

    def set_lock_timeout(self, session: Session, value: str) -> None:
        return None

    def get_dynamic_settings_helper(self) -> dict[str, str]:
        return {"lock_timeout": "5s"}

    def drop_protocol_rollup(self, session: Session, view_names: list[str]) -> None:
        self.calls.append("drop_rollups")

    def mark_rollup_setup_complete_helper(self, protocol: str, complete: bool) -> None:
        return None

    def add_wide_rollup(self, protocol: str, table: str, force: bool = False) -> None:
        self.calls.append("add_wide_rollup")

    def refresh_view_range(self, view: str, start: datetime, end: datetime) -> None:
        self.calls.append(f"refresh:{view}")
        if view in self.fail_refresh:
            message: str = f"refresh of {view} failed"
            raise RuntimeError(message)


@dataclass
class Harness:
    """The bridge under test plus the doubles and records around it."""

    bridge: timescaledb
    fake: FakeTimescaleManagers
    sent: list[tuple[str, str, int]] = field(default_factory=lambda: [])

    @property
    def manager(self) -> ScaleConversionManager:
        return self.bridge.scale_conversion


class RecordingScaleManager(ScaleConversionManager):
    """The real manager with only its push notifications captured; every SQL statement is real."""

    def __init__(self, bridge: timescaledb, sent: list[tuple[str, str, int]]) -> None:
        super().__init__(bridge)
        self._sent: list[tuple[str, str, int]] = sent

    def _send(self, message: str, title: str, priority: int = 0) -> None:
        self._sent.append((title, message, priority))

    def _start_reminder_thread(self) -> None:
        return None


def do_nothing_for_table(table_name: str) -> None:
    return None


@pytest.fixture()
def harness(monkeypatch: pytest.MonkeyPatch) -> Iterator[Harness]:
    assert PG_URL is not None
    engine: Engine = create_engine(PG_URL)
    with engine.begin() as connection:
        connection.execute(text(SCHEMA))
    bridge: timescaledb = object.__new__(timescaledb)
    bridge._log = logging.getLogger("test.scale_conversion_pg")
    bridge._closed = True                                             # the stub is never close()d; keeps __del__ quiet
    bridge.engine = engine
    bridge.SessionFactory = sessionmaker(bind=engine)
    bridge._reconnect_lock = threading.RLock()
    bridge.tsdb_connected = True
    bridge.schema_lock = threading.RLock()
    bridge.protocol_metric_mappings = {}
    bridge.migration_in_progress = MigrationGate()
    fake: FakeTimescaleManagers = FakeTimescaleManagers()
    bridge.hypertable_mgr = cast("HyperTableManager", fake)
    bridge.rollup_mgr = cast("RollupManager", fake)
    monkeypatch.setattr(bridge, "_cache_wide_table_columns", do_nothing_for_table)
    monkeypatch.setattr(bridge, "sync_single_table_schema", do_nothing_for_table)
    result: Harness = Harness(bridge, fake)
    bridge.scale_conversion = RecordingScaleManager(bridge, result.sent)
    yield result
    engine.dispose()


def ensure_columns(bridge: timescaledb, unit: float) -> bool:
    """Run the real schema registration for the two wide metrics at the given unit scale."""
    return bridge._ensure_columns_for_metrics([("epv1_all", "UINT", unit, "note"), ("eload_all", "UINT", unit, "note")], WIDE, "eg4_18kpv")


def query(bridge: timescaledb, sql: str, **parameters: object) -> list[tuple[Any, ...]]:
    with bridge.SessionFactory() as session:
        return [tuple(row) for row in session.execute(text(sql), parameters).fetchall()]


def column_type(bridge: timescaledb, column: str) -> str:
    return str(query(bridge, "SELECT data_type FROM information_schema.columns WHERE table_name = :t AND column_name = :c", t=WIDE, c=column)[0][0])


def wait_until_finished(manager: ScaleConversionManager) -> dict[str, Any]:
    for _ in range(200):
        if manager.progress()["finished"]:
            break
        time.sleep(0.05)
    return manager.progress()


def install_legacy_wide_data(bridge: timescaledb) -> None:
    """An existing user: columns created under the old map (unit 1), with history stored as tenths."""
    assert ensure_columns(bridge, 1.0)
    assert column_type(bridge, "epv1_all") == "bigint"
    with bridge.SessionFactory() as session:
        session.execute(text("INSERT INTO device_metrics_wide__eg4_18kpv (m_time, device_info_id, epv1_all, eload_all) VALUES (now(), 1, 12345, 500), (now() - interval '1 h', 1, 12000, 400)"))
        session.execute(text("""INSERT INTO device_metrics_narrow VALUES
            (now(), 1, 'epv1_all', 12345, NULL), (now(), 1, 'eload_all', 500, NULL), (now(), 1, 'status', 0, 'ok'),
            (now(), 2, 'epv1_all', 777, NULL)"""))               # device 2 belongs to ANOTHER protocol with the same metric name
        session.commit()


# --------------------------------------------------------------------------------------------- wide protocols
def test_full_flow_detect_compat_convert(harness: Harness) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    install_legacy_wide_data(bridge)

    # the CSV changes to 0.1: detection must NOT alter the column or the catalog
    assert ensure_columns(bridge, 0.1)
    assert column_type(bridge, "epv1_all") == "bigint"
    assert query(bridge, "SELECT unit_mod, data_type FROM metric_catalog WHERE clean_column_name = 'epv1_all'")[0] == (1.0, "BIGINT")
    assert manager.overall_state() == PENDING
    assert query(bridge, "SELECT status, column_count FROM scale_conversion_state")[0] == (PENDING, 2)   # persisted
    assert bridge.protocol_metric_mappings["eg4_18kpv"]["epv1_all"] == ("epv1_all", "BIGINT")

    # the compat write path converts to the stored scale
    wide: dict[str, Any]
    narrow: dict[str, Any]
    wide, narrow = bridge._process_raw_metrics({"epv1_all": 1234.6}, "eg4_18kpv")
    assert wide["epv1_all"] == 12346 and narrow["epv1_all"] == 12346

    # restart: detection runs again and the persisted decision is respected
    manager.decline()
    assert query(bridge, "SELECT status FROM scale_conversion_state")[0][0] == DEFERRED
    assert ensure_columns(bridge, 0.1)
    assert manager.overall_state() == DEFERRED

    # run the conversion
    assert manager.start() is True
    progress: dict[str, Any] = wait_until_finished(manager)
    assert progress["ok"] is True, progress
    assert progress["percent"] == 100.0

    assert column_type(bridge, "epv1_all") == "double precision" and column_type(bridge, "eload_all") == "double precision"
    assert sorted(row[0] for row in query(bridge, "SELECT epv1_all FROM device_metrics_wide__eg4_18kpv")) == [1200.0, 1234.5]        # exact tenths, no float noise
    assert sorted(row[0] for row in query(bridge, "SELECT eload_all FROM device_metrics_wide__eg4_18kpv")) == [40.0, 50.0]
    narrow_rows: dict[str, float] = {str(row[0]): float(row[1]) for row in query(bridge, "SELECT device_info_id::text || metric_name, metric_value FROM device_metrics_narrow")}
    assert narrow_rows["1epv1_all"] == 1234.5 and narrow_rows["1eload_all"] == 50.0
    assert narrow_rows["2epv1_all"] == 777.0                       # another protocol's device with the same metric name is untouched
    assert narrow_rows["1status"] == 0.0                           # status rows are untouched
    assert query(bridge, "SELECT data_type, unit_mod FROM metric_catalog WHERE clean_column_name = 'epv1_all'")[0] == ("DOUBLE PRECISION", 0.1)
    assert query(bridge, "SELECT status FROM scale_conversion_state")[0][0] == DONE
    assert manager.overall_state() == "none" and not manager.snapshot()["show_menu"]
    assert "eg4_18kpv" not in manager.legacy_factors
    assert bridge.protocol_metric_mappings["eg4_18kpv"]["epv1_all"] == ("epv1_all", "DOUBLE PRECISION")
    assert "add_wide_rollup" in harness.fake.calls and "drop_rollups" in harness.fake.calls
    assert [call for call in harness.fake.calls if call.startswith("refresh:")] == [
        "refresh:hourly_rollup_narrow", "refresh:daily_rollup_narrow", "refresh:weekly_rollup_narrow", "refresh:monthly_rollup_narrow",
    ]                                                              # one view at a time, finest first
    assert not bridge.migration_in_progress.is_set()               # the flush gate is released
    assert any("finished successfully" in message for _title, message, _priority in harness.sent)
    assert progress["converted"] == 1 and progress["data_converted"] is True and progress["stage"] == "rollups"
    titles: list[str] = [title for title, _message, _priority in harness.sent if title in ("MPG data converted", "MPG data conversion")]
    assert titles == ["MPG data converted", "MPG data conversion"]  # "data converted" is announced separately, before the finish

    # after conversion: plain writes, quiet detection, and nothing can be applied twice
    wide, _ = bridge._process_raw_metrics({"epv1_all": 1234.6}, "eg4_18kpv")
    assert wide["epv1_all"] == 1234.6
    assert ensure_columns(bridge, 0.1)
    assert manager.overall_state() == "none"
    assert manager.start() is False
    assert sorted(row[0] for row in query(bridge, "SELECT epv1_all FROM device_metrics_wide__eg4_18kpv")) == [1200.0, 1234.5]


def test_failure_rolls_back_everything_and_offers_retry(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    install_legacy_wide_data(bridge)
    assert ensure_columns(bridge, 0.1)

    def fail_after_the_alter(*arguments: object, **keywords: object) -> None:
        message: str = "disk full"
        raise RuntimeError(message)

    monkeypatch.setattr(manager, "_update_narrow", fail_after_the_alter)      # fails AFTER the ALTER, inside the same transaction
    manager.start()
    progress: dict[str, Any] = wait_until_finished(manager)
    assert progress["ok"] is False and "disk full" in progress["error"]

    assert column_type(bridge, "epv1_all") == "bigint"             # the ALTER was rolled back with the rest
    assert sorted(row[0] for row in query(bridge, "SELECT epv1_all FROM device_metrics_wide__eg4_18kpv")) == [12000, 12345]
    assert query(bridge, "SELECT unit_mod FROM metric_catalog WHERE clean_column_name = 'epv1_all'")[0][0] == 1.0
    assert query(bridge, "SELECT status, last_error FROM scale_conversion_state")[0] == (DEFERRED, "disk full")
    snapshot: dict[str, Any] = manager.snapshot()
    assert snapshot["show_menu"] and snapshot["state"] == DEFERRED
    assert manager.legacy_factors["eg4_18kpv"]                     # still consistent
    assert not bridge.migration_in_progress.is_set()
    assert any("FAILED" in message and priority == 1 for _title, message, priority in harness.sent)

    # retry after the cause is fixed
    monkeypatch.undo()
    assert manager.start() is True
    assert wait_until_finished(manager)["ok"] is True
    assert column_type(bridge, "epv1_all") == "double precision"


# --------------------------------------------------------------------------------------------- narrow-only protocols
def install_narrow_only_data(bridge: timescaledb) -> int:
    """An unmasked EG4: registered, no wide table, no catalog rows, history stored in tenths in the shared narrow table."""
    with bridge.SessionFactory() as session:
        protocol_id: int = int(session.execute(text("INSERT INTO protocol_registry (protocol_name, wide_table_name) VALUES ('eg4_big', NULL) RETURNING protocol_id")).scalar_one())
        device_id: int = int(session.execute(text("INSERT INTO device_info (protocol_id) VALUES (:p) RETURNING device_info_id"), {"p": protocol_id}).scalar_one())
        session.execute(text("""INSERT INTO device_metrics_narrow VALUES
            (now(), :d, 'epv1_all', 12345, NULL), (now() - interval '1 h', :d, 'epv1_all', 12000, NULL),
            (now(), :d, 'eload_all', 500, NULL), (now(), :d, 'vbat', 52.4, NULL), (now(), :d, 'status', 0, 'ok'),
            (now(), 1, 'epv1_all', 888, NULL)"""), {"d": device_id})     # device 1 is ANOTHER protocol (eg4_18kpv) with the same metric name
        session.commit()
    return device_id


def narrow_values(bridge: timescaledb, device_id: int, metric: str) -> list[float]:
    rows: list[tuple[Any, ...]] = query(bridge, "SELECT metric_value FROM device_metrics_narrow WHERE device_info_id = :d AND metric_name = :m", d=device_id, m=metric)
    return sorted(float(row[0]) for row in rows)


def registry(bridge: timescaledb) -> dict[str, float]:
    return {str(row[0]): float(row[1]) for row in query(bridge, "SELECT metric_name, unit_mod FROM narrow_scale_registry WHERE protocol_name = 'eg4_big'")}


def test_narrow_only_release_one_baseline_then_map_change_then_convert(harness: Harness) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    recognize_big(manager)
    device_id: int = install_narrow_only_data(bridge)

    # release 1 (code only, old CSV): baselines the listed metrics' scale, nothing pending, nothing changes
    manager.check_narrow_only("eg4_big", BIG)
    assert manager.overall_state() == "none"
    assert registry(bridge) == dict.fromkeys(LISTED_BIG, 1.0)          # only documented metrics are ever recorded

    # release 2 (CSV now 0.1): pending, the registry is NOT overwritten, compat writes stay at the stored scale
    changed: dict[str, float] = {**BIG, "epv1_all": 0.1, "eload_all": 0.1}
    manager.check_narrow_only("eg4_big", changed)
    assert manager.overall_state() == PENDING and manager.snapshot()["protocols"][0]["kind"] == "narrow"
    assert registry(bridge)["epv1_all"] == 1.0
    narrow: dict[str, Any]
    _wide: dict[str, Any]
    _wide, narrow = bridge._process_raw_metrics({"epv1_all": 1234.6, "vbat": 52.5}, "eg4_big")
    assert narrow == {"epv1_all": 12346.0, "vbat": 52.5}

    manager.decline()
    assert manager.start() is True
    progress: dict[str, Any] = wait_until_finished(manager)
    assert progress["ok"] is True, progress

    assert narrow_values(bridge, device_id, "epv1_all") == [1200.0, 1234.5]                  # exact tenths
    assert narrow_values(bridge, device_id, "eload_all") == [50.0]
    assert narrow_values(bridge, device_id, "vbat") == [52.4]                                # a metric that was never changed
    assert narrow_values(bridge, 1, "epv1_all") == [888.0]                                   # another protocol is untouched
    assert registry(bridge)["epv1_all"] == 0.1
    assert query(bridge, "SELECT status FROM scale_conversion_state WHERE protocol_name = 'eg4_big'")[0][0] == DONE
    assert manager.overall_state() == "none" and "eg4_big" not in manager.legacy_factors
    assert not bridge.migration_in_progress.is_set()
    assert "add_wide_rollup" not in harness.fake.calls and "refresh:hourly_rollup_narrow" in harness.fake.calls   # no wide stack touched

    # after: plain writes, quiet detection, nothing to run again
    _wide, narrow = bridge._process_raw_metrics({"epv1_all": 1234.6}, "eg4_big")
    assert narrow == {"epv1_all": 1234.6}
    manager.check_narrow_only("eg4_big", changed)
    assert manager.overall_state() == "none" and manager.start() is False


def test_narrow_only_upgrade_straight_to_the_new_map_finds_the_stored_scale(harness: Harness) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    recognize_big(manager)
    device_id: int = install_narrow_only_data(bridge)

    # no record exists (the install predates the registry) but data does, and the map now declares the documented new scale
    manager.check_narrow_only("eg4_big", {**BIG, "epv1_all": 0.1, "eload_all": 0.1})
    assert manager.overall_state() == PENDING and manager.snapshot()["column_total"] == 2
    assert registry(bridge)["epv1_all"] == 1.0                      # the TRUTH is recorded, not the new scale
    assert manager.start() is True
    assert wait_until_finished(manager)["ok"] is True
    assert narrow_values(bridge, device_id, "epv1_all") == [1200.0, 1234.5]


def test_narrow_only_fresh_install_has_nothing_to_convert(harness: Harness) -> None:
    bridge: timescaledb = harness.bridge
    recognize_big(harness.manager)
    with bridge.SessionFactory() as session:
        session.execute(text("INSERT INTO protocol_registry (protocol_name) VALUES ('eg4_big')"))
        session.commit()
    harness.manager.check_narrow_only("eg4_big", {"epv1_all": 0.1})        # the project lists a change, but there is no data at all
    assert harness.manager.overall_state() == "none"
    assert registry(bridge)["epv1_all"] == 0.1


def test_narrow_only_failure_rolls_back_and_retry_works(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    recognize_big(manager)
    device_id: int = install_narrow_only_data(bridge)
    manager.check_narrow_only("eg4_big", BIG)
    manager.check_narrow_only("eg4_big", {**BIG, "epv1_all": 0.1})

    real_update: Any = manager._update_narrow

    def update_then_fail(*arguments: object, **keywords: object) -> None:
        real_update(*arguments, **keywords)                        # do the UPDATE, THEN fail: the whole transaction must roll back
        message: str = "disk full"
        raise RuntimeError(message)

    monkeypatch.setattr(manager, "_update_narrow", update_then_fail)
    manager.start()
    assert wait_until_finished(manager)["ok"] is False
    assert narrow_values(bridge, device_id, "epv1_all") == [12000.0, 12345.0]
    assert registry(bridge)["epv1_all"] == 1.0
    assert manager.snapshot()["show_menu"] and manager.legacy_factors["eg4_big"]
    monkeypatch.undo()
    assert manager.start() is True and wait_until_finished(manager)["ok"] is True


# --------------------------------------------------------------------------------------------- maps the project does not recognize
def table_exists(bridge: timescaledb, name: str) -> bool:
    return query(bridge, "SELECT to_regclass(:n)", n=name)[0][0] is not None


def test_a_custom_wide_map_is_never_nagged_or_converted(harness: Harness) -> None:
    """A copy of a shipped map under another name keeps exactly the field structure its owner chose."""
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    with bridge.SessionFactory() as session:
        session.execute(text("INSERT INTO protocol_registry (protocol_name, wide_table_name) VALUES ('my_custom_map', 'device_metrics_wide__my_custom_map')"))
        session.execute(text("CREATE TABLE device_metrics_wide__my_custom_map (m_time timestamptz NOT NULL, device_info_id int NOT NULL, PRIMARY KEY (m_time, device_info_id))"))
        session.commit()
    metrics_old: list[tuple[str, str, float, str]] = [("epv1_all", "UINT", 1.0, "note")]
    metrics_new: list[tuple[str, str, float, str]] = [("epv1_all", "UINT", 0.1, "note")]
    assert bridge._ensure_columns_for_metrics(metrics_old, "device_metrics_wide__my_custom_map", "my_custom_map")
    assert bridge._ensure_columns_for_metrics(metrics_new, "device_metrics_wide__my_custom_map", "my_custom_map")
    assert manager.overall_state() == "none" and manager.legacy_factors == {}
    assert not table_exists(bridge, "scale_conversion_state")           # the conversion machinery never engaged
    assert harness.sent == []                                          # no nag
    wide: dict[str, Any]
    wide, _ = bridge._process_raw_metrics({"epv1_all": 1234.5}, "my_custom_map")
    assert wide == {"epv1_all": 1234.5}                                # no compat conversion of values


def test_a_custom_narrow_only_map_is_never_nagged_or_recorded(harness: Harness) -> None:
    bridge: timescaledb = harness.bridge
    with bridge.SessionFactory() as session:
        session.execute(text("INSERT INTO protocol_registry (protocol_name) VALUES ('my_custom_map')"))
        session.commit()
    harness.manager.check_narrow_only("my_custom_map", {"epv1_all": 1.0, "eload_all": 1.0})
    harness.manager.check_narrow_only("my_custom_map", {"epv1_all": 0.1, "eload_all": 0.1})
    assert harness.manager.overall_state() == "none"
    assert not table_exists(bridge, "narrow_scale_registry") and not table_exists(bridge, "scale_conversion_state")
    assert harness.sent == []


def test_a_listed_map_with_a_scale_the_project_did_not_document_is_left_alone(harness: Harness) -> None:
    """The shipped eg4_18kpv names epv1_all, but only for the documented 1.0 -> 0.1 change; any other scale is the owner's own."""
    bridge: timescaledb = harness.bridge
    install_legacy_wide_data(bridge)
    assert ensure_columns(bridge, 0.5)
    assert harness.manager.overall_state() == "none" and harness.manager.legacy_factors == {}
    assert harness.sent == []


# --------------------------------------------------------------------------------------------- a busy table: bounded lock waits
class LockHolder:
    """A second connection that holds a table lock inside an open transaction, the way a long query or a backup would."""

    def __init__(self, engine: Engine, lock_sql: str) -> None:
        self._connection: Connection = engine.connect()
        self._transaction: RootTransaction = self._connection.begin()
        self._connection.execute(text(lock_sql))
        self._released: bool = False

    def release(self) -> None:
        if not self._released:
            self._released = True
            self._transaction.rollback()
            self._connection.close()


@contextmanager
def hold_lock(bridge: timescaledb, lock_sql: str) -> Generator[LockHolder, None, None]:
    holder: LockHolder = LockHolder(bridge.engine, lock_sql)
    try:
        yield holder
    finally:
        holder.release()


def make_patient_quickly(manager: ScaleConversionManager, attempts: int, timeout_s: int = 1) -> None:
    """Short waits so the tests are fast; the production defaults are 30 seconds per attempt and ten attempts."""
    manager.lock_timeout_s = timeout_s
    manager.lock_attempts = attempts
    manager.lock_retry_pause_s = 0.1
    manager.activity_poll_s = 0.1


def test_a_busy_wide_table_fails_fast_changes_nothing_and_names_the_holder(harness: Harness) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    install_legacy_wide_data(bridge)
    assert ensure_columns(bridge, 0.1)
    make_patient_quickly(manager, attempts=2)

    with hold_lock(bridge, "LOCK TABLE device_metrics_wide__eg4_18kpv IN ACCESS SHARE MODE"):
        assert manager.start() is True
        progress: dict[str, Any] = wait_until_finished(manager)

    assert progress["ok"] is False
    assert "Nothing was changed" in progress["error"] and "after 2 attempts" in progress["error"]
    assert "LOCK TABLE" in progress["error"] and "pid" in progress["error"]          # who was in the way
    assert column_type(bridge, "epv1_all") == "bigint"                                # the schema change never happened
    assert sorted(row[0] for row in query(bridge, "SELECT epv1_all FROM device_metrics_wide__eg4_18kpv")) == [12000, 12345]
    assert query(bridge, "SELECT unit_mod FROM metric_catalog WHERE clean_column_name = 'epv1_all'")[0][0] == 1.0
    assert manager.snapshot()["show_menu"] and manager.legacy_factors["eg4_18kpv"]     # still consistent, retry offered
    assert not bridge.migration_in_progress.is_set()
    assert progress["converted"] == 0
    assert not any(title == "MPG data converted" for title, _message, _priority in harness.sent)


def test_the_conversion_retries_and_succeeds_once_the_lock_is_released(harness: Harness, caplog: pytest.LogCaptureFixture) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    install_legacy_wide_data(bridge)
    assert ensure_columns(bridge, 0.1)
    make_patient_quickly(manager, attempts=20)

    with caplog.at_level(logging.WARNING), hold_lock(bridge, "LOCK TABLE device_metrics_wide__eg4_18kpv IN ACCESS SHARE MODE") as holder:
        timer: threading.Timer = threading.Timer(2.0, holder.release)               # the dashboard query finishes
        timer.start()
        assert manager.start() is True
        progress: dict[str, Any] = wait_until_finished(manager)
        timer.join()

    assert progress["ok"] is True, progress
    assert "could not get a lock" in caplog.text.lower()                              # it had to wait at least once
    assert column_type(bridge, "epv1_all") == "double precision"
    assert sorted(row[0] for row in query(bridge, "SELECT epv1_all FROM device_metrics_wide__eg4_18kpv")) == [1200.0, 1234.5]


def test_the_thermometer_says_it_is_waiting_on_a_lock(harness: Harness) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    install_legacy_wide_data(bridge)
    assert ensure_columns(bridge, 0.1)
    make_patient_quickly(manager, attempts=20, timeout_s=5)

    seen: list[str] = []
    with hold_lock(bridge, "LOCK TABLE device_metrics_wide__eg4_18kpv IN ACCESS SHARE MODE") as holder:
        assert manager.start() is True
        deadline: float = time.time() + 4.0
        while time.time() < deadline and not any("lock" in text_.lower() for text_ in seen):
            seen.append(str(manager.progress()["activity"]))
            time.sleep(0.1)
        holder.release()
        progress: dict[str, Any] = wait_until_finished(manager)

    assert any("lock held by another session" in text_ for text_ in seen), seen        # taken from pg_stat_activity
    assert progress["ok"] is True, progress
    assert progress["activity"] == ""                                                  # cleared once the step ends


def test_a_busy_shared_table_blocks_the_narrow_only_conversion_without_changing_anything(harness: Harness) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    recognize_big(manager)
    device_id: int = install_narrow_only_data(bridge)
    manager.check_narrow_only("eg4_big", BIG)
    manager.check_narrow_only("eg4_big", {**BIG, "epv1_all": 0.1, "eload_all": 0.1})
    make_patient_quickly(manager, attempts=2)

    with hold_lock(bridge, "LOCK TABLE device_metrics_narrow IN SHARE MODE"):            # conflicts with the UPDATE's row locks
        assert manager.start() is True
        progress: dict[str, Any] = wait_until_finished(manager)

    assert progress["ok"] is False and "Nothing was changed" in progress["error"]
    assert narrow_values(bridge, device_id, "epv1_all") == [12000.0, 12345.0]
    assert registry(bridge)["epv1_all"] == 1.0
    assert manager.snapshot()["show_menu"] and manager.legacy_factors["eg4_big"]
    assert not bridge.migration_in_progress.is_set()


def test_one_rollup_view_failing_does_not_undo_the_conversion_or_skip_the_others(harness: Harness) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    install_legacy_wide_data(bridge)
    assert ensure_columns(bridge, 0.1)
    harness.fake.fail_refresh.add("daily_rollup_narrow")

    assert manager.start() is True
    progress: dict[str, Any] = wait_until_finished(manager)

    assert progress["ok"] is True, progress                                           # the data is converted; this is only a warning
    assert "daily_rollup_narrow" in str(progress["warning"])
    assert [call for call in harness.fake.calls if call.startswith("refresh:")] == [
        "refresh:hourly_rollup_narrow", "refresh:daily_rollup_narrow", "refresh:weekly_rollup_narrow", "refresh:monthly_rollup_narrow",
    ]                                                                                 # the views after the failed one were still refreshed
    assert column_type(bridge, "epv1_all") == "double precision"
    assert manager.overall_state() == "none"


# --------------------------------------------------------------------------------------------- an old map restored after the conversion
def convert_wide_install(harness: Harness) -> None:
    """Install the legacy data, switch to the new map, and run the conversion to the end."""
    install_legacy_wide_data(harness.bridge)
    assert ensure_columns(harness.bridge, 0.1)
    assert harness.manager.start() is True
    assert wait_until_finished(harness.manager)["ok"] is True


def test_restoring_the_old_map_after_the_conversion_alters_nothing_and_keeps_the_stored_scale(harness: Harness, caplog: pytest.LogCaptureFixture) -> None:
    """The docker update replaces an edited map; the owner restores their old copy (unit 1kWh) on a database that is already converted.
    Without the guard the type-drift code tries to narrow the DOUBLE column back to BIGINT, rounding the tenths away."""
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    convert_wide_install(harness)
    assert column_type(bridge, "epv1_all") == "double precision"

    with caplog.at_level(logging.WARNING):
        assert ensure_columns(bridge, 1.0)                                                  # the old map is loaded again

    assert column_type(bridge, "epv1_all") == "double precision"                           # never narrowed
    assert query(bridge, "SELECT data_type, unit_mod FROM metric_catalog WHERE clean_column_name = 'epv1_all'")[0] == ("DOUBLE PRECISION", 0.1)
    assert sorted(row[0] for row in query(bridge, "SELECT epv1_all FROM device_metrics_wide__eg4_18kpv")) == [1200.0, 1234.5]    # tenths intact
    assert manager.overall_state() == "none" and manager.snapshot()["protocols"] == []
    assert caplog.text.count("MAP MISMATCH") == 1 and "attempting to migrate" not in caplog.text
    wide: dict[str, Any]
    narrow: dict[str, Any]
    wide, narrow = bridge._process_raw_metrics({"epv1_all": 12346}, "eg4_18kpv")           # the old map publishes tenths as whole kWh
    assert wide["epv1_all"] == 1234.6 and narrow["epv1_all"] == 1234.6                     # stored at the converted scale in both tables
    assert any(title == "MPG map mismatch" for title, _message, _priority in harness.sent)

    # the owner updates the map to the current version: the guard steps aside by itself
    assert ensure_columns(bridge, 0.1)
    assert manager.legacy_factors == {}
    wide, _ = bridge._process_raw_metrics({"epv1_all": 1234.6}, "eg4_18kpv")
    assert wide["epv1_all"] == 1234.6


def test_restoring_the_old_map_after_a_narrow_only_conversion_keeps_the_stored_scale(harness: Harness) -> None:
    bridge: timescaledb = harness.bridge
    manager: ScaleConversionManager = harness.manager
    recognize_big(manager)
    device_id: int = install_narrow_only_data(bridge)
    manager.check_narrow_only("eg4_big", BIG)
    manager.check_narrow_only("eg4_big", {**BIG, "epv1_all": 0.1, "eload_all": 0.1})
    assert manager.start() is True and wait_until_finished(manager)["ok"] is True
    assert registry(bridge)["epv1_all"] == 0.1

    manager.check_narrow_only("eg4_big", BIG)                                              # the old map is loaded again
    assert manager.overall_state() == "none" and manager.legacy_factors["eg4_big"]["epv1_all"] == Decimal("0.1")
    assert registry(bridge)["epv1_all"] == 0.1 and narrow_values(bridge, device_id, "epv1_all") == [1200.0, 1234.5]
    _wide: dict[str, Any]
    narrow: dict[str, Any]
    _wide, narrow = bridge._process_raw_metrics({"epv1_all": 12346, "vbat": 52.5}, "eg4_big")
    assert narrow == {"epv1_all": 1234.6, "vbat": 52.5}                                    # only the changed metric is rescaled


def test_restoring_an_old_copy_of_a_custom_map_is_not_this_projects_business(harness: Harness) -> None:
    """A map the project does not list is never recognized, so the guard never engages for it."""
    manager: ScaleConversionManager = harness.manager
    manager._history = {"eg4_18kpv": {"epv1_all": ScaleChange(1.0, 0.1)}}
    assert manager.reverted_factor("my_custom_map", "epv1_all", 0.1, 1.0) is None
    manager.check_narrow_only("my_custom_map", {"epv1_all": 1.0})
    assert manager.legacy_factors == {} and harness.sent == []

