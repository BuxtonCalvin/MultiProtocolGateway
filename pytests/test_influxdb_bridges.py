# Description: Unit tests for the InfluxDB v1/v3 bridge backlog, stale-data and shutdown behavior
# File: test_influxdb_bridges.py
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

"""Tests for influxdb_out / influxdb3_out: single-copy backlog, stale-data throttling, clean shutdown."""

from __future__ import annotations

import pickle
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock

import pytest
from conftest import DummySettings
from influxdb.exceptions import InfluxDBClientError  # type: ignore[import-untyped]

from classes.transports.influxdb3_out import influxdb3_out
from classes.transports.influxdb_out import influxdb_out
from classes.transports.transport_base import transport_base

Bridge = influxdb_out | influxdb3_out


def _make_bridge(
    bridge_cls: type[Bridge],
    settings_cls: type[DummySettings],
    backlog_file: Path,
    **overrides: Any,
) -> Bridge:
    """Build a bridge with persistent storage pointed at a temp file and no real server."""
    values: dict[str, Any] = {
        "enable_persistent_storage": "false",  # avoid touching the real backlogs folder
        "batch_size": 100,
        "batch_timeout": 1_000_000.0,
    }
    values.update(overrides)
    bridge: Bridge = bridge_cls(settings_cls(**values))
    bridge.enable_persistent_storage = True
    bridge.backlog_file = backlog_file
    bridge.last_batch_time = time.time()  # so the batch timeout does not trigger a flush
    return bridge


def _set_online(bridge: Bridge, monkeypatch: pytest.MonkeyPatch, online: bool) -> None:
    monkeypatch.setattr(bridge, "_check_connection", lambda: online)


def _source(settings_cls: type[DummySettings]) -> transport_base:
    return transport_base(settings_cls(name="transport.src", device_serial_number="SN1"))


def _saved_backlog(path: Path) -> list[dict[str, object]]:
    loaded: object = pickle.loads(path.read_bytes())  # noqa: S301 - test reads its own tmp file
    assert isinstance(loaded, list)
    return [p for p in loaded if isinstance(p, dict)] # type: ignore


def _field_values(points: list[dict[str, object]], name: str) -> list[object]:
    values: list[object] = []
    for point in points:
        fields: object = point["fields"]
        assert isinstance(fields, dict)
        values.append(fields[name]) # type: ignore
    return values


