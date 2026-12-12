# Description: Unit tests for the TimescaleDB scale-change detection and data-conversion flow.
# File: test_timescale_scale_conversion.py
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

"""Tests for the TimescaleDB scale-change detection and data-conversion flow.

Covers, without a database: the pure helpers, the manager's state machine and messaging, the compat write path in the real
``timescaledb._process_raw_metrics``, the banner, modal and tool-page templates, and the JSON API.  The SQL the engine issues
(ALTER TYPE, the narrow UPDATE, decompression) is exercised by ``test_timescale_scale_conversion_pg.py`` against PostgreSQL.
"""

# pyright: strict
# pyright: reportPrivateUsage=false
# White-box testing of the manager and bridge internals is the point of these tests, not a bug.

from __future__ import annotations

import logging
import re
import threading
import time
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi import FastAPI
from http_support import HttpClient, HttpResponse, make_http_client
from jinja2 import ChoiceLoader, DictLoader, Environment, FileSystemLoader, Template

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)
from classes.timescale_scale_conversion import (
    DEFERRED,
    DONE,
    PENDING,
    RUNNING,
    ConversionItem,
    ScaleChange,
    ScaleConversionManager,
    describe_activity,
    estimate_seconds,
    humanize_bytes,
    humanize_duration,
    is_lock_timeout,
    load_scale_history,
    plan_narrow_scales,
    plan_reverted_narrow,
    scale_factor,
    scales_differ,
    to_legacy_representation,
)
from classes.transports.timescaledb import timescaledb
from classes.WebServer.routers import timescale as timescale_router
from classes.WebServer.services import bridge_service

TEMPLATES: Path = Path(__file__).resolve().parent.parent / "classes" / "WebServer" / "templates"


# --------------------------------------------------------------------------------------------- pure helpers
def test_scale_factor_is_exact_decimal() -> None:
    assert scale_factor(1.0, 0.1) == Decimal(10)
    assert scale_factor(1.0, 0.01) == Decimal(100)
    assert scale_factor(0.1, 0.01) == Decimal(10)        # float 0.1/0.01 == 10.000000000000002 and must not leak
    assert scale_factor(0.1, 1.0) == Decimal("0.1")


def test_scale_factor_rejects_zero() -> None:
    with pytest.raises(ValueError):
        scale_factor(1.0, 0.0)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [(1.0, 0.1, True), (1.0, 1.0, False), (None, 0.1, False), (1.0, None, False), (0.1, 0.1 + 1e-15, False), (0.01, 0.1, True)],
)
def test_scales_differ(old: float | None, new: float | None, expected: bool) -> None:
    assert scales_differ(old, new) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1234.5, 12345), (1234, 12340), (0.0, 0), (0.1, 1), (99999.9, 999999)],
)
def test_to_legacy_representation_round_trips_a_tenth(value: float, expected: int) -> None:
    assert to_legacy_representation(value, Decimal(10)) == expected


def test_to_legacy_representation_leaves_non_numbers_alone() -> None:
    flag: bool = True
    assert to_legacy_representation(flag, Decimal(10)) is True
    assert to_legacy_representation("abc", Decimal(10)) == "abc"
    assert to_legacy_representation(None, Decimal(10)) is None


def test_estimates_and_formatting() -> None:
    low: int
    high: int
    low, high = estimate_seconds(0)
    assert 0 < low <= high
    assert estimate_seconds(10 * 1024**3)[1] > estimate_seconds(1024**3)[1]
    assert humanize_duration(30) == "about a minute"
    assert humanize_duration(600) == "about 10 minutes"
    assert humanize_duration(3600 + 20 * 60) == "about 1 hour 20 minutes"
    assert humanize_bytes(0) == "0 B"
    assert humanize_bytes(1536 * 1024**2) == "1.5 GB"


# --------------------------------------------------------------------------------------------- test doubles
def make_bridge() -> timescaledb:
    """A TimescaleDB transport without ``__init__``; the manager only needs the object to hold on to."""
    bridge: timescaledb = object.__new__(timescaledb)
    bridge._log = logging.getLogger("test.scale_conversion")
    bridge._closed = True                                   # nothing was opened, so the destructor has nothing to close
    return bridge


class RecordingManager(ScaleConversionManager):
    """The real state machine with its database and messaging calls replaced by in-memory records."""

    def __init__(self, bridge: timescaledb) -> None:
        super().__init__(bridge)
        self.sent: list[tuple[str, str, int]] = []
        self.db: dict[str, str] = {}                      # protocol name -> status, standing in for scale_conversion_state

    def _ensure_table(self) -> None:
        return None

    def _upsert_detected(self, protocol_name: str, column_count: int) -> str:
        current: str | None = self.db.get(protocol_name)
        status: str = PENDING if current in (None, DONE) else (DEFERRED if current == RUNNING else current or PENDING)
        self.db[protocol_name] = status
        return status

    def _set_status(self, protocol_name: str, status: str, *, error: str | None = None, stamp: str | None = None) -> None:
        with self._lock:
            self._status[protocol_name] = status
            if error is not None:
                self._last_error[protocol_name] = error
        self.db[protocol_name] = status

    def _send(self, message: str, title: str, priority: int = 0) -> None:
        self.sent.append((title, message, priority))

    def refresh_estimate(self) -> None:
        return None


@pytest.fixture()
def mgr() -> RecordingManager:
    return RecordingManager(make_bridge())


