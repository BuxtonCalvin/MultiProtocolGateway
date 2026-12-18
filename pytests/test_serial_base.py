# Description: Unit tests for the serial_base transport (shared client, bus locking, scheduling and command polling).
# File: test_serial_base.py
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

# pyright: reportPrivateUsage=false
# These tests deliberately exercise protected members (_exchange, _log, _parse_version, ...).

"""Unit tests for classes.transports.serial_base, using a minimal fake serial protocol (no hardware)."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import serial
from conftest import DummySettings

from classes.protocol_settings import Data_Type, Registry_Type, WriteMode
from classes.transports import serial_base as serial_base_module
from classes.transports.serial_base import SerialClient, serial_base
from protocol_gateway import Protocol_Gateway, ScrapeGroup

BASE_MODULE = "classes.transports.serial_base"


class FakeClient:
    """Stands in for a framing family's client: echoes the request back as the response."""

    timeout: float = 5

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args: tuple[Any, ...] = args
        self.kwargs: dict[str, Any] = kwargs
        self.connected_calls: int = 0
        self.close_calls: int = 0
        self.on_message: Any = None
        self.last_written: bytes = b""
        self.on_write: Any = None

    def connect(self) -> bool:
        self.connected_calls += 1
        return True

    def close(self) -> None:
        self.close_calls += 1

    def write(self, data: bytes) -> None:
        self.last_written = data
        if self.on_write:
            self.on_write()  # runs after the request is stored, i.e. between a write and its read

    def read(self, reset_buffer: bool = True, frames: int = 1) -> bytes:
        return self.last_written


def _same_port(port: str) -> str:
    """find_usb_serial_port stand-in: every port path resolves to itself."""
    return port


def _port_info(port: str) -> str:
    """get_usb_serial_port_info stand-in."""
    return "mock"


def _no_port(port: str) -> str | None:
    """find_usb_serial_port stand-in for a port that is not plugged in."""
    return None


def _process_registery(raw: dict[int, bytes], registry_map: object = None) -> dict[str, str]:
    """protocol_settings.process_registery stand-in: one variable per command, value is the payload in hex."""
    return {f"v{command}": payload.hex() for command, payload in raw.items()}


class FakeSerial(serial_base):
    """Smallest possible concrete serial protocol: frame = 2 hex chars address + 2 hex chars command."""

    transport_type: str = "scraper"

    def __init__(self, settings: Any) -> None:
        super().__init__(settings)
        self.responses: dict[int, bytes | None] = {}
        self.handshake_ok: bool = True

    def _create_client(self) -> FakeClient:
        return FakeClient(self.port, self.baudrate, **self._serial_parameters())

    def build_frame(self, command: int, info: bytes = b"") -> bytes:
        return f"{self.address:02X}{command:02X}".encode()

    def decode_frame(self, raw_frame: bytes) -> SimpleNamespace | None:
        return SimpleNamespace(raw=raw_frame)

    def _read_command(self, command: int) -> bytes | None:
        return self.responses.get(command)

    def _handshake(self) -> bool:
        return self.handshake_ok