@pytest.mark.parametrize("bridge_cls", [influxdb_out, influxdb3_out])
def test_offline_points_are_stored_once_and_in_order(
    bridge_cls: type[Bridge],
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Points captured offline live only in the backlog (no batch copy), older batch points first."""
    bridge: Bridge = _make_bridge(bridge_cls, dummy_settings, tmp_path / "b.pkl")
    source: transport_base = _source(dummy_settings)

    # One point captured while online, still waiting in the in-memory batch.
    _set_online(bridge, monkeypatch, True)  # noqa: FBT003
    bridge.write_data({"a": 0}, source)
    assert len(bridge.batch_points) == 1

    # Connection drops: two more points arrive.
    _set_online(bridge, monkeypatch, False)  # noqa: FBT003
    bridge.write_data({"a": 1}, source)
    bridge.write_data({"a": 2}, source)

    assert bridge.batch_points == []
    assert _field_values(bridge.backlog_points, "a") == [0.0, 1.0, 2.0]
    assert _field_values(_saved_backlog(tmp_path / "b.pkl"), "a") == [0.0, 1.0, 2.0]


@pytest.mark.parametrize("bridge_cls", [influxdb_out, influxdb3_out])
def test_failed_batch_flush_backlogs_points_with_single_save(
    bridge_cls: type[Bridge],
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A batch that cannot be delivered moves to the backlog once, with one file write."""
    bridge: Bridge = _make_bridge(bridge_cls, dummy_settings, tmp_path / "b.pkl")
    source: transport_base = _source(dummy_settings)

    _set_online(bridge, monkeypatch, True)  # noqa: FBT003
    for i in range(3):
        bridge.write_data({"a": i}, source)
    assert len(bridge.batch_points) == 3

    _set_online(bridge, monkeypatch, False)  # noqa: FBT003
    save_spy: MagicMock = MagicMock(wraps=bridge._save_backlog)  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(bridge, "_save_backlog", save_spy)
    bridge._flush_batch()  # pyright: ignore[reportPrivateUsage]

    assert bridge.batch_points == []
    assert _field_values(bridge.backlog_points, "a") == [0.0, 1.0, 2.0]
    assert save_spy.call_count == 1


@pytest.mark.parametrize("bridge_cls", [influxdb_out, influxdb3_out])
def test_backlog_trims_oldest_points_when_full(
    bridge_cls: type[Bridge],
    dummy_settings: type[DummySettings],
    tmp_path: Path,
) -> None:
    """max_backlog_size keeps the newest points."""
    bridge: Bridge = _make_bridge(bridge_cls, dummy_settings, tmp_path / "b.pkl", max_backlog_size=3)
    points: list[dict[str, object]] = [{"measurement": "m", "tags": {}, "fields": {"a": i}} for i in range(5)]

    bridge._add_points_to_backlog(points)  # pyright: ignore[reportPrivateUsage]

    assert _field_values(bridge.backlog_points, "a") == [2, 3, 4]


@pytest.mark.parametrize("bridge_cls", [influxdb_out, influxdb3_out])
def test_disabled_persistence_discards_points_without_error(
    bridge_cls: type[Bridge],
    dummy_settings: type[DummySettings],
    tmp_path: Path,
) -> None:
    """With persistent storage off, undeliverable points are dropped (and logged), never stored."""
    bridge: Bridge = _make_bridge(bridge_cls, dummy_settings, tmp_path / "b.pkl")
    bridge.enable_persistent_storage = False

    bridge._add_points_to_backlog([{"measurement": "m", "tags": {}, "fields": {"a": 1}}])  # pyright: ignore[reportPrivateUsage]

    assert bridge.backlog_points == []
    assert not (tmp_path / "b.pkl").exists()


@pytest.mark.parametrize("bridge_cls", [influxdb_out, influxdb3_out])
def test_stale_reconnect_is_requested_capped_and_throttled(
    bridge_cls: type[Bridge],
    dummy_settings: type[DummySettings],
    tmp_path: Path,
) -> None:
    """Reconnect requests start at the first stale detection, are spaced by retry_delay_mins,
    stop at max_stale_attempts, and reset once the data changes."""
    bridge: Bridge = _make_bridge(
        bridge_cls,
        dummy_settings,
        tmp_path / "b.pkl",
        stale_data_timeout=300,
        max_stale_attempts=2,
        retry_delay_mins=5,
    )
    reconnect: MagicMock = MagicMock()
    bridge.request_upstream_reconnect = reconnect
    bridge.send_message = MagicMock()

    t0: datetime = datetime(2026, 1, 1, tzinfo=timezone.utc)
    frozen: dict[str, int | float | str] = {"soc": 50.0}

    def step(seconds: int, row: dict[str, int | float | str]) -> None:
        ts: datetime = t0 + timedelta(seconds=seconds)
        stale: bool = bridge._check_is_stale("src", row, ts)  # pyright: ignore[reportPrivateUsage]
        bridge._commit_transport_state("src", row, ts, stale)  # pyright: ignore[reportPrivateUsage]

    step(0, frozen)          # first sighting, starts the unchanged timer
    step(200, frozen)        # unchanged, not yet stale
    assert reconnect.call_count == 0

    step(400, frozen)        # stale -> attempt 1
    assert reconnect.call_count == 1
    step(410, frozen)        # throttled (< 5 min since attempt 1)
    assert reconnect.call_count == 1

    step(710, frozen)        # 5+ min after attempt 1 -> attempt 2
    assert reconnect.call_count == 2
    step(1200, frozen)       # cap reached
    assert reconnect.call_count == 2

    step(1300, {"soc": 51.0})  # data changed -> reset
    state = bridge._stale_registry["src"]  # pyright: ignore[reportPrivateUsage]
    assert state["is_stale"] is False
    assert state["stale_event_count"] == 0

    step(1300 + 400, {"soc": 51.0})  # stale again -> a fresh set of attempts
    assert reconnect.call_count == 3


@pytest.mark.parametrize("bridge_cls", [influxdb_out, influxdb3_out])
def test_cleanup_saves_pending_batch_to_backlog_when_offline(
    bridge_cls: type[Bridge],
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gateway stop/reload (cleanup) must not lose pending batch points when the server is down."""
    bridge: Bridge = _make_bridge(bridge_cls, dummy_settings, tmp_path / "b.pkl")
    source: transport_base = _source(dummy_settings)
    client: MagicMock = MagicMock()
    bridge.client = client

    _set_online(bridge, monkeypatch, True)  # noqa: FBT003
    bridge.write_data({"a": 1}, source)
    bridge.write_data({"a": 2}, source)
    assert len(bridge.batch_points) == 2

    bridge.connected = False
    bridge.cleanup()

    assert _field_values(_saved_backlog(tmp_path / "b.pkl"), "a") == [1.0, 2.0]
    assert bridge.batch_points == []
    client.close.assert_called_once()
    assert bridge.client is None


@pytest.mark.parametrize("bridge_cls", [influxdb_out, influxdb3_out])
def test_cleanup_writes_pending_batch_when_connected_and_is_idempotent(
    bridge_cls: type[Bridge],
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When connected, cleanup writes the pending batch directly; repeat calls do nothing."""
    bridge: Bridge = _make_bridge(bridge_cls, dummy_settings, tmp_path / "b.pkl")
    source: transport_base = _source(dummy_settings)
    client: MagicMock = MagicMock()
    bridge.client = client

    _set_online(bridge, monkeypatch, True)  # noqa: FBT003
    bridge.write_data({"a": 1}, source)
    bridge.write_data({"a": 2}, source)
    bridge.connected = True

    write_call: MagicMock = client.write_points if isinstance(bridge, influxdb_out) else client.write

    bridge.cleanup()
    bridge.cleanup()  # second call (and a later __del__) must be a no-op

    assert write_call.call_count == 1
    assert bridge.backlog_points == []
    assert client.close.call_count == 1


# ----------------------------------------------------------------------------------------------------------------------
# influxdb_out write failures: type conflicts, refused data and oversized requests must not look like a lost connection
# ----------------------------------------------------------------------------------------------------------------------

# The exact error text InfluxDB 1.x produced in the field: a JSON body whose quotes are backslash-escaped once str()'d.
_CONFLICT_BODY: str = (
    '{"error":"partial write: field type conflict: input field \\"{field}\\" on measurement \\"device_data\\" '
    'is type string, already exists as type float dropped=1"}'
)


def _conflict_error(field: str) -> InfluxDBClientError:
    """Build the 400 error InfluxDB returns for a field whose type disagrees with the stored schema."""
    return InfluxDBClientError(_CONFLICT_BODY.replace("{field}", field), 400)


class _ScriptedClient:
    """InfluxDB client double: raises queued errors in order, then accepts every write, recording what it was sent."""

    def __init__(self, errors: list[Exception] | None = None, max_points: int | None = None) -> None:
        self.errors: list[Exception] = errors or []
        self.max_points: int | None = max_points
        self.requests: list[list[dict[str, object]]] = []

    def write_points(self, points: list[dict[str, object]]) -> bool:
        if self.errors:
            raise self.errors.pop(0)
        if self.max_points is not None and len(points) > self.max_points:
            raise InfluxDBClientError('{"error":"Request Entity Too Large"}', 413)
        self.requests.append(points)
        return True


def _online_bridge(
    settings_cls: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    client: _ScriptedClient,
) -> influxdb_out:
    """An influxdb_out that believes it is connected to ``client``, with reconnect attempts recorded on the bridge."""
    bridge: influxdb_out = cast(influxdb_out, _make_bridge(influxdb_out, settings_cls, tmp_path / "b.pkl"))
    bridge.client = cast(Any, client)
    bridge.connected = True
    _set_online(bridge, monkeypatch, True)  # noqa: FBT003
    return bridge


def _wide_point(transport: str = "transport.src", **fields: object) -> dict[str, object]:
    return {"measurement": "device_data", "tags": {"transport": transport}, "fields": dict(fields)}


def test_conflict_pattern_matches_the_escaped_error_body() -> None:
    """The learned conflict comes out of the real (escaped) error text, which the old pattern never matched."""
    bridge_error: InfluxDBClientError = _conflict_error("serial_number")
    from classes.transports.influxdb_out import _FIELD_CONFLICT_RE  # pyright: ignore[reportPrivateUsage]

    assert _FIELD_CONFLICT_RE.findall(str(bridge_error)) == [("serial_number", "device_data", "float")]
    plain: str = 'field type conflict: input field "a" on measurement "m" is type string, already exists as type integer'
    assert _FIELD_CONFLICT_RE.findall(plain) == [("a", "m", "integer")]


def test_field_conflict_is_renamed_without_reconnecting(
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A type conflict is learned from the 400, the field renamed and the batch rewritten; the link stays up."""
    client: _ScriptedClient = _ScriptedClient(errors=[_conflict_error("serial_number")])
    bridge: influxdb_out = _online_bridge(dummy_settings, tmp_path, monkeypatch, client)
    reconnect: MagicMock = MagicMock(return_value=True)
    monkeypatch.setattr(bridge, "_attempt_reconnect", reconnect)
    bridge.batch_points = [_wide_point(serial_number="ABC123", voltage=1.0)]

    bridge._flush_batch()  # pyright: ignore[reportPrivateUsage]

    assert reconnect.call_count == 0
    assert bridge.connected is True
    assert bridge.backlog_points == []
    assert len(client.requests) == 1
    fields: object = client.requests[0][0]["fields"]
    assert isinstance(fields, dict)
    assert "serial_number_src" in fields
    assert "serial_number" not in fields


def test_several_conflicting_fields_are_learned_one_round_at_a_time(
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """InfluxDB names one field per rejection, so two conflicting fields take two rename rounds, all in one flush."""
    client: _ScriptedClient = _ScriptedClient(errors=[_conflict_error("serial_number"), _conflict_error("model")])
    bridge: influxdb_out = _online_bridge(dummy_settings, tmp_path, monkeypatch, client)
    bridge.batch_points = [_wide_point(serial_number="ABC", model="X", voltage=1.0)]

    bridge._flush_batch()  # pyright: ignore[reportPrivateUsage]

    assert bridge.connected is True
    fields: object = client.requests[0][0]["fields"]
    assert isinstance(fields, dict)
    assert {"serial_number_src", "model_src", "voltage"} <= set(cast(dict[str, object], fields))


def test_refused_data_is_discarded_and_does_not_drop_the_connection(
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 400 that is not a type conflict cannot be fixed by resending: drop it, keep the connection, do not backlog."""
    client: _ScriptedClient = _ScriptedClient(errors=[InfluxDBClientError('{"error":"unable to parse"}', 400)])
    bridge: influxdb_out = _online_bridge(dummy_settings, tmp_path, monkeypatch, client)
    reconnect: MagicMock = MagicMock(return_value=True)
    monkeypatch.setattr(bridge, "_attempt_reconnect", reconnect)
    bridge.batch_points = [_wide_point(a=1.0)]

    bridge._flush_batch()  # pyright: ignore[reportPrivateUsage]

    assert reconnect.call_count == 0
    assert bridge.connected is True
    assert bridge.backlog_points == []
    assert bridge.batch_points == []


def test_unreachable_server_still_reconnects_and_backlogs(
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A network failure keeps the old behavior: try to reconnect, and on failure queue the points and go offline."""
    client: _ScriptedClient = _ScriptedClient(errors=[ConnectionError("refused")])
    bridge: influxdb_out = _online_bridge(dummy_settings, tmp_path, monkeypatch, client)
    reconnect: MagicMock = MagicMock(return_value=False)
    monkeypatch.setattr(bridge, "_attempt_reconnect", reconnect)
    bridge.batch_points = [_wide_point(a=1.0)]

    bridge._flush_batch()  # pyright: ignore[reportPrivateUsage]

    assert reconnect.call_count == 1
    assert bridge.connected is False
    assert _field_values(bridge.backlog_points, "a") == [1.0]


def test_backlog_is_flushed_in_chunks_below_the_request_limit(
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A large backlog is sent in several requests (not one 413-sized body) and is empty and saved afterwards."""
    client: _ScriptedClient = _ScriptedClient(max_points=100)
    bridge: influxdb_out = _online_bridge(dummy_settings, tmp_path, monkeypatch, client)
    bridge.backlog_points = [{**_wide_point(a=float(i)), "_backlog_time": time.time()} for i in range(250)]

    bridge._flush_backlog()  # pyright: ignore[reportPrivateUsage]

    assert [len(request) for request in client.requests] == [100, 100, 50]
    assert bridge.backlog_points == []
    assert _saved_backlog(tmp_path / "b.pkl") == []
    assert all("_backlog_time" not in point for request in client.requests for point in request)


def test_oversized_chunk_is_split_until_the_server_accepts_it(
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If the server's limit is below the chunk size, the 413 halves the request instead of failing the flush."""
    client: _ScriptedClient = _ScriptedClient(max_points=30)
    bridge: influxdb_out = _online_bridge(dummy_settings, tmp_path, monkeypatch, client)
    bridge.backlog_points = [{**_wide_point(a=float(i)), "_backlog_time": time.time()} for i in range(100)]

    bridge._flush_backlog()  # pyright: ignore[reportPrivateUsage]

    assert bridge.backlog_points == []
    assert sum(len(request) for request in client.requests) == 100
    assert max(len(request) for request in client.requests) <= 30


def test_backlog_flush_keeps_undelivered_chunks_when_the_server_goes_away(
    dummy_settings: type[DummySettings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chunks already delivered leave the backlog; the failed chunk and everything after it stay queued."""
    client: _ScriptedClient = _ScriptedClient()
    bridge: influxdb_out = _online_bridge(dummy_settings, tmp_path, monkeypatch, client)
    bridge.backlog_points = [{**_wide_point(a=float(i)), "_backlog_time": time.time()} for i in range(250)]
    original_write: Any = client.write_points
    calls: list[int] = []

    def flaky_write(points: list[dict[str, object]]) -> bool:
        calls.append(len(points))
        if len(calls) == 2:
            raise ConnectionError("link dropped")
        return cast(bool, original_write(points))

    monkeypatch.setattr(client, "write_points", flaky_write)

    bridge._flush_backlog()  # pyright: ignore[reportPrivateUsage]

    assert len(bridge.backlog_points) == 150
    assert _field_values(bridge.backlog_points, "a")[0] == 100.0
    assert bridge.connected is True


# ----------------------------------------------------------------------------------------------------------------------
# influxdb_out settings: backlog_storage_path / backlog_file_name, and the use_utc_timestamp setting
# ----------------------------------------------------------------------------------------------------------------------


def test_backlog_storage_path_and_file_name_are_read(dummy_settings: type[DummySettings], tmp_path: Path) -> None:
    """The TimescaleDB-style key names configure the Influx bridge's backlog."""
    bridge: influxdb_out = cast(influxdb_out, _make_bridge(
        influxdb_out, dummy_settings, tmp_path / "b.pkl",
        backlog_storage_path="my_backlogs", backlog_file_name="influxdb_out_backlog",
    ))

    assert bridge.backlog_storage_path == "my_backlogs"
    assert bridge.backlog_file_name == "influxdb_out_backlog"
    assert bridge._resolve_backlog_file(tmp_path) == tmp_path / "influxdb_out_backlog.pkl"  # pyright: ignore[reportPrivateUsage]


def test_legacy_persistent_storage_path_is_still_honored(dummy_settings: type[DummySettings], tmp_path: Path) -> None:
    """A config that only has the older persistent_storage_path key keeps its directory and the old file name."""
    bridge: influxdb_out = cast(influxdb_out, _make_bridge(
        influxdb_out, dummy_settings, tmp_path / "b.pkl", persistent_storage_path="old_dir",
    ))

    assert bridge.backlog_storage_path == "old_dir"
    expected: Path = tmp_path / f"influxdb_backlog_{bridge.transport_name}.pkl"
    assert bridge._resolve_backlog_file(tmp_path) == expected  # pyright: ignore[reportPrivateUsage]


def test_existing_backlog_file_is_renamed_to_the_configured_name(dummy_settings: type[DummySettings], tmp_path: Path) -> None:
    """Points already queued under the historical file name follow the new backlog_file_name."""
    bridge: influxdb_out = cast(influxdb_out, _make_bridge(
        influxdb_out, dummy_settings, tmp_path / "b.pkl", backlog_file_name="renamed.pkl",
    ))
    legacy: Path = tmp_path / f"influxdb_backlog_{bridge.transport_name}.pkl"
    legacy.write_bytes(b"queued")

    resolved: Path = bridge._resolve_backlog_file(tmp_path)  # pyright: ignore[reportPrivateUsage]

    assert resolved == tmp_path / "renamed.pkl"
    assert resolved.read_bytes() == b"queued"
    assert not legacy.exists()


def test_backlog_file_name_cannot_leave_the_storage_directory(dummy_settings: type[DummySettings], tmp_path: Path) -> None:
    """Only the last path component of backlog_file_name is used."""
    bridge: influxdb_out = cast(influxdb_out, _make_bridge(
        influxdb_out, dummy_settings, tmp_path / "b.pkl", backlog_file_name="../../escape",
    ))

    assert bridge._resolve_backlog_file(tmp_path).parent == tmp_path  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize(("value", "expected_zone_is_utc"), [("true", True), ("false", False)])
def test_use_utc_timestamp_selects_the_bridge_timezone(
    dummy_settings: type[DummySettings], tmp_path: Path, value: str, expected_zone_is_utc: bool,
) -> None:
    """use_utc_timestamp picks the zone the bridge reports (it never changes the stored epoch time)."""
    bridge: influxdb_out = cast(influxdb_out, _make_bridge(influxdb_out, dummy_settings, tmp_path / "b.pkl", use_utc_timestamp=value))

    assert (bridge.machine_timezone == "UTC") is expected_zone_is_utc