def detect(
    manager: ScaleConversionManager,
    protocol: str = "eg4_18kpv",
    columns: tuple[str, ...] = ("epv1_all", "eload_all"),
) -> None:
    manager.begin_detection(protocol)
    for column in columns:
        manager.record_column(protocol, f"device_metrics_wide__{protocol}", column, column, 1.0, 0.1, "BIGINT")
    manager.finish_detection(protocol)


# --------------------------------------------------------------------------------------------- manager state machine
def test_detection_goes_pending_and_publishes_factors(mgr: RecordingManager, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        detect(mgr)
    assert mgr.overall_state() == PENDING
    assert mgr.legacy_factors["eg4_18kpv"] == {"epv1_all": Decimal(10), "eload_all": Decimal(10)}
    assert "SCALE CHANGE DETECTED" in caplog.text                      # the loud log line
    assert "(x10)" in caplog.text                                       # not "x1E+1"
    reminders: list[tuple[str, str, int]] = [sent for sent in mgr.sent if sent[0] == "MPG data conversion reminder"]
    assert len(reminders) == 1 and "eg4_18kpv" in reminders[0][1] and "Run data conversion now" in reminders[0][1]
    snap: dict[str, Any] = mgr.snapshot()
    assert snap["show_modal"] and not snap["show_menu"] and snap["column_total"] == 2


def test_nothing_detected_means_none(mgr: RecordingManager) -> None:
    mgr.begin_detection("p")
    mgr.finish_detection("p")
    assert mgr.overall_state() == "none"
    assert mgr.snapshot()["show_modal"] is False
    assert mgr.snapshot()["show_menu"] is False


def test_no_moves_tool_into_menu_and_keeps_compat(mgr: RecordingManager) -> None:
    detect(mgr)
    assert mgr.decline() == 1
    snap: dict[str, Any] = mgr.snapshot()
    assert snap["state"] == DEFERRED and snap["show_menu"] and not snap["show_modal"]
    assert mgr.legacy_factors["eg4_18kpv"]                              # compat mode stays on
    assert mgr.decline() == 0                                           # answering twice is harmless


def test_deferred_decision_survives_a_restart(mgr: RecordingManager) -> None:
    detect(mgr)
    mgr.decline()
    detect(mgr)                                                         # the next startup runs detection again
    assert mgr.overall_state() == DEFERRED                              # the admin's "No" is not asked again


def test_interrupted_run_is_offered_again(mgr: RecordingManager) -> None:
    mgr.db["eg4_18kpv"] = RUNNING                                       # the process died mid-run
    detect(mgr)
    assert mgr.overall_state() == DEFERRED


def fake_convert(manager: ScaleConversionManager, ok: bool, delay: float = 0.0) -> Any:
    """A stand-in for the SQL engine that follows the same protocol: report phases, then mark the item converted."""

    def convert(item: ConversionItem, lo: float, hi: float) -> None:
        manager._set_phase("Converting", lo + 1)
        time.sleep(delay)
        if not ok:
            message: str = "boom"
            raise RuntimeError(message)
        manager._set_phase("Converted", hi)
        manager._mark_converted(item)

    return convert


def wait_until_finished(manager: ScaleConversionManager) -> None:
    for _ in range(200):
        if manager.progress()["finished"]:
            return
        time.sleep(0.02)
    message: str = "conversion did not finish"
    raise AssertionError(message)


def test_successful_run_removes_banner_menu_and_factors_and_notifies(mgr: RecordingManager, monkeypatch: pytest.MonkeyPatch) -> None:
    detect(mgr)
    monkeypatch.setattr(mgr, "_convert_protocol", fake_convert(mgr, ok=True))
    assert mgr.start() is True
    wait_until_finished(mgr)
    progress: dict[str, Any] = mgr.progress()
    assert progress["ok"] is True and progress["percent"] == 100.0 and progress["error"] is None
    snap: dict[str, Any] = mgr.snapshot()
    assert snap["state"] == "none" and not snap["show_menu"] and not snap["show_modal"]   # the menu item disappears
    assert "eg4_18kpv" not in mgr.legacy_factors                         # compat mode off
    finish: list[tuple[str, str, int]] = [sent for sent in mgr.sent if sent[0] == "MPG data conversion"]
    assert len(finish) == 1 and "finished successfully" in finish[0][1]


def test_failed_run_keeps_tool_in_menu_and_notifies_urgently(mgr: RecordingManager, monkeypatch: pytest.MonkeyPatch) -> None:
    detect(mgr)
    monkeypatch.setattr(mgr, "_convert_protocol", fake_convert(mgr, ok=False))
    mgr.start()
    wait_until_finished(mgr)
    assert mgr.progress()["ok"] is False and "boom" in mgr.progress()["error"]
    snap: dict[str, Any] = mgr.snapshot()
    assert snap["state"] == DEFERRED and snap["show_menu"] and "boom" in snap["last_error"]
    assert mgr.legacy_factors["eg4_18kpv"]                               # still consistent because the data was not changed
    message: tuple[str, str, int] = [sent for sent in mgr.sent if sent[0] == "MPG data conversion"][-1]
    assert "FAILED" in message[1] and message[2] == 1


def test_progress_never_goes_backwards_and_start_is_single_flight(mgr: RecordingManager, monkeypatch: pytest.MonkeyPatch) -> None:
    detect(mgr)
    monkeypatch.setattr(mgr, "_convert_protocol", fake_convert(mgr, ok=True, delay=0.3))
    assert mgr.start() is True
    assert mgr.start() is False                                          # a second click while running does nothing
    assert mgr.overall_state() == RUNNING and mgr.snapshot()["show_menu"]
    mgr._set_phase("x", 50.0)
    mgr._set_phase("y", 10.0)
    assert mgr.progress()["percent"] >= 50.0
    wait_until_finished(mgr)


def test_start_with_nothing_pending_is_a_noop(mgr: RecordingManager) -> None:
    assert mgr.start() is False


# --------------------------------------------------------------------------------------------- the real write path
def make_write_bridge(manager: ScaleConversionManager) -> timescaledb:
    """A bridge carrying just what ``_process_raw_metrics`` reads."""
    bridge: timescaledb = make_bridge()
    bridge.scale_conversion = manager
    bridge.protocol_metric_mappings = {
        "eg4_18kpv": {"epv1_all": ("epv1_all", "BIGINT"), "vbat": ("vbat", "DOUBLE PRECISION")},
    }
    return bridge


def test_compat_write_converts_wide_and_narrow_back_to_the_stored_scale(mgr: RecordingManager) -> None:
    detect(mgr, columns=("epv1_all",))
    bridge: timescaledb = make_write_bridge(mgr)
    wide: dict[str, Any]
    narrow: dict[str, Any]
    wide, narrow = bridge._process_raw_metrics({"epv1_all": 1234.5, "vbat": 52.4}, "eg4_18kpv")
    assert wide == {"epv1_all": 12345, "vbat": 52.4}                     # an integer into the BIGINT column, with no truncation
    assert narrow == {"epv1_all": 12345, "vbat": 52.4}                   # the same representation as the narrow history
    assert isinstance(wide["epv1_all"], int)


def test_write_path_unchanged_after_conversion(mgr: RecordingManager) -> None:
    detect(mgr, columns=("epv1_all",))
    bridge: timescaledb = make_write_bridge(mgr)
    mgr._mark_converted(mgr._items["eg4_18kpv"])
    bridge.protocol_metric_mappings["eg4_18kpv"]["epv1_all"] = ("epv1_all", "DOUBLE PRECISION")
    wide: dict[str, Any]
    narrow: dict[str, Any]
    wide, narrow = bridge._process_raw_metrics({"epv1_all": 1234.5}, "eg4_18kpv")
    assert wide == {"epv1_all": 1234.5} and narrow == {"epv1_all": 1234.5}


def test_other_protocols_are_untouched(mgr: RecordingManager) -> None:
    detect(mgr, columns=("epv1_all",))
    bridge: timescaledb = make_write_bridge(mgr)
    bridge.protocol_metric_mappings["lxp"] = {"epv1_all": ("epv1_all", "BIGINT")}
    wide: dict[str, Any]
    wide, _ = bridge._process_raw_metrics({"epv1_all": 7}, "lxp")
    assert wide == {"epv1_all": 7}


# --------------------------------------------------------------------------------------------- templates
def make_environment(conversion: dict[str, Any] | None) -> Environment:
    """A Jinja environment over the real templates with a stub base page and a fixed ``timescale_conversion()``."""
    environment: Environment = Environment(
        loader=ChoiceLoader([DictLoader({"base.html": "{% block content %}{% endblock %}"}), FileSystemLoader(str(TEMPLATES))]),
        autoescape=True,
    )

    def provide_conversion() -> dict[str, Any] | None:
        return conversion

    template_globals: dict[str, object] = cast("dict[str, object]", getattr(environment, "globals"))
    template_globals["timescale_conversion"] = provide_conversion
    return environment


def make_snapshot(state: str, **overrides: Any) -> dict[str, Any]:
    snapshot: dict[str, Any] = {
        "state": state, "column_total": 7, "show_modal": state == "pending", "show_menu": state in ("deferred", "running"),
        "protocols": [{"protocol_name": "eg4_18kpv", "status": state, "column_count": 7, "factor": "10", "kind": "wide",
                       "example_columns": ["epv1_all", "eload_all"], "last_error": None}],
        "any_wide": True, "any_narrow": False,
        "estimate": {"bytes": 1, "text": "about 12 minutes", "disk_text": "9.0 GB"}, "last_error": None,
        "progress": {"running": state == "running", "finished": False},
    }
    snapshot.update(overrides)
    return snapshot


def render_modal(conversion: dict[str, Any] | None) -> str:
    return make_environment(conversion).get_template("partials/timescale_conversion_modal.html").render()


def strip_comments(html: str) -> str:
    return re.sub(r"<!--.*?-->", "", html, flags=re.S)


def test_pending_renders_banner_and_non_dismissible_modal() -> None:
    html: str = render_modal(make_snapshot("pending"))
    assert "Run data conversion now?" in html
    assert 'id="tsconv-overlay"' in html and 'role="alertdialog"' in html and 'aria-modal="true"' in html
    assert "about 12 minutes" in html and "9.0 GB" in html and "10×" in html
    assert 'id="tsconv-yes"' in html and 'id="tsconv-no"' in html
    position: int = html.index('id="tsconv-overlay"')
    assert "onclick" not in html[position - 20: position + 80]          # no backdrop click handler on the overlay
    assert "e.key === 'Escape'" in html                                  # Escape is swallowed
    assert "epv1_all" in html and "eg4_18kpv" in html
    assert "each time MPG starts" in html and "occasional" not in html     # reminders are per start, not on a timer


def test_running_renders_thermometer_banner_only() -> None:
    html: str = render_modal(make_snapshot("running"))
    assert 'id="tsconv-b-fill"' in html and 'id="tsconv-overlay"' not in html


@pytest.mark.parametrize("state", ["deferred", "none"])
def test_deferred_and_none_render_nothing_in_the_banner_slot(state: str) -> None:
    assert "tsconv" not in render_modal(make_snapshot(state))


def test_no_bridge_renders_nothing() -> None:
    assert strip_comments(render_modal(None)).strip() == ""


def test_tool_page_states() -> None:
    template: Template = make_environment(None).get_template("pages/timescale_data_conversion.html")
    deferred: str = template.render(conversion=make_snapshot("deferred", last_error="boom"))
    assert "Run data conversion now" in deferred and "Last attempt failed" in deferred and "boom" in deferred
    nothing: str = template.render(conversion=make_snapshot("none", protocols=[], column_total=0))
    assert "Nothing needs converting" in nothing and 'id="tsconv-run"' not in nothing
    running: str = template.render(conversion=make_snapshot("running"))
    assert 'data-tsconv-state="running"' in running and "MpgTsConversion.watch" in running
    assert 'data-tsconv-state="deferred"' in deferred


def test_base_menu_item_is_conditional() -> None:
    source: str = (TEMPLATES / "base.html").read_text(encoding="utf-8")
    assert "_tsconv.show_menu" in source and "/pages/timescale-data-conversion" in source
    assert 'include "partials/timescale_conversion_modal.html"' in source


# --------------------------------------------------------------------------------------------- JSON API
def json_of(response: HttpResponse) -> dict[str, Any]:
    """The JSON body of a response, typed."""
    return cast("dict[str, Any]", response.json())


@pytest.fixture()
def client(mgr: RecordingManager, monkeypatch: pytest.MonkeyPatch) -> HttpClient:
    class timescaledb:  # noqa: N801 - bridge_service finds the bridge by class name
        scale_conversion: ScaleConversionManager = mgr

    gateway: SimpleNamespace = SimpleNamespace(_Protocol_Gateway__transports=[timescaledb()])
    monkeypatch.setattr(bridge_service, "Timescale_Available", True)
    app: FastAPI = FastAPI()
    app.include_router(timescale_router.router)
    app.state.gateway = gateway
    return make_http_client(app)


def test_api_status_decline_start_progress(client: HttpClient, mgr: RecordingManager, monkeypatch: pytest.MonkeyPatch) -> None:
    detect(mgr)
    assert json_of(client.get("/api/timescale/conversion/status"))["state"] == "pending"

    assert json_of(client.post("/api/timescale/conversion/decline")) == {"status": "deferred", "protocols": 1}
    assert json_of(client.get("/api/timescale/conversion/status"))["show_menu"] is True

    monkeypatch.setattr(mgr, "_convert_protocol", fake_convert(mgr, ok=True, delay=0.1))
    assert json_of(client.post("/api/timescale/conversion/start")) == {"status": "started"}
    assert json_of(client.post("/api/timescale/conversion/start")) == {"status": "not_started"}
    wait_until_finished(mgr)
    body: dict[str, Any] = json_of(client.get("/api/timescale/conversion/progress"))
    assert body["finished"] and body["ok"] is True and body["state"] == "none" and body["percent"] == 100.0


def test_api_404_without_a_bridge() -> None:
    app: FastAPI = FastAPI()
    app.include_router(timescale_router.router)
    app.state.gateway = SimpleNamespace(_Protocol_Gateway__transports=[])
    response: HttpResponse = make_http_client(app).get("/api/timescale/conversion/status")
    assert response.status_code == 404


# --------------------------------------------------------------------------------------------- narrow-only protocols
def test_legacy_representation_float_for_narrow_only() -> None:
    assert to_legacy_representation(123.45, Decimal(10), integral=False) == 1234.5      # the extra digit is not rounded away
    assert to_legacy_representation(1234.5, Decimal(10), integral=False) == 12345.0
    assert isinstance(to_legacy_representation(1234.5, Decimal(10), integral=False), float)


LISTED: dict[str, ScaleChange] = {"a": ScaleChange(1.0, 0.1)}


def test_plan_first_sight_baselines_at_the_current_scale() -> None:
    to_record: dict[str, float]
    pending: dict[str, tuple[float, float]]
    to_record, pending = plan_narrow_scales({"a": 1.0}, {}, LISTED, lambda metric: True)
    assert to_record == {"a": 1.0} and pending == {}                       # the map still declares the old scale: baseline it


def test_plan_detects_a_change_against_the_record_and_never_overwrites_it() -> None:
    to_record: dict[str, float]
    pending: dict[str, tuple[float, float]]
    to_record, pending = plan_narrow_scales({"a": 0.1}, {"a": 1.0}, LISTED, lambda metric: True)
    assert to_record == {} and pending == {"a": (1.0, 0.1)}


def test_plan_with_no_record_needs_data_before_it_assumes_the_old_scale() -> None:
    # an upgrade of an existing install: no record, data present, the map declares the new scale -> pending, TRUTH recorded
    assert plan_narrow_scales({"a": 0.1}, {}, LISTED, lambda metric: True) == ({"a": 1.0}, {"a": (1.0, 0.1)})
    # a fresh install: no data yet -> nothing to convert, baseline at the new scale
    assert plan_narrow_scales({"a": 0.1}, {}, LISTED, lambda metric: False) == ({"a": 0.1}, {})
    # an existing record already at the new scale wins
    assert plan_narrow_scales({"a": 0.1}, {"a": 0.1}, LISTED, lambda metric: True) == ({}, {})


def test_plan_ignores_any_metric_or_scale_the_project_did_not_document() -> None:
    """A custom map, an unlisted metric, or a scale other than the documented transition is the owner's choice."""
    asked: list[str] = []

    def has_data(metric: str) -> bool:
        asked.append(metric)
        return True

    assert plan_narrow_scales({"other": 0.1}, {}, LISTED, has_data) == ({}, {})                   # not listed
    assert plan_narrow_scales({"a": 0.5}, {"a": 1.0}, LISTED, has_data) == ({}, {})               # listed, but the owner picked 0.5
    assert plan_narrow_scales({"a": 0.1}, {"a": 0.5}, LISTED, has_data) == ({}, {})               # stored scale is not the documented old one
    assert plan_narrow_scales({"a": 0.1}, {}, {}, has_data) == ({}, {})                           # protocol not listed at all
    assert asked == []


def test_has_data_is_only_asked_when_needed() -> None:
    asked: list[str] = []

    def has_data(metric: str) -> bool:
        asked.append(metric)
        return True

    history: dict[str, ScaleChange] = {"a": ScaleChange(1.0, 0.1), "b": ScaleChange(1.0, 0.1)}
    plan_narrow_scales({"a": 0.1, "b": 1.0}, {"b": 1.0}, history, has_data)
    assert asked == ["a"]                                                  # never scans for a metric that has a record or no new scale


def test_load_scale_history(tmp_path: Path) -> None:
    manifest: Path = tmp_path / "h.json"
    manifest.write_text('{"p": {"a": {"from": 1, "to": 0.1}, "bad": {"from": "x", "to": 1}, "zero": {"from": 1, "to": 0}, "flat": 3}, "q": 3}')
    assert load_scale_history(manifest) == {"p": {"a": ScaleChange(1.0, 0.1)}}
    assert load_scale_history(tmp_path / "missing.json") == {}
    manifest.write_text("not json")
    assert load_scale_history(manifest) == {}


def test_shipped_scale_history_matches_the_maps() -> None:
    history: dict[str, dict[str, ScaleChange]] = load_scale_history()
    assert set(history) == {"eg4_18kpv", "eg4_v58", "lxp_12k_hybrid"}
    assert len(history["eg4_18kpv"]) == 14
    assert all(change == ScaleChange(1.0, 0.1) for change in history["eg4_18kpv"].values())
    assert "epv1_all" in history["eg4_18kpv"]


def test_narrow_only_write_path_converts_without_a_mapping(mgr: RecordingManager) -> None:
    mgr.begin_detection("big")
    mgr.record_column("big", None, "epv1_all", "epv1_all", 1.0, 0.1, None)
    mgr.finish_detection("big")
    bridge: timescaledb = make_write_bridge(mgr)
    bridge.protocol_metric_mappings = {}                                     # narrow-only protocols have no catalog mapping
    _wide: dict[str, Any]
    narrow: dict[str, Any]
    _wide, narrow = bridge._process_raw_metrics({"epv1_all": 1234.5, "vbat": 52.4}, "big")
    assert narrow == {"epv1_all": 12345.0, "vbat": 52.4}
    snap: dict[str, Any] = mgr.snapshot()
    assert snap["any_narrow"] and not snap["any_wide"] and snap["protocols"][0]["kind"] == "narrow"


def test_templates_use_narrow_wording() -> None:
    narrow: dict[str, Any] = make_snapshot("pending", any_wide=False, any_narrow=True)
    narrow["protocols"][0]["kind"] = "narrow"
    html: str = render_modal(narrow)
    assert "shared narrow table" in html and "column type is changed" not in html and "shared rollup views are refreshed" in html
    html = render_modal(make_snapshot("pending", any_wide=True, any_narrow=False))
    assert "column type is changed" in html and "Rollup views (hourly" in html
    page: str = make_environment(None).get_template("pages/timescale_data_conversion.html").render(conversion=narrow)
    assert "shared narrow table only" in page


def test_the_manager_can_be_built_without_a_database() -> None:
    """Constructing and querying the manager must never touch the database (it runs on every page render)."""
    manager: ScaleConversionManager = ScaleConversionManager(make_bridge())
    assert manager.overall_state() == "none"
    assert manager.snapshot()["protocols"] == []
    assert isinstance(manager._lock, type(threading.RLock()))


def test_the_helper_module_is_not_in_the_scanned_transports_folder() -> None:
    """``scan_transport_library`` treats every ``*.py`` in ``classes/transports`` as a transport and writes a settings entry for it
    into ``transport_defaults.json``.  This module is a helper, not a transport, so it must live outside that folder."""
    classes_directory: Path = Path(__file__).resolve().parent.parent / "classes"
    assert (classes_directory / "timescale_scale_conversion.py").is_file()
    assert not (classes_directory / "transports" / "timescale_scale_conversion.py").exists()


# --------------------------------------------------------------------------------------------- only maps the project recognizes
def test_recognized_old_unit_applies_only_to_the_documented_change(mgr: RecordingManager) -> None:
    mgr._history = {"eg4_18kpv": {"epv1_all": ScaleChange(1.0, 0.1)}}
    assert mgr.recognized_old_unit("eg4_18kpv", "epv1_all", 1.0, 0.1) == 1.0
    assert mgr.recognized_old_unit("eg4_18kpv", "epv1_all", None, 0.1) == 1.0     # a catalog that never recorded a scale counts as the old one
    assert mgr.recognized_old_unit("my_custom_map", "epv1_all", 1.0, 0.1) is None  # a map the project does not know
    assert mgr.recognized_old_unit("eg4_18kpv", "vbat", 1.0, 0.1) is None          # a metric the project did not change
    assert mgr.recognized_old_unit("eg4_18kpv", "epv1_all", 1.0, 0.5) is None      # the owner picked a different scale
    assert mgr.recognized_old_unit("eg4_18kpv", "epv1_all", 0.5, 0.1) is None      # stored scale is not the documented old one
    assert mgr.recognized_old_unit("eg4_18kpv", "epv1_all", 1.0, None) is None


def test_an_unrecognized_narrow_only_map_never_touches_the_database(mgr: RecordingManager, monkeypatch: pytest.MonkeyPatch) -> None:
    mgr._history = {"eg4_18kpv": {"epv1_all": ScaleChange(1.0, 0.1)}}
    database_calls: list[str] = []

    def record_database_call(*arguments: object, **keywords: object) -> None:
        database_calls.append("opened")

    monkeypatch.setattr(mgr._bridge, "SessionFactory", record_database_call, raising=False)   # the stub bridge has none
    mgr.check_narrow_only("my_custom_map", {"epv1_all": 0.1, "vbat": 1.0})
    assert database_calls == []                                            # nothing was read or written
    assert mgr.overall_state() == "none"
    assert mgr.legacy_factors == {}
    assert mgr.sent == []                                                  # no nag


def test_the_reminder_is_sent_once_per_start_and_never_on_a_timer(mgr: RecordingManager) -> None:
    detect(mgr)
    detect(mgr)                                                            # a reconnect re-registers the schema inside the same process
    detect(mgr)
    reminders: list[tuple[str, str, int]] = [sent for sent in mgr.sent if sent[0] == "MPG data conversion reminder"]
    assert len(reminders) == 1
    assert not any(thread.name.startswith("scale-conversion-reminder") for thread in threading.enumerate())
    assert not hasattr(mgr, "_reminder_loop") and not hasattr(mgr, "_reminder_thread")


def test_a_new_process_reminds_again_and_a_deferred_one_says_where_to_run_it(mgr: RecordingManager) -> None:
    detect(mgr)
    mgr.decline()
    restarted: RecordingManager = RecordingManager(make_bridge())          # MPG restarted: fresh process state
    restarted.db = dict(mgr.db)                                            # the persisted decision survives
    detect(restarted)
    reminders: list[tuple[str, str, int]] = [sent for sent in restarted.sent if sent[0] == "MPG data conversion reminder"]
    assert len(reminders) == 1 and "Timescale DB" in reminders[0][1]


def test_nothing_is_announced_once_the_conversion_is_done(mgr: RecordingManager, monkeypatch: pytest.MonkeyPatch) -> None:
    detect(mgr)
    monkeypatch.setattr(mgr, "_convert_protocol", fake_convert(mgr, ok=True))
    mgr.start()
    wait_until_finished(mgr)
    before: int = len(mgr.sent)
    detect(mgr, columns=())                                                # the next startup finds nothing pending
    assert len(mgr.sent) == before


@pytest.mark.parametrize("name", ["partials/timescale_conversion_modal.html", "pages/timescale_data_conversion.html"])
def test_no_template_syntax_inside_script_blocks(name: str) -> None:
    """Jinja inside ``<script>`` is not JavaScript, so editors flag it as errors.  Server values travel in ``data-`` attributes."""
    source: str = (TEMPLATES / name).read_text(encoding="utf-8")
    bodies: list[str] = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", source, flags=re.S)
    assert bodies, "expected an inline script"
    for body in bodies:
        assert "{{" not in body and "{%" not in body and "{#" not in body


def test_the_modal_banner_carries_the_server_state_in_a_data_attribute() -> None:
    assert 'data-tsconv-state="pending"' in render_modal(make_snapshot("pending"))
    assert 'data-tsconv-state="running"' in render_modal(make_snapshot("running"))


def test_every_recognized_change_matches_the_shipped_map() -> None:
    """``scale_history.json`` is the allow-list, so it and the shipped maps must agree: each listed metric exists in its map, the map
    declares the documented new scale, and the resulting column is DOUBLE PRECISION.  This fails if one is edited without the other."""
    bridge: timescaledb = make_bridge()
    history: dict[str, dict[str, ScaleChange]] = load_scale_history()
    assert history
    for protocol, changes in history.items():
        settings: protocol_settings = protocol_settings(protocol)
        entries: dict[str, registry_map_entry] = {entry.variable_name: entry for entry in settings.get_registry_map(Registry_Type.INPUT)}
        for metric, change in changes.items():
            assert metric in entries, f"{protocol}: {metric} is listed in scale_history.json but missing from the map"
            entry: registry_map_entry = entries[metric]
            assert entry.unit_mod == pytest.approx(change.new_unit), f"{protocol}: {metric} declares {entry.unit_mod}, history says {change.new_unit}"
            decoded_type: object = bridge._decoded_data_type(entry.data_type, entry.unit_mod, entry.adjustments)
            assert bridge._timescale_type(decoded_type, entry.unit_mod) == "DOUBLE PRECISION"


# --------------------------------------------------------------------------------------------- honest progress, two stages
@pytest.mark.parametrize(
    ("state", "wait_event_type", "wait_event", "expected"),
    [
        ("active", "Lock", "relation", "lock held by another session"),
        ("active", "IO", "DataFileRead", "disk I/O"),
        ("active", "IO", "AioIoCompletion", "disk I/O"),
        ("idle in transaction", None, None, "Between database batches"),
        ("active", None, None, "Working"),
        ("active", "Client", "ClientRead", "Working"),
    ],
)
def test_describe_activity_says_what_postgresql_is_doing(state: str, wait_event_type: str | None, wait_event: str | None, expected: str) -> None:
    assert expected in describe_activity(state, wait_event_type, wait_event)


def test_describe_activity_has_nothing_to_say_without_a_statement() -> None:
    assert describe_activity(None, None, None) == ""


class FakePostgresError(Exception):
    def __init__(self, pgcode: str | None) -> None:
        super().__init__("boom")
        self.pgcode: str | None = pgcode


class FakeWrappedError(Exception):
    """Shaped like SQLAlchemy's DBAPIError: the driver's exception is on ``.orig``."""

    def __init__(self, message: str, original: Exception | None) -> None:
        super().__init__(message)
        self.orig: Exception | None = original


def test_is_lock_timeout_recognizes_the_postgres_error_code_and_message() -> None:
    assert is_lock_timeout(FakeWrappedError("x", FakePostgresError("55P03"))) is True
    assert is_lock_timeout(RuntimeError("canceling statement due to lock timeout")) is True
    assert is_lock_timeout(FakeWrappedError("x", FakePostgresError("23505"))) is False
    assert is_lock_timeout(RuntimeError("disk full")) is False


def start_run_clock(manager: ScaleConversionManager, step_seconds_ago: float) -> None:
    """Pretend a run is in progress and the current step began ``step_seconds_ago`` seconds ago."""
    with manager._lock:
        manager._progress.running = True
        manager._progress.started_at = time.time() - step_seconds_ago - 10
        manager._progress.step_started_at = time.time() - step_seconds_ago


def test_a_step_that_cannot_measure_itself_gets_no_eta(mgr: RecordingManager) -> None:
    start_run_clock(mgr, 2700)                                              # 45 minutes into the single all-or-nothing step
    mgr._begin_step("Converting (one all-or-nothing step)", 49.0)
    with mgr._lock:
        mgr._progress.step_started_at = time.time() - 2700
    progress: dict[str, Any] = mgr.progress()
    assert progress["indeterminate"] is True and progress["eta_s"] is None
    assert 2690 <= progress["step_elapsed_s"] <= 2710 and progress["eta_scope"] == "step"
    assert progress["percent"] == 49.0                                      # a position along the steps, not an estimate of time


def test_a_step_that_counts_its_work_gets_an_eta_for_that_step_only(mgr: RecordingManager) -> None:
    start_run_clock(mgr, 600)
    mgr._begin_step("Decompressing", 10.0, fraction=0.0)
    with mgr._lock:
        mgr._progress.step_started_at = time.time() - 600
    mgr._set_phase("Decompressing (5 of 10)", 20.0, step_fraction=0.5)
    progress: dict[str, Any] = mgr.progress()
    assert progress["indeterminate"] is False
    assert progress["eta_s"] is not None and 590 <= progress["eta_s"] <= 610   # half done in 10 minutes -> about 10 more


def test_no_eta_before_the_step_has_enough_data_or_after_the_run(mgr: RecordingManager) -> None:
    start_run_clock(mgr, 600)
    mgr._begin_step("Decompressing", 10.0, fraction=0.01)
    with mgr._lock:
        mgr._progress.step_started_at = time.time() - 600
    assert mgr.progress()["eta_s"] is None                                  # 1% is too little to extrapolate from
    with mgr._lock:
        mgr._progress.step_fraction = 0.5
        mgr._progress.running = False
    assert mgr.progress()["eta_s"] is None and mgr.progress()["indeterminate"] is False


def test_beginning_a_step_clears_the_previous_activity(mgr: RecordingManager) -> None:
    start_run_clock(mgr, 5)
    mgr._set_activity("Waiting on disk I/O.")
    assert mgr.progress()["activity"] == "Waiting on disk I/O."
    mgr._begin_step("Next step", 30.0)
    assert mgr.progress()["activity"] == ""


def test_data_converted_is_announced_on_its_own_before_the_run_finishes(mgr: RecordingManager) -> None:
    detect(mgr)
    start_run_clock(mgr, 5)
    with mgr._lock:
        mgr._progress.protocols_total = 1
    assert mgr.progress()["data_converted"] is False and mgr.progress()["stage"] == "convert"
    mgr._mark_converted(mgr._items["eg4_18kpv"])
    progress: dict[str, Any] = mgr.progress()
    assert progress["converted"] == 1 and progress["data_converted"] is True and progress["stage"] == "rollups"
    announcements: list[tuple[str, str, int]] = [sent for sent in mgr.sent if sent[0] == "MPG data converted"]
    assert len(announcements) == 1
    assert "eg4_18kpv" in announcements[0][1] and "rollup" in announcements[0][1] and "do not need to wait" in announcements[0][1]


def test_a_failed_run_never_announces_converted_data(mgr: RecordingManager, monkeypatch: pytest.MonkeyPatch) -> None:
    detect(mgr)
    monkeypatch.setattr(mgr, "_convert_protocol", fake_convert(mgr, ok=False))
    mgr.start()
    wait_until_finished(mgr)
    assert not any(sent[0] == "MPG data converted" for sent in mgr.sent)
    assert mgr.progress()["converted"] == 0


def test_a_successful_run_sends_the_converted_notice_then_the_finish_notice(mgr: RecordingManager, monkeypatch: pytest.MonkeyPatch) -> None:
    detect(mgr)
    monkeypatch.setattr(mgr, "_convert_protocol", fake_convert(mgr, ok=True))
    mgr.start()
    wait_until_finished(mgr)
    titles: list[str] = [sent[0] for sent in mgr.sent if sent[0] in ("MPG data converted", "MPG data conversion")]
    assert titles == ["MPG data converted", "MPG data conversion"]


def test_the_thermometer_has_places_for_the_step_activity_and_converted_note() -> None:
    html: str = render_modal(make_snapshot("pending"))
    for element in ("tsconv-m-activity", "tsconv-m-converted", "tsconv-m-eta"):
        assert f'id="{element}"' in html
    running: str = render_modal(make_snapshot("running"))
    assert 'id="tsconv-b-activity"' in running and 'id="tsconv-b-converted"' in running
    assert "Two stages" in html and "all-or-nothing" in html


def test_the_tool_page_describes_the_two_stages() -> None:
    page: str = make_environment(None).get_template("pages/timescale_data_conversion.html").render(conversion=make_snapshot("deferred"))
    assert "Two stages" in page and 'id="tsconv-p-activity"' in page and 'id="tsconv-p-converted"' in page


# --------------------------------------------------------------------------------------------- an old map restored after the conversion
def test_reverted_factor_applies_only_to_the_documented_transition_in_reverse(mgr: RecordingManager) -> None:
    mgr._history = {"eg4_18kpv": {"epv1_all": ScaleChange(1.0, 0.1)}}
    assert mgr.reverted_factor("eg4_18kpv", "epv1_all", 0.1, 1.0) == Decimal("0.1")      # converted database, old map restored
    assert mgr.reverted_factor("eg4_18kpv", "epv1_all", 1.0, 0.1) is None                # that is the forward case, not a reversal
    assert mgr.reverted_factor("eg4_18kpv", "epv1_all", 0.1, 0.1) is None                # converted and the map is current: all is well
    assert mgr.reverted_factor("my_custom_map", "epv1_all", 0.1, 1.0) is None            # a map the project does not know
    assert mgr.reverted_factor("eg4_18kpv", "vbat", 0.1, 1.0) is None                    # a metric the project did not change
    assert mgr.reverted_factor("eg4_18kpv", "epv1_all", 0.1, 0.5) is None                # the owner's own scale
    assert mgr.reverted_factor("eg4_18kpv", "epv1_all", 0.5, 1.0) is None
    assert mgr.reverted_factor("eg4_18kpv", "epv1_all", None, 1.0) is None


def test_plan_reverted_narrow_finds_only_the_documented_reversal() -> None:
    history: dict[str, ScaleChange] = {"a": ScaleChange(1.0, 0.1), "b": ScaleChange(1.0, 0.1)}
    assert plan_reverted_narrow({"a": 1.0, "b": 0.1}, {"a": 0.1, "b": 0.1}, history) == {"a": (0.1, 1.0)}
    assert plan_reverted_narrow({"a": 1.0}, {"a": 1.0}, history) == {}                  # never converted: that is just the old scale
    assert plan_reverted_narrow({"a": 0.5}, {"a": 0.1}, history) == {}                  # the owner's own scale
    assert plan_reverted_narrow({"other": 1.0}, {"other": 0.1}, history) == {}          # not documented
    assert plan_reverted_narrow({}, {"a": 0.1}, history) == {}


def test_a_reverted_column_is_written_at_the_stored_scale_as_an_exact_float(mgr: RecordingManager) -> None:
    mgr._history = {"eg4_18kpv": {"epv1_all": ScaleChange(1.0, 0.1)}}
    mgr.begin_detection("eg4_18kpv")
    mgr.record_reverted("eg4_18kpv", "epv1_all", Decimal("0.1"))
    mgr.finish_detection("eg4_18kpv")
    bridge: timescaledb = make_write_bridge(mgr)
    bridge.protocol_metric_mappings["eg4_18kpv"]["epv1_all"] = ("epv1_all", "DOUBLE PRECISION")      # the column is already converted
    wide: dict[str, Any]
    narrow: dict[str, Any]
    wide, narrow = bridge._process_raw_metrics({"epv1_all": 12345, "vbat": 52.4}, "eg4_18kpv")
    assert wide == {"epv1_all": 1234.5, "vbat": 52.4} and isinstance(wide["epv1_all"], float)      # tenths restored, nothing rounded away
    assert narrow == {"epv1_all": 1234.5, "vbat": 52.4}


def test_a_reverted_map_is_announced_once_and_offers_no_conversion(mgr: RecordingManager, caplog: pytest.LogCaptureFixture) -> None:
    mgr._history = {"eg4_18kpv": {"epv1_all": ScaleChange(1.0, 0.1)}}
    with caplog.at_level(logging.WARNING):
        for _ in range(3):                                                             # three schema passes in one process
            mgr.begin_detection("eg4_18kpv")
            mgr.record_reverted("eg4_18kpv", "epv1_all", Decimal("0.1"))
            mgr.finish_detection("eg4_18kpv")
    assert mgr.overall_state() == "none" and mgr.snapshot()["protocols"] == []         # nothing to ask the admin
    assert caplog.text.count("MAP MISMATCH") == 1 and "(x0.1)" in caplog.text
    mismatch: list[tuple[str, str, int]] = [sent for sent in mgr.sent if sent[0] == "MPG map mismatch"]
    assert len(mismatch) == 1 and "eg4_18kpv" in mismatch[0][1]


def test_a_map_that_is_current_again_clears_the_reverted_factor(mgr: RecordingManager) -> None:
    mgr.begin_detection("eg4_18kpv")
    mgr.record_reverted("eg4_18kpv", "epv1_all", Decimal("0.1"))
    mgr.finish_detection("eg4_18kpv")
    assert "eg4_18kpv" in mgr.legacy_factors
    mgr.begin_detection("eg4_18kpv")                                                   # the next start finds the current map
    mgr.finish_detection("eg4_18kpv")
    assert "eg4_18kpv" not in mgr.legacy_factors