@pytest.fixture(autouse=True)
def isolated_registries(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(serial_base, "clients", {})
    monkeypatch.setattr(serial_base, "_port_locks", {})
    yield


def make(cls: type[serial_base] = FakeSerial, **values: Any) -> Any:
    merged: dict[str, Any] = {"port": "/dev/ttyUSB0", "baudrate": 9600, "address": 2, **values}
    settings = DummySettings(**merged)
    with (
        patch(f"{BASE_MODULE}.find_usb_serial_port", side_effect=_same_port),
        patch(f"{BASE_MODULE}.get_usb_serial_port_info", return_value="mock"),
    ):
        transport: serial_base = cls(settings)  # type: ignore[arg-type]
    transport._log = MagicMock()
    return transport


def fake_protocol(registers: list[int]) -> MagicMock:
    protocol = MagicMock()
    protocol.get_registry_map.return_value = [SimpleNamespace(register=r, variable_name=f"v{r}", read_at_startup=False, write_mode=WriteMode.READ) for r in registers]
    protocol.process_registery.side_effect = _process_registery
    return protocol


# --------------------------------------------------------------------------- #
# construction                                                                #
# --------------------------------------------------------------------------- #

def test_base_class_is_marked_abstract_for_the_web_ui() -> None:
    assert serial_base.transport_type == "base class"


def test_base_class_knows_nothing_about_framing() -> None:
    """A framing family brings its own markers and client; none of that belongs in serial_base."""
    assert not hasattr(serial_base, "SOI")
    assert not hasattr(serial_base, "EOI")
    assert not hasattr(serial_base, "_frame_markers")


def test_subclass_without_create_client_is_rejected() -> None:
    class NoClient(serial_base):
        transport_type: str = "scraper"

    with pytest.raises(NotImplementedError, match="_create_client"):
        make(NoClient)


def test_client_is_created_with_the_port_and_default_serial_parameters() -> None:
    transport = make()
    assert transport.client.args == ("/dev/ttyUSB0", 9600)
    assert transport.client.kwargs == {"bytesize": 8, "parity": serial.PARITY_NONE, "stopbits": 1, "exclusive": True}


def test_exclusive_port_lock_can_be_switched_off() -> None:
    class Shared(FakeSerial):
        EXCLUSIVE_PORT: bool = False

    assert "exclusive" not in make(Shared).client.kwargs


def test_subclass_can_override_serial_parameters() -> None:
    class Even(FakeSerial):
        def _serial_parameters(self) -> dict[str, Any]:
            return {**super()._serial_parameters(), "parity": "E"}

    assert make(Even).client.kwargs["parity"] == "E"


def test_documented_setting_names_are_accepted() -> None:
    """unit_id/baud are the names used in the device docs; address/baudrate are the canonical ones."""
    settings = DummySettings(port="/dev/ttyUSB0", unit_id=5, baud=115200)
    with (
        patch(f"{BASE_MODULE}.find_usb_serial_port", side_effect=_same_port),
        patch(f"{BASE_MODULE}.get_usb_serial_port_info", return_value="mock"),
    ):
        transport = FakeSerial(settings)  # type: ignore[arg-type]
    assert transport.address == 5
    assert transport.addresses == [5]
    assert transport.baudrate == 115200


@pytest.mark.parametrize("address", [-1, 256])
def test_out_of_range_address_is_rejected(address: int) -> None:
    with pytest.raises(ValueError, match="0-255"):
        make(address=address)


def test_subclass_can_narrow_the_address_range() -> None:
    class OneToTwoForty(FakeSerial):
        MIN_ADDRESS = 1
        MAX_ADDRESS = 247

    assert make(OneToTwoForty, address=247).address == 247
    for bad in (0, 248):
        with pytest.raises(ValueError, match="1-247"):
            make(OneToTwoForty, address=bad)


def test_unresolvable_port_is_rejected() -> None:
    settings = DummySettings(port="/dev/nope", address=2)
    with patch(f"{BASE_MODULE}.find_usb_serial_port", return_value=None), pytest.raises(ValueError, match="not valid"):
        FakeSerial(settings)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- #
# shared bus                                                                  #
# --------------------------------------------------------------------------- #

def test_sections_on_same_port_share_one_client_and_lock() -> None:
    first, second = make(address=2), make(address=3)
    assert first.client is second.client
    assert first._get_port_lock() is second._get_port_lock()
    assert len(serial_base.clients) == 1


def test_registry_is_shared_across_subclasses() -> None:
    class Other(FakeSerial):
        pass

    assert make(FakeSerial).client is make(Other).client


def test_different_baudrate_gets_its_own_client_and_lock() -> None:
    first, second = make(baudrate=9600), make(baudrate=115200)
    assert first.client is not second.client
    assert first._get_port_lock() is not second._get_port_lock()


def test_exchanges_from_threads_on_a_shared_port_never_interleave() -> None:
    """Without the port lock a thread could read another thread's response."""
    first, second = make(address=2), make(address=3)
    client: FakeClient = first.client
    client.on_write = lambda: time.sleep(0.0005)  # widen the race window between write and read

    mismatches: list[tuple[bytes, bytes | None]] = []

    def hammer(transport: FakeSerial) -> None:
        for _ in range(200):
            sent: bytes = transport.build_frame(1)
            got: bytes | None = transport._exchange(1)
            if got != sent:
                mismatches.append((sent, got))

    threads: list[threading.Thread] = [threading.Thread(target=hammer, args=(t,)) for t in (first, second)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert mismatches == []


def test_exchange_holds_bus_lock_for_the_round_trip_and_releases_it() -> None:
    transport = make()
    bus_lock = threading.Lock()
    transport.bus_lock = bus_lock
    held_during_write: list[bool] = []
    transport.client.on_write = lambda: held_during_write.append(bus_lock.locked())

    assert transport._exchange(1) == b"0201"
    assert held_during_write == [True]
    assert not bus_lock.locked()


def test_exchange_releases_bus_lock_when_the_client_raises() -> None:
    transport = make()
    bus_lock = threading.Lock()
    transport.bus_lock = bus_lock
    transport.client.on_write = MagicMock(side_effect=OSError("port gone"))

    with pytest.raises(OSError, match="port gone"):
        transport._exchange(1)
    assert not bus_lock.locked()


def test_exchange_without_a_bus_lock_still_works() -> None:
    transport = make()
    assert transport.bus_lock is None
    assert transport._exchange(0x0A) == b"020A"


def test_exchange_joins_list_responses_and_maps_empty_to_none() -> None:
    transport = make()
    transport.client.read = lambda: [b"02", b"01"]  # type: ignore[method-assign]
    assert transport._exchange(1) == b"0201"
    transport.client.read = lambda: b""  # type: ignore[method-assign]
    assert transport._exchange(1) is None


# --------------------------------------------------------------------------- #
# scheduling                                                                  #
# --------------------------------------------------------------------------- #

def test_scrape_target_is_never_empty_so_the_gateway_schedules_the_transport() -> None:
    assert make().scrape_target != ""


def test_scrape_target_identifies_port_protocol_and_address() -> None:
    a2 = make(address=2, protocol_version="proto")
    a3 = make(address=3, protocol_version="proto")
    again = make(address=2, protocol_version="proto")
    other_proto = make(address=2, protocol_version="other")
    assert a2.scrape_target == again.scrape_target
    assert len({a2.scrape_target, a3.scrape_target, other_proto.scrape_target}) == 3
    assert a2.scrape_target == "/dev/ttyUSB0:proto:2"


def test_gateway_builds_one_scrape_group_per_device() -> None:
    """Uses the real Protocol_Gateway grouping: two addresses on one port -> two groups; duplicate sections of one device -> one."""
    from protocol_gateway import Protocol_Gateway

    battery1 = make(address=2, protocol_version="proto")
    battery1_again = make(address=2, protocol_version="proto")
    battery2 = make(address=3, protocol_version="proto")
    for transport in (battery1, battery1_again, battery2):
        transport.read_interval = 10

    gateway: Protocol_Gateway = Protocol_Gateway.__new__(Protocol_Gateway)
    gateway._Protocol_Gateway__transports = [battery1, battery1_again, battery2]  # type: ignore[attr-defined]
    groups: list[ScrapeGroup] = gateway._build_scrape_groups()

    assert len(groups) == 2
    assert sorted(len(g.members) for g in groups) == [1, 2]


def test_interleaved_timeout_scales_with_command_count() -> None:
    transport = make()
    transport.protocolSettings = fake_protocol(list(range(1, 4)))
    assert transport.interleaved_cycle_timeout() == 60.0  # 3 commands * 2 * 5s = 30s: default wins

    transport.protocolSettings = fake_protocol(list(range(1, 11)))
    assert transport.interleaved_cycle_timeout() == 100.0  # 10 commands * 2 * 5s


# --------------------------------------------------------------------------- #
# connection                                                                  #
# --------------------------------------------------------------------------- #

def test_connect_opens_client_and_marks_connected_when_handshake_succeeds() -> None:
    transport = make()
    assert transport.connect() is True
    assert transport.client.connected_calls == 1
    assert transport.connected is True


def test_connect_stays_disconnected_when_handshake_fails() -> None:
    transport = make()
    transport.handshake_ok = False
    assert transport.connect() is False
    assert transport.connected is False


def test_default_handshake_trusts_the_port() -> None:
    assert serial_base._handshake(make()) is True


# --------------------------------------------------------------------------- #
# polling                                                                     #
# --------------------------------------------------------------------------- #

def test_poll_commands_are_the_distinct_registers_in_order() -> None:
    transport = make()
    transport.protocolSettings = fake_protocol([5, 3, 5, 9, 3])
    assert transport._poll_commands() == [5, 3, 9]


def test_poll_commands_without_protocol_is_empty() -> None:
    transport = make()
    transport.protocolSettings = None
    assert transport._poll_commands() == []
    assert transport.read_data() == {}
    assert list(transport.read_data_iter()) == []


def test_read_data_tries_each_command_once_per_cycle() -> None:
    """Rows sharing a command and no reply must cost one attempt, not one timeout per row."""
    transport = make()
    transport.protocolSettings = fake_protocol([1, 1, 2])
    transport._read_command = MagicMock(return_value=None)  # type: ignore[method-assign]
    assert transport.read_data() == {}
    assert [c.args[0] for c in transport._read_command.call_args_list] == [1, 2]


def test_read_data_decodes_all_payloads_in_one_pass() -> None:
    transport = make()
    transport.protocolSettings = fake_protocol([1, 2, 3])
    transport.responses = {1: b"\x01", 3: b"\x03"}  # command 2 does not answer
    assert transport.read_data() == {"v1": "01", "v3": "03"}
    transport.protocolSettings.process_registery.assert_called_once()


def test_read_data_reports_each_command_in_cycle_bookkeeping() -> None:
    transport = make()
    transport.protocolSettings = fake_protocol([1, 2, 3])
    transport.responses = {1: b"\x01", 3: b"\x03"}
    transport._start_cycle_tracking()
    transport.read_data()
    result = transport.get_cycle_result()
    assert (result.expected_units, result.completed_units, result.skipped_units) == (3, 2, 1)
    assert result.is_complete is False


def test_fully_answered_cycle_is_complete_for_bridges() -> None:
    transport = make()
    transport.protocolSettings = fake_protocol([1, 2])
    transport.responses = {1: b"\x01", 2: b"\x02"}
    transport._start_cycle_tracking()
    data = transport.read_data()
    transport.finish_cycle_tracking(data)
    assert transport.cycle_is_complete_for_bridge() is True


def test_partially_answered_cycle_is_not_complete_for_bridges() -> None:
    transport = make()
    transport.protocolSettings = fake_protocol([1, 2])
    transport.responses = {1: b"\x01"}
    transport._start_cycle_tracking()
    data = transport.read_data()
    transport.finish_cycle_tracking(data)
    assert transport.cycle_is_complete_for_bridge() is False


def test_read_data_iter_yields_once_per_command_and_decodes_at_the_end() -> None:
    transport = make()
    transport.protocolSettings = fake_protocol([1, 2, 3])
    transport.responses = {1: b"\x01", 2: b"\x02", 3: b"\x03"}

    steps = 0
    for _ in transport.read_data_iter():
        steps += 1
        assert transport.get_partial_data() == {}, "payloads are decoded together once the last command is in"
    assert steps == 3
    assert transport.get_partial_data() == {"v1": "01", "v2": "02", "v3": "03"}


def test_read_data_iter_owns_cycle_tracking_when_standalone() -> None:
    transport = make()
    transport.protocolSettings = fake_protocol([1, 2])
    transport.responses = {1: b"\x01", 2: b"\x02"}
    list(transport.read_data_iter())
    assert transport.cycle_is_complete_for_bridge() is True
    assert getattr(transport, "_cycle_active", False) is False


def test_read_data_iter_marks_a_cycle_with_a_silent_command_incomplete() -> None:
    transport = make()
    transport.protocolSettings = fake_protocol([1, 2])
    transport.responses = {1: b"\x01"}
    list(transport.read_data_iter())
    assert transport.get_partial_data() == {"v1": "01"}
    assert transport.cycle_is_complete_for_bridge() is False


def test_read_data_iter_leaves_tracking_to_the_group_iterator() -> None:
    """read_group_data_iter starts the cycle and falls back to each member's read_data_iter."""
    transport = make()
    transport.protocolSettings = fake_protocol([1])
    transport.responses = {1: b"\x01"}
    transport._start_cycle_tracking()
    list(transport.read_data_iter())
    assert transport._cycle_active is True, "a non-owner must not finish the cycle"
    assert transport.get_partial_data() == {"v1": "01"}


def test_read_data_iter_releases_the_bus_between_commands() -> None:
    """bus_lock is taken per exchange, never held across a yield, so other transports can take a turn."""
    transport = make()
    transport.protocolSettings = fake_protocol([1, 2, 3])
    transport._read_command = lambda command: transport._exchange(command)  # type: ignore[method-assign]
    bus_lock = threading.Lock()
    transport.bus_lock = bus_lock

    for _ in transport.read_data_iter():
        assert not bus_lock.locked()


# --------------------------------------------------------------------------- #
# lifecycle: cleanup, lazy open, client sharing                                #
# --------------------------------------------------------------------------- #

class LazySerial(FakeSerial):
    """Opens its port in connect() instead of at construction."""

    OPEN_ON_INIT: bool = False


class PickySerial(FakeSerial):
    """Cannot share a client another section opened (for example because it expects different framing)."""

    def _check_shared_client(self, shared: SerialClient) -> None:
        raise ValueError("this section needs a client of its own")


class PickyLazySerial(PickySerial):
    OPEN_ON_INIT: bool = False


class RefusingSerial(FakeSerial):
    """The port cannot be opened."""

    def _create_client(self) -> FakeClient:
        raise OSError("no such device")


class ListenerSerial(FakeSerial):
    """A family that decodes by itself: one pseudo-command and its own decoder, no protocol map."""

    def _poll_commands(self) -> list[int]:
        return [0]

    def _read_command(self, command: int) -> bytes | None:
        return b"\x01\x02"

    def _process_raw(self, raw_data: dict[int, bytes]) -> dict[str, int | float | str]:
        return {"frame": raw_data[0].hex()}


@pytest.fixture
def serial_layer(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keeps the fake serial layer patched for the whole test, for transports that open their port later."""
    monkeypatch.setattr(serial_base_module, "find_usb_serial_port", _same_port)
    monkeypatch.setattr(serial_base_module, "get_usb_serial_port_info", _port_info)
    yield


def build(cls: type[serial_base] = FakeSerial, **values: Any) -> Any:
    merged: dict[str, Any] = {"port": "/dev/ttyUSB0", "baudrate": 9600, "address": 2, **values}
    transport: serial_base = cls(DummySettings(**merged))  # type: ignore[arg-type]
    transport._log = MagicMock()
    return transport


def test_client_property_raises_until_the_port_is_open(serial_layer: None) -> None:
    transport = build(LazySerial)
    with pytest.raises(RuntimeError, match="has not opened its serial port"):
        _ = transport.client
    transport.connect()
    assert transport.client is transport._client


def test_eager_transport_opens_at_construction_and_fails_start_up_if_it_cannot(serial_layer: None) -> None:
    with pytest.raises(OSError, match="no such device"):
        build(RefusingSerial)


def test_lazy_transport_opens_in_connect_and_tolerates_a_missing_port(serial_layer: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(serial_base_module, "find_usb_serial_port", _no_port)
    transport = build(LazySerial)
    assert transport._client is None
    assert transport.connect() is False

    monkeypatch.setattr(serial_base_module, "find_usb_serial_port", _same_port)
    assert transport.connect() is True
    assert transport.client.connected_calls == 1


def test_cleanup_closes_the_client_and_evicts_it_from_the_registry() -> None:
    transport = make()
    client = transport.client
    transport.connect()
    assert transport.connected is True

    transport.cleanup()

    assert client.close_calls == 1
    assert serial_base.clients == {}
    assert transport._client is None
    assert transport.connected is False


def test_a_transport_built_after_cleanup_gets_a_fresh_client() -> None:
    """The reload path: Protocol_Gateway.stop() cleans every old transport before the replacements are built."""
    old = make()
    old_client = old.client
    old.cleanup()

    new = make()
    assert new.client is not old_client
    assert old_client.close_calls == 1
    assert new.client.close_calls == 0


def test_cleanup_is_safe_for_every_section_sharing_a_client() -> None:
    first, second = make(address=2), make(address=3)
    shared = first.client
    first.cleanup()
    second.cleanup()  # the second section finds the registry already empty
    assert shared.close_calls == 2, "closing twice is harmless, and neither call raises"
    assert serial_base.clients == {}


def test_a_late_cleanup_does_not_evict_a_replacement_client() -> None:
    stale = make()
    stale_client = stale.client
    stale.cleanup()
    replacement = make()

    other = make()  # shares the replacement
    assert other.client is replacement.client
    stale._client = stale_client  # an old section whose cleanup runs late
    stale.cleanup()

    assert list(serial_base.clients.values()) == [replacement.client], "the replacement must stay registered"
    assert replacement.client.close_calls == 0, "and must not be closed"
    assert stale_client.close_calls == 2, "only the stale client is closed, again"


def test_cleanup_before_the_port_was_opened_is_safe(serial_layer: None) -> None:
    transport = build(LazySerial)
    transport.cleanup()
    assert transport.connected is False


def test_cleanup_survives_a_client_that_will_not_close() -> None:
    transport = make()
    transport.client.close = MagicMock(side_effect=OSError("stuck"))  # type: ignore[method-assign]
    transport.cleanup()  # must not raise: the gateway cleans up every transport in turn
    transport._log.warning.assert_called()
    assert serial_base.clients == {}


def test_a_section_that_cannot_use_the_shared_client_is_rejected() -> None:
    first = make()
    with pytest.raises(ValueError, match="client of its own"):
        make(PickySerial)
    assert list(serial_base.clients.values()) == [first.client], "the refused section must not disturb the shared client"


def test_a_lazy_section_that_cannot_use_the_shared_client_fails_connect_not_construction(serial_layer: None) -> None:
    build(LazySerial).connect()
    picky = build(PickyLazySerial)
    assert picky.connect() is False
    assert picky.connected is False
    picky._log.warning.assert_called()


def test_the_default_sharing_check_accepts_any_client() -> None:
    first, second = make(address=2), make(address=3)
    assert first.client is second.client


def test_process_raw_defaults_to_the_protocol_map() -> None:
    transport = make()
    transport.protocolSettings = fake_protocol([1])
    assert transport._process_raw({1: b"\x0a"}) == {"v1": "0a"}


def test_process_raw_without_a_protocol_map_is_empty() -> None:
    transport = make()
    transport.protocolSettings = None
    assert transport._process_raw({1: b"\x0a"}) == {}


def test_a_family_can_decode_without_a_protocol_map() -> None:
    transport = make(ListenerSerial)
    transport.protocolSettings = None
    assert transport.read_data() == {"frame": "0102"}

    assert list(transport.read_data_iter()) == [True]
    assert transport.get_partial_data() == {"frame": "0102"}


def test_interleaved_timeout_uses_the_open_clients_timeout() -> None:
    transport = make()
    transport.client.timeout = 7.0
    transport.protocolSettings = fake_protocol(list(range(1, 11)))
    assert transport.interleaved_cycle_timeout() == 140.0  # 10 commands * 2 * 7s


def test_the_default_client_timeout_can_be_overridden(serial_layer: None) -> None:
    class Slow(LazySerial):
        DEFAULT_CLIENT_TIMEOUT: float = 9.0

    transport = build(Slow)
    transport.protocolSettings = fake_protocol(list(range(1, 11)))
    assert transport.interleaved_cycle_timeout() == 180.0  # 10 commands * 2 * 9s


def test_interleaved_timeout_does_not_need_an_open_client(serial_layer: None) -> None:
    transport = build(LazySerial)
    transport.protocolSettings = fake_protocol(list(range(1, 11)))
    assert transport._client is None
    assert transport.interleaved_cycle_timeout() == 100.0  # 10 commands * 2 * the default 5s client timeout


def test_gateway_stop_cleans_up_serial_transports_so_a_reload_reopens_the_port() -> None:
    """Drives the real Protocol_Gateway.stop(), the call a web UI reload makes before it builds the replacements."""
    from pathlib import Path

    from protocol_gateway import Protocol_Gateway

    first, second = make(address=2), make(address=3)
    shared = first.client
    first.connect()
    second.connect()

    stopped = threading.Event()
    stopped.set()
    gateway = Protocol_Gateway.__new__(Protocol_Gateway)
    gateway._Protocol_Gateway__transports = [first, second]  # type: ignore[attr-defined]
    gateway._Protocol_Gateway__stopped_event = stopped  # type: ignore[attr-defined]
    gateway._Protocol_Gateway__running = True  # type: ignore[attr-defined]
    gateway._Protocol_Gateway__stop_requested = threading.Event()  # type: ignore[attr-defined]
    gateway._Protocol_Gateway__connect_threads = []  # type: ignore[attr-defined]
    gateway._Protocol_Gateway__log = MagicMock()  # type: ignore[attr-defined]
    gateway.config_file = Path("config.cfg")

    assert gateway.stop(timeout=1.0) is True
    assert serial_base.clients == {}
    assert first.connected is False
    assert second.connected is False
    assert shared.close_calls == 2

    replacement = make(address=2)
    assert replacement.client is not shared, "the replacement gateway must open the port afresh"


# --------------------------------------------------------------------------- #
# the registry map: custom bus first, then HOLDING (how the shipped serial files are named)
# --------------------------------------------------------------------------- #

def mapped_protocol(custom: list[Any], holding: list[Any]) -> MagicMock:
    """A protocol whose maps live under different registry types."""
    def get_registry_map(registry_type: Registry_Type = Registry_Type.CUSTOM_BUS) -> list[Any]:
        return {Registry_Type.CUSTOM_BUS: custom, Registry_Type.HOLDING: holding}.get(registry_type, [])

    protocol: MagicMock = MagicMock()
    protocol.get_registry_map.side_effect = get_registry_map
    return protocol


def row(register: int, byte: int = 0, data_type: Data_Type = Data_Type.USHORT) -> Any:
    return SimpleNamespace(register=register, register_byte=byte, data_type=data_type, variable_name=f"v{register}_{byte}", read_at_startup=False, write_mode=WriteMode.READ)


def test_a_custom_bus_map_wins_over_a_holding_map() -> None:
    transport: Any = make()
    custom, holding = [row(1)], [row(2)]
    transport.protocolSettings = mapped_protocol(custom, holding)
    assert transport._registry_map() == custom


def test_the_holding_map_is_used_when_there_is_no_custom_bus_map() -> None:
    """The shipped serial and CAN protocols are named *.holding_registry_map.csv, so this is the usual case."""
    transport: Any = make()
    holding: list[Any] = [row(0x4642), row(0x4644)]
    transport.protocolSettings = mapped_protocol([], holding)
    assert transport._registry_map() == holding
    assert transport._poll_commands() == [0x4642, 0x4644]


def test_there_is_no_map_without_a_protocol() -> None:
    transport: Any = make()
    transport.protocolSettings = None
    assert transport._registry_map() == []


# --------------------------------------------------------------------------- #
# the default baud rate                                                       #
# --------------------------------------------------------------------------- #

def construct(cls: type[serial_base], **values: Any) -> Any:
    """Construct without passing a baud rate, so the default is what is tested."""
    with (
        patch(f"{BASE_MODULE}.find_usb_serial_port", side_effect=_same_port),
        patch(f"{BASE_MODULE}.get_usb_serial_port_info", return_value="mock"),
    ):
        return cls(DummySettings(**{"port": "/dev/ttyUSB0", "address": 2, **values}))  # type: ignore[arg-type]


def test_the_baud_rate_defaults_to_9600() -> None:
    assert construct(FakeSerial).baudrate == 9600


def test_a_protocol_can_set_its_devices_usual_baud_rate() -> None:
    class Fast(FakeSerial):
        DEFAULT_BAUDRATE: int = 115200

    assert construct(Fast).baudrate == 115200


def test_the_config_overrides_the_protocols_default_baud_rate() -> None:
    class Fast(FakeSerial):
        DEFAULT_BAUDRATE: int = 115200

    assert construct(Fast, baudrate=9600).baudrate == 9600
    assert construct(Fast, baud=38400).baudrate == 38400, "baud is still accepted as the older name"


# --------------------------------------------------------------------------- #
# rows beyond a short payload                                                  #
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    ("byte", "data_type", "payload_size", "kept"),
    [
        (2, Data_Type.USHORT, 4, True),    # bytes 2 and 3 are the last two
        (3, Data_Type.USHORT, 4, False),   # would need byte 4
        (3, Data_Type.BYTE, 4, True),
        (4, Data_Type.BYTE, 4, False),
        (0, Data_Type.UINT, 4, True),
        (1, Data_Type.UINT, 4, False),
        (0, Data_Type.INT, 3, False),
        (2, Data_Type.ASCII, 5, True),     # text only has to start inside the payload
        (5, Data_Type.ASCII, 5, False),
        (4, Data_Type.STRING, 5, True),
        (0, Data_Type.HEX, 1, True),
        (0, Data_Type.BIT16_FLAGS, 2, True),
        (0, Data_Type.BIT16_FLAGS, 1, False),
        (0, Data_Type.BIT8_FLAGS, 1, True),
    ],
)
def test_a_row_is_kept_only_if_its_bytes_are_in_the_payload(byte: int, data_type: Data_Type, payload_size: int, kept: bool) -> None:
    entry: Any = row(3, byte, data_type)
    assert (make()._entries_within({3: bytes(payload_size)}, [entry]) == [entry]) is kept


def test_a_row_whose_command_did_not_answer_is_dropped() -> None:
    kept: list[Any] = make()._entries_within({3: b"\x00\x01"}, [row(3), row(4)])
    assert [entry.register for entry in kept] == [3]


class Pruning(FakeSerial):
    PRUNE_SHORT_PAYLOADS: bool = True


def recording_protocol(entries: list[Any]) -> MagicMock:
    protocol: MagicMock = MagicMock()
    protocol.get_registry_map.return_value = entries
    protocol.process_registery.return_value = {}
    return protocol


def test_pruning_is_off_by_default_so_existing_transports_are_unchanged() -> None:
    assert serial_base.PRUNE_SHORT_PAYLOADS is False
    transport: Any = make()
    entries: list[Any] = [row(3, 0), row(3, 40)]
    transport.protocolSettings = recording_protocol(entries)
    transport._process_raw({3: b"\x00\x01"})
    assert transport.protocolSettings.process_registery.call_args.kwargs["registry_map"] == entries


def test_with_pruning_on_only_rows_inside_the_payload_are_decoded() -> None:
    transport: Any = make(Pruning)
    inside, beyond = row(3, 0), row(3, 40)
    transport.protocolSettings = recording_protocol([inside, beyond])
    transport._process_raw({3: b"\x00\x01"})
    assert transport.protocolSettings.process_registery.call_args.kwargs["registry_map"] == [inside]


# --------------------------------------------------------------------------- #
# listening, and connecting on demand                                         #
# --------------------------------------------------------------------------- #

def test_listen_returns_the_message_and_connects_first_if_it_must(serial_layer: None) -> None:
    transport: Any = build(LazySerial)
    assert transport._client is None
    transport.connect()
    transport.client.last_written = b"\x01\x02"
    assert transport._listen() == b"\x01\x02"


def test_listen_opens_the_port_itself_when_the_transport_is_not_connected(serial_layer: None) -> None:
    transport: Any = build(LazySerial)
    assert transport._listen() is None, "connected, but nothing has been said yet"
    assert transport.connected is True and transport._client is not None


def test_listen_gives_nothing_when_the_port_cannot_be_opened(serial_layer: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(serial_base_module, "find_usb_serial_port", _no_port)
    transport: Any = build(LazySerial)
    assert transport._listen() is None


def test_a_read_error_disconnects_so_the_next_cycle_reopens(serial_layer: None) -> None:
    transport: Any = build(LazySerial)
    transport.connect()
    transport.client.read = MagicMock(side_effect=OSError("unplugged"))
    assert transport._listen() is None
    assert transport.connected is False


@pytest.mark.parametrize("message", [b"", [b"a", b"b"]], ids=["empty", "a list"])
def test_listen_ignores_an_empty_or_multi_part_read(serial_layer: None, message: Any) -> None:
    transport: Any = build(LazySerial)
    transport.connect()
    transport.client.read = MagicMock(return_value=message)
    assert transport._listen() is None


def test_listen_holds_the_port_lock_while_it_reads(serial_layer: None) -> None:
    transport: Any = build(LazySerial)
    transport.connect()
    free_for_others: list[bool] = []

    def probe(reset_buffer: bool = True, frames: int = 1) -> bytes:
        def try_lock() -> None:
            lock: threading.RLock = transport._get_port_lock()
            acquired: bool = lock.acquire(blocking=False)
            free_for_others.append(acquired)
            if acquired:
                lock.release()

        worker: threading.Thread = threading.Thread(target=try_lock)
        worker.start()
        worker.join()
        return b"\x01"

    transport.client.read = probe
    assert transport._listen() == b"\x01"
    assert free_for_others == [False]


def test_an_exchange_connects_on_demand(serial_layer: None) -> None:
    """A transport that opens its port on connect works on its first read, without anyone connecting it first."""
    transport: Any = build(LazySerial)
    assert transport._client is None
    assert transport._exchange(3) == b"0203"
    assert transport._client is not None


def test_an_exchange_with_the_adapter_unplugged_returns_nothing_instead_of_raising(serial_layer: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(serial_base_module, "find_usb_serial_port", _no_port)
    assert build(LazySerial)._exchange(3) is None


# --------------------------------------------------------------------------- #
# startup rows: read once per connection, in the base class                   #
# --------------------------------------------------------------------------- #

def startup_protocol(rows: list[tuple[int, str, bool]]) -> MagicMock:
    """A protocol whose rows are (register, variable name, read once at startup)."""
    protocol = MagicMock()
    protocol.get_registry_map.return_value = [SimpleNamespace(register=r, variable_name=n, read_at_startup=s, write_mode=WriteMode.READ) for r, n, s in rows]
    protocol.process_registery.side_effect = _process_registery
    return protocol


class CountingSerial(FakeSerial):
    """Counts how many times each command goes to the device."""

    def __init__(self, settings: Any) -> None:
        super().__init__(settings)
        self.sent: list[int] = []

    def _read_command(self, command: int) -> bytes | None:
        self.sent.append(command)
        return self.responses.get(command)


def test_startup_commands_are_read_once_and_served_from_memory_afterwards() -> None:
    transport = make(CountingSerial)
    transport.protocolSettings = startup_protocol([(1, "identity", True), (2, "live", False)])
    transport.responses = {1: b"\x01", 2: b"\x02"}

    first = transport.read_data()
    second = transport.read_data()

    assert transport.sent == [1, 2, 2], "command 1 went to the device once, command 2 every cycle"
    assert first == second, "the cached payload still decodes and publishes every cycle"


def test_a_command_shared_with_a_polled_row_is_not_a_startup_command() -> None:
    transport = make(CountingSerial)
    transport.protocolSettings = startup_protocol([(1, "identity", True), (1, "live_part", False)])
    assert transport._startup_commands() == set()


def test_the_description_row_of_an_enum_follows_the_row_it_describes() -> None:
    """The loader derives <name>_desc without the startup flag; it must not keep the command polled."""
    transport = make(CountingSerial)
    transport.protocolSettings = startup_protocol([(1, "mode", True), (1, "mode_desc", False), (2, "other_desc", False)])
    assert transport._startup_commands() == {1}


def test_a_failed_startup_read_is_tried_again_next_cycle() -> None:
    transport = make(CountingSerial)
    transport.protocolSettings = startup_protocol([(1, "identity", True)])

    transport.read_data()  # no response: nothing is remembered
    transport.responses = {1: b"\x01"}
    transport.read_data()
    transport.read_data()

    assert transport.sent == [1, 1], "retried once it answered, then served from memory"


def test_startup_payloads_are_forgotten_on_reconnect_and_on_release() -> None:
    transport = make(CountingSerial)
    transport.protocolSettings = startup_protocol([(1, "identity", True)])
    transport.responses = {1: b"\x01"}

    transport.read_data()
    transport.connect()  # a new connection: the device may have been replaced or restarted
    transport.read_data()
    assert transport.sent == [1, 1]

    transport._release_client()
    assert transport._startup_payloads == {}


def test_a_startup_payload_can_be_invalidated_after_the_value_changed() -> None:
    transport = make(CountingSerial)
    transport.protocolSettings = startup_protocol([(1, "setting", True), (2, "other", True)])
    transport.responses = {1: b"\x01", 2: b"\x02"}
    transport.read_data()

    transport._invalidate_startup(1)
    transport.read_data()
    assert transport.sent == [1, 2, 1]

    transport._invalidate_startup()
    transport.read_data()
    assert transport.sent == [1, 2, 1, 1, 2]


def test_poll_commands_skip_commands_whose_rows_are_all_read_disabled() -> None:
    transport = make()
    protocol = MagicMock()
    protocol.get_registry_map.return_value = [
        SimpleNamespace(register=1, variable_name="a", read_at_startup=False, write_mode=WriteMode.READ),
        SimpleNamespace(register=2, variable_name="b", read_at_startup=False, write_mode=WriteMode.READDISABLED),
        SimpleNamespace(register=3, variable_name="c", read_at_startup=False, write_mode=WriteMode.READ),
        SimpleNamespace(register=3, variable_name="c_desc", read_at_startup=False, write_mode=WriteMode.READDISABLED),
        SimpleNamespace(register=4, variable_name="d", read_at_startup=False, write_mode=WriteMode.READDISABLED),
        SimpleNamespace(register=4, variable_name="e", read_at_startup=False, write_mode=WriteMode.READ),
    ]
    transport.protocolSettings = protocol
    assert transport._poll_commands() == [1, 3, 4]
