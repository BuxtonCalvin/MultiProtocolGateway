# Description: Unit tests for the serial_pylon scraper transport (version handling, checksum validation, shared RS485 bus).
# File: test_serial_pylon.py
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

"""Unit tests for classes.transports.serial_pylon (no serial hardware required).

Port handling, the shared client, locking and polling are tested in test_serial_base.py, and
SOI/EOI framing in test_serial_frame_transport.py; this module covers the Pylon wire format
(version negotiation, frame layout, checksums) and how Pylon sits on those two layers.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest
from conftest import DummySettings

from classes.protocol_settings import Data_Type, WriteMode
from classes.transports.serial_base import serial_base
from classes.transports.serial_frame_transport import (
    serial_frame_client,
    serial_frame_transport,
)
from classes.transports.serial_pylon import serial_pylon

BASE_MODULE = "classes.transports.serial_base"
FRAME_MODULE = "classes.transports.serial_frame_transport"


@pytest.fixture(autouse=True)
def isolated_registries(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Each test gets empty shared-client/lock registries so tests cannot leak into each other."""
    monkeypatch.setattr(serial_base, "clients", {})
    monkeypatch.setattr(serial_base, "_port_locks", {})
    yield


def _same_port(port: str) -> str:
    """find_usb_serial_port stand-in: every port path resolves to itself."""
    return port


class FakeFrameClient(serial_frame_client):
    """A serial_frame_client in type only: the transport checks the type of its client, but no port is opened."""

    def __init__(self, port: str, baud: int, soi: bytes, eoi: bytes, **kwargs: Any) -> None:  # pyright: ignore[reportMissingSuperCall]
        self.port = port
        self.baud = baud
        self.soi = soi
        self.eoi = eoi
        self.pending_frames = []
        self.callback_lock = threading.Lock()
        self.kwargs: dict[str, Any] = kwargs
        self.connect_calls: int = 0

    def connect(self) -> bool:
        self.connect_calls += 1
        return True

    def close(self) -> None:
        pass


def _process_registery(raw: dict[int, bytes], registry_map: object = None) -> dict[str, str]:
    """protocol_settings.process_registery stand-in: one variable per command, value is the payload in hex."""
    return {f"v{command}": payload.hex() for command, payload in raw.items()}


def log_of(transport: serial_pylon) -> MagicMock:
    """The transport's logger, which make_transport replaced with a MagicMock."""
    return cast(MagicMock, transport._log)


def make_transport(**values: Any) -> serial_pylon:
    """Construct a serial_pylon with the serial layer mocked out."""
    merged: dict[str, Any] = {"port": "/dev/ttyUSB0", "baudrate": 9600, "address": 2, **values}
    settings = DummySettings(**merged)
    with (
        patch(f"{BASE_MODULE}.find_usb_serial_port", side_effect=_same_port),
        patch(f"{BASE_MODULE}.get_usb_serial_port_info", return_value="mock"),
        patch(f"{FRAME_MODULE}.serial_frame_client", new=FakeFrameClient),
    ):
        transport = serial_pylon(settings)  # type: ignore[arg-type]
    transport._log = MagicMock()
    return transport


# --------------------------------------------------------------------------- #
# protocol version                                                             #
# --------------------------------------------------------------------------- #

def test_build_frame_uses_default_version_until_negotiated() -> None:
    transport: serial_pylon = make_transport()
    assert transport.ver == b"\x00"
    frame: bytes = transport.build_frame(0x4642)
    assert frame.startswith(b"2002" + b"4642")  # VER 0x20, ADR 0x02, CID1/CID2
    assert transport.ver == b"\x00", "building a frame must not change the stored version"


def test_build_frame_uses_negotiated_version() -> None:
    transport: serial_pylon = make_transport()
    transport.ver = b"\x25"
    assert transport.build_frame(0x4642).startswith(b"2502" + b"4642")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (b"20", b"\x20"),
        (b"2A", b"\x2a"),
        (b"00", None),      # zero means "unknown"
        (b"2", None),       # wrong length
        (b"ZZ", None),      # not hex
        (None, None),
        (32, None),
    ],
)
def test_parse_version(value: Any, expected: bytes | None) -> None:
    assert serial_pylon._parse_version(value) == expected


def test_connect_stores_negotiated_version_as_raw_byte() -> None:
    transport: serial_pylon = make_transport()
    # the battery reports its version as ASCII hex; it must be stored raw so build_frame hex-encodes it once
    transport.read_variable = MagicMock(side_effect=[b"20", {"battery_name": "US2000"}])  # type: ignore[method-assign]
    transport.connect()
    assert transport.ver == b"\x20"
    assert transport.connected is True
    assert transport.build_frame(0x4642).startswith(b"2002")


def test_connect_with_unusable_version_keeps_default() -> None:
    transport: serial_pylon = make_transport()
    transport.read_variable = MagicMock(side_effect=[b"ZZ", None])  # type: ignore[method-assign]
    transport.connect()
    assert transport.ver == b"\x00"
    assert transport.build_frame(0x4642).startswith(b"2002")


# --------------------------------------------------------------------------- #
# checksum validation                                                          #
# --------------------------------------------------------------------------- #

def test_decode_frame_round_trip_with_info() -> None:
    transport: serial_pylon = make_transport()
    # build_frame() output has no SOI/EOI, i.e. it looks like what serial_frame_client.read() returns
    frame: bytes = transport.build_frame(0x4642, b"\x02")
    decoded: SimpleNamespace | None = transport.decode_frame(frame)
    assert decoded is not None
    assert decoded.ver == b"20"
    assert decoded.adr == b"02"
    assert decoded.cid1 == b"46"
    assert decoded.info == b"02"


def test_decode_frame_rejects_bad_checksum() -> None:
    transport: serial_pylon = make_transport()
    frame: bytes = transport.build_frame(0x4642, b"\x02")
    corrupted: bytes = frame[:-1] + (b"0" if frame[-1:] != b"0" else b"1")
    assert transport.decode_frame(corrupted) is None
    log: MagicMock = log_of(transport)
    log.warning.assert_called()
    message = str(log.warning.call_args.args[0])
    assert "expected" in message and "got" in message


def test_decode_frame_checksum_comparison_is_case_insensitive() -> None:
    transport: serial_pylon = make_transport()
    frame: bytes = transport.build_frame(0x4642)
    assert transport.decode_frame(frame[:-4] + frame[-4:].lower()) is not None


def test_decode_frame_can_ignore_checksum_errors() -> None:
    transport: serial_pylon = make_transport(ignore_checksum_errors=True)
    frame: bytes = transport.build_frame(0x4642)
    corrupted: bytes = frame[:-1] + (b"0" if frame[-1:] != b"0" else b"1")
    decoded: SimpleNamespace | None = transport.decode_frame(corrupted)
    assert decoded is not None
    assert decoded.cid1 == b"46"


def test_decode_frame_rejects_truncated_frame() -> None:
    transport: serial_pylon = make_transport()
    assert transport.decode_frame(b"2002464") is None
    assert transport.decode_frame(b"") is None


# --------------------------------------------------------------------------- #
# polling (payload extraction; the polling loop itself is in test_serial_base)  #
# --------------------------------------------------------------------------- #

def fake_protocol(registers: list[int]) -> MagicMock:
    protocol = MagicMock()
    # data_type ASCII: payload pruning only needs such a row to start inside the payload
    protocol.get_registry_map.return_value = [
        SimpleNamespace(register=r, variable_name=f"v{r}", data_type=Data_Type.ASCII, register_byte=0, read_at_startup=False, write_mode=WriteMode.READ) for r in registers
    ]
    protocol.process_registery.side_effect = _process_registery
    return protocol


def test_read_data_skips_corrupt_frames_and_keeps_good_ones() -> None:
    transport: serial_pylon = make_transport()
    # 0x4651 / 0x4692 payloads pass through untouched; analog (0x4642) and alarm (0x4644) responses are split into blocks
    transport.protocolSettings = fake_protocol([0x4651, 0x4692])
    good: bytes = transport.build_frame(0x4651, b"\x01\x02")
    bad: bytes = transport.build_frame(0x4692, b"\x01\x02")
    bad = bad[:-1] + (b"0" if bad[-1:] != b"0" else b"1")
    transport._exchange = MagicMock(side_effect=[good, bad])  # type: ignore[method-assign]
    assert transport.read_data() == {"v18001": "0102"}


def test_adr_byte_follows_address_setting() -> None:
    assert make_transport(address=5).adr == b"\x05"
    assert make_transport(address=0).adr == b"\x00"


def test_is_a_serial_base_scraper_with_literal_transport_type() -> None:
    """The web UI scanner reads transport_type with ast, so it must be declared in serial_pylon itself."""
    assert issubclass(serial_pylon, serial_base)
    assert "transport_type" in vars(serial_pylon)
    assert serial_pylon.transport_type == "scraper"


# --------------------------------------------------------------------------- #
# how Pylon sits on serial_frame_transport and serial_base                     #
# --------------------------------------------------------------------------- #

def test_pylon_is_a_command_response_member_of_the_soi_eoi_family() -> None:
    assert issubclass(serial_pylon, serial_frame_transport)
    assert issubclass(serial_pylon, serial_base)
    assert serial_pylon.LISTEN_ONLY is False, "the battery only answers when asked"


def test_pylon_opens_its_port_at_start_up_with_an_exclusive_lock() -> None:
    transport: serial_pylon = make_transport()
    assert transport._client is not None, "eager: a missing adapter must stop the gateway, as it always did"
    client: FakeFrameClient = cast(FakeFrameClient, transport.client)
    assert client.kwargs["exclusive"] is True
    assert client.kwargs["bytesize"] == 8


def test_pylon_frame_markers_are_fixed_and_not_configurable() -> None:
    transport: serial_pylon = make_transport(soi="02", eoi="03")
    client: FakeFrameClient = cast(FakeFrameClient, transport.client)
    assert transport._markers == (b"~", b"\r")
    assert (client.soi, client.eoi) == (b"~", b"\r")


def test_async_mode_is_rejected_for_a_command_response_protocol() -> None:
    with pytest.raises(ValueError, match="async_mode cannot be used"):
        make_transport(async_mode="true")


def test_read_timeout_is_configurable() -> None:
    transport: serial_pylon = make_transport(timeout="2.5")
    transport.connect()
    assert transport.client.timeout == 2.5


def test_polling_goes_through_the_command_loop_not_the_listen_path() -> None:
    transport: serial_pylon = make_transport()
    transport.protocolSettings = fake_protocol([0x4642, 0x4644])
    assert transport._poll_commands() == [0x4642, 0x4644]
