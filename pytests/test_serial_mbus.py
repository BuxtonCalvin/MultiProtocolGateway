# Description: Unit tests for the M-Bus transports (serial_mbus over RS485 and serial_network_mbus over TCP), the M-Bus codec and the socomec_countis_p_mbus protocol.
# File: test_serial_mbus.py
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
# These tests deliberately exercise protected members (_needed_telegrams, _encode_value, _process_raw, _round_trip, ...).
"""
Unit tests for the M-Bus transports.

The frames are built here from the EN 13757 rules (a short frame is 10 C A checksum 16, a long frame is 68 L L 68 C A CI data
checksum 16, and a record is DIF, VIF and a little-endian value), and the record sequences are those of the Countis P M-BUS
tables.  The transports run against a simulated meter that answers REQ_UD2 with the next telegram, checks the frame count bit
toggles, and answers a reset with E5.  No hardware is involved: the serial port and the TCP server are fakes.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from conftest import DummySettings
from network_support import FakeSerialServer, ServerFactory, make_transport
from serial_support import FakePort, install_serial_layer

from classes.protocol_settings import Registry_Type, protocol_settings
from classes.transports import serial_length_transport as length_module
from classes.transports.serial_base import serial_base
from classes.transports.serial_mbus import mbus_client, serial_mbus
from classes.transports.serial_mbus_base import mbus_codec, mbus_record
from classes.transports.serial_network_mbus import serial_network_mbus

REPO: Path = Path(__file__).resolve().parent.parent
PROTOCOL: str = "socomec_countis_p_mbus"
HEADER: bytes = bytes(
    [0x78, 0x56, 0x34, 0x12, 0x9C, 0x2B, 0x01, 0x02, 0x00, 0x00, 0x00, 0x00]
)
""" ident, manufacturer, version, medium, access number, status, signature: the 12 bytes before the first record """


def approx(value: float, expected: float) -> bool:
    return math.isclose(float(value), expected, rel_tol=1e-9, abs_tol=1e-9)


def record(key: str, value: int) -> bytes:
    """The bytes of one record: the key bytes and the value, little-endian, as long as the DIF says."""
    key_bytes: bytes = bytes.fromhex(key.replace(" ", ""))
    length: int = {0x01: 1, 0x02: 2, 0x04: 4}[key_bytes[0] & 0x0F]
    return key_bytes + value.to_bytes(length, "little", signed=value < 0)


def telegram_bytes(address: int, records: list[bytes], more: bool) -> bytes:
    data: bytes = HEADER + b"".join(records) + bytes([0x1F if more else 0x0F])
    return mbus_codec.long_frame(
        mbus_codec.C_RSP_UD, address, mbus_codec.CI_VARIABLE_LSB, data
    )


FILLER: list[bytes] = [record("04 06", 1)]
""" a record that no map row names, to keep the position of the ones that follow honest """

T1: list[bytes] = [
    record("04 06", 123456),
    record("04 FB 02", 2345),
    record("04 06", 7890),
    record("04 FB 02", 100),
    record("01 7C 03 72 61 74", 2),
    *[record("04 06", 10 + n) for n in range(4)],
    *[record("04 FB 02", 20 + n) for n in range(4)],
    record("04 2C", -230),
    record("04 AC FC 01", -100),
    record("04 AC FC 02", -80),
    record("04 AC FC 03", -50),
    record("02 FD 67", 100),
    record("04 FD C7 FC 05", 39850),
    record("04 FD C7 FC 06", 39900),
    record("04 FD C7 FC 07", 39800),
    record("04 FD C7 FC 01", 23010),
    record("04 FD C7 FC 02", 23020),
    record("04 FD C7 FC 03", 23030),
    record("04 FD D9 FC 01", 12345),
    record("04 FD D9 FC 02", 12000),
    record("04 FD D9 FC 03", 11000),
    record("04 FD D9 FC 04", 250),
]
T2: list[bytes] = (
    [record("04 06", n) for n in range(8)]
    + [record("04 FB 02", n) for n in range(8)]
    + [record("04 FB 04", n) for n in range(4)]
)
T3: list[bytes] = [
    record("04 86 FC 01", 4001),
    record("04 86 FC 02", 4002),
    record("04 86 FC 03", 4003),
    record("04 06", 12000),
    record("04 86 FC 01", 501),
    record("04 86 FC 02", 502),
    record("04 86 FC 03", 503),
    record("04 06", 1500),
    record("04 FB 82 FC 01", 601),
    record("04 FB 82 FC 02", 602),
    record("04 FB 82 FC 03", 603),
    record("04 FB 02", 1800),
    record("04 FB 82 FC 01", 701),
    record("04 FB 82 FC 02", 702),
    record("04 FB 82 FC 03", 703),
    record("04 FB 02", 2100),
    record("04 FB 04", 9000),
    record("04 06", 777),
    record("04 06", 55),
    record("04 FB 02", 33),
    record("04 FB 02", 22),
    record("04 FB 04", 11),
    record("04 06", -4321),
    record("04 FB 02", -99),
]
T4: list[bytes] = [
    record("04 FD C7 FC 01", 23010),
    record("04 FD C7 FC 02", 23020),
    record("04 FD C7 FC 03", 23030),
    record("04 FD C7 FC 05", 39850),
    record("04 FD C7 FC 06", 39900),
    record("04 FD C7 FC 07", 39800),
    record("04 FD C7 FC 08", 39850),
    record("04 FD D9 FC 01", 12345),
    record("04 FD D9 FC 02", 12000),
    record("04 FD D9 FC 03", 11000),
    record("04 FD D9 FC 04", 250),
    record("04 FD D9 FC 08", 11782),
    record("02 FF 94 FF 50", 50010),
    record("04 FD C7 FC 04", 23020),
    record("04 FD D9 FC 05", 35345),
]
T5: list[bytes] = [
    record("04 FD BA F3 FC 01", 980),
    record("04 FD BA F3 FC 02", -950),
    record("04 FD BA F3 FC 03", 0x7FFFFFFF),
    record("04 FD BA F3", 970),
    record("04 AC FC 01", -100),
    record("04 AC FC 02", -80),
    record("04 AC FC 03", -50),
    record("04 2C", -230),
    record("04 FB 95 FC 01", 11),
    record("04 FB 95 FC 02", 12),
    record("04 FB 95 FC 03", 13),
    record("04 FB 15", 36),
    record("04 FB B5 FC 01", 250),
    record("04 FB B5 FC 02", 240),
    record("04 FB B5 FC 03", 230),
    record("04 FB 35", 720),
]
T6: list[bytes] = [record("02 FB AB FC 01", -450), record("04 2C", 99)]
T7: list[bytes] = [
    record("02 FD 0C", 100),
    record("02 FD 0C", 151),
    record("02 FD 0F", 3456),
    record("04 FD 0F", 0x0ABCDEF1),
    record("02 79", 0x1234),
    record("02 79", 0x5678),
    record("02 79", 7),
    record("04 79", 70000),
    record("02 FD 67", 5),
    record("02 FD 67", 5),
    record("02 FD 67", 100),
    record("01 7C 03 72 61 74", 2),
    record("02 FD 67", 400),
    record("02 FD 67", 400),
    record("01 FD 67", 0b101),
    record("01 FD 67", 15),
    record("01 FD 67", 99),
]
METER: dict[int, list[bytes]] = {1: T1, 2: T2, 3: T3, 4: T4, 5: T5, 6: T6, 7: T7}


class Meter:
    """A simulated Countis P: a reset answers E5, then each valid REQ_UD2 (frame count bit toggling) answers the next telegram."""

    def __init__(
        self, address: int = 1, telegrams: dict[int, list[bytes]] | None = None
    ) -> None:
        self.address: int = address
        self.telegrams: dict[int, list[bytes]] = (
            METER if telegrams is None else telegrams
        )
        self.next_telegram: int = 1
        self.expected_fcb: int = 1
        self.controls: list[int] = []
        self.fcb_errors: int = 0

    def __call__(self, request: bytes) -> bytes | None:
        assert (
            request[0] == 0x10
            and request[4] == 0x16
            and (request[1] + request[2]) & 0xFF == request[3]
        ), "a valid short frame"
        control, address = request[1], request[2]
        self.controls.append(control)
        if address != self.address:
            return None
        if control == mbus_codec.C_SND_NKE:
            self.next_telegram, self.expected_fcb = 1, 1
            return bytes([mbus_codec.ACK])
        fcb: int = 1 if control & 0x20 else 0
        if fcb != self.expected_fcb:
            self.fcb_errors += 1
        self.expected_fcb ^= 1
        number: int = self.next_telegram
        self.next_telegram += 1
        return telegram_bytes(
            self.address, self.telegrams[number], more=number < max(self.telegrams)
        )


@pytest.fixture(autouse=True)
def fast_serial_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """The length client sleeps between reads; the fake delivers the bytes at once, so the sleep is removed to keep these tests fast."""
    monkeypatch.setattr(length_module.time, "sleep", lambda _seconds: None) # type: ignore


def make_rs485(
    monkeypatch: pytest.MonkeyPatch, port: FakePort | None = None, **values: Any
) -> Any:
    install_serial_layer(monkeypatch, port)
    merged: dict[str, Any] = {
        "port": "/dev/ttyUSB0",
        "protocol_version": PROTOCOL,
        "timeout": "0.3",
        "address": "1",
        **values,
    }
    transport: serial_mbus = serial_mbus(DummySettings(**merged))  # type: ignore[arg-type]
    transport._log = MagicMock()
    return transport


def make_tcp(
    monkeypatch: pytest.MonkeyPatch, server: FakeSerialServer, **values: Any
) -> Any:
    return make_transport(
        serial_network_mbus,
        monkeypatch,
        server,
        protocol_version=PROTOCOL,
        address="1",
        **values,
    )


# --------------------------------------------------------------------------- #
# the codec                                                                   #
# --------------------------------------------------------------------------- #


def test_the_requests_are_short_frames_with_the_documented_control_fields() -> None:
    assert mbus_codec.short_frame(mbus_codec.C_SND_NKE, 5) == bytes(
        [0x10, 0x40, 0x05, 0x45, 0x16]
    )
    assert mbus_codec.short_frame(mbus_codec.C_REQ_UD2_FCB1, 1) == bytes(
        [0x10, 0x7B, 0x01, 0x7C, 0x16]
    )
    assert mbus_codec.short_frame(mbus_codec.C_REQ_UD2_FCB0, 250) == bytes(
        [0x10, 0x5B, 0xFA, 0x55, 0x16]
    )


def test_a_long_frame_round_trips_and_a_damaged_one_is_rejected() -> None:
    frame: bytes = mbus_codec.long_frame(0x08, 1, 0x72, b"\x01\x02\x03")
    assert frame == bytes(
        [
            0x68,
            6,
            6,
            0x68,
            0x08,
            0x01,
            0x72,
            1,
            2,
            3,
            (0x08 + 1 + 0x72 + 6) & 0xFF,
            0x16,
        ]
    )
    assert mbus_codec.parse_long(frame) == (0x08, 1, 0x72, b"\x01\x02\x03")
    broken: list[bytes] = [
        frame[:-3] + bytes([frame[-3] ^ 1]) + frame[-2:],  # checksum
        bytes([0x69]) + frame[1:],  # start
        frame[:2] + bytes([7]) + frame[3:],  # the two lengths differ
        frame[:-1] + bytes([0x17]),  # stop
        frame[:-1],  # short
    ]
    for candidate in broken:
        assert mbus_codec.parse_long(candidate) is None
    assert mbus_codec.parse_long(broken[0], verify=False) is not None


def test_records_are_split_by_dif_vif_and_the_value_length() -> None:
    data: bytes = (
        bytes([0x04, 0x06, 0x39, 0x30, 0x00, 0x00])  # 32-bit kWh
        + bytes([0x02, 0xFD, 0x67, 0x64, 0x00])  # 16-bit with a VIF extension
        + bytes(
            [0x01, 0x7C, 0x03, 0x72, 0x61, 0x74, 0x02]
        )  # 8-bit with a plain text VIF "tar"
        + bytes(
            [0x04, 0xFD, 0xC7, 0xFC, 0x05, 0xAA, 0x00, 0x00, 0x00]
        )  # VIF and two VIFE bytes
        + bytes([0x2F])  # idle filler
        + bytes([0x84, 0x10, 0x06, 0x01, 0x00, 0x00, 0x00])  # a DIFE byte
        + bytes([0x1F])
    )
    records, more = mbus_codec.parse_records(data)
    assert more is True
    assert [(r.key, r.data.hex()) for r in records] == [
        ("04 06", "39300000"),
        ("02 FD 67", "6400"),
        ("01 7C 03 72 61 74", "02"),
        ("04 FD C7 FC 05", "aa000000"),
        ("84 10 06", "01000000"),
    ]
    assert (
        mbus_codec.parse_records(bytes([0x04, 0x06, 0x01, 0x00, 0x00, 0x00, 0x0F]))[1]
        is False
    )
    assert mbus_codec.parse_records(bytes([0x04, 0x06, 0x01]))[0] == [], (
        "a record that runs past the end is dropped"
    )


def test_a_value_with_every_bit_but_the_sign_bit_set_is_not_available() -> None:
    for value in (b"\x7f", b"\xff\x7f", b"\xff\xff\xff\x7f"):
        assert mbus_codec.not_available(value)
    for value in (b"\x7e", b"\xff\xff", b"\x00\x00\x00\x00", b""):
        assert not mbus_codec.not_available(value)


def test_keys_number_a_repeated_record_within_its_telegram() -> None:
    records: list[mbus_record] = [
        mbus_record("04 06", b"a"),
        mbus_record("04 FB 02", b"b"),
        mbus_record("04 06", b"c"),
        mbus_record("04 06", b"d"),
    ]
    assert list(mbus_codec.keys(3, records)) == [
        "3:04 06",
        "3:04 FB 02",
        "3:04 06#2",
        "3:04 06#3",
    ]


def test_a_telegram_needs_the_rsp_ud_control_and_the_variable_data_ci() -> None:
    good: bytes = telegram_bytes(1, [record("04 06", 5)], more=False)
    parsed = mbus_codec.telegram(good)
    assert parsed is not None
    assert parsed.address == 1
    assert parsed.more is False
    assert mbus_codec.telegram(mbus_codec.long_frame(0x08, 1, 0x7A, HEADER)) is None, (
        "another CI"
    )
    assert mbus_codec.telegram(mbus_codec.long_frame(0x53, 1, 0x72, HEADER)) is None, (
        "not an RSP_UD"
    )
    assert (
        mbus_codec.telegram(mbus_codec.long_frame(0x08, 1, 0x72, b"\x00" * 4)) is None
    ), "no header"


def test_a_key_that_ends_on_an_extension_bit_is_read_by_the_known_keys() -> None:
    """The Countis P writes its system power factor as 04 FD BA F3 although F3 has the extension bit set; its phase records have a VIFE."""
    data: bytes = (
        record("04 FD BA F3", 970)
        + record("04 FD BA F3 FC 01", 980)
        + record("04 2C", -5)
        + bytes([0x0F])
    )
    strict, _ = mbus_codec.parse_records(data)
    assert [r.key for r in strict][:2] != ["04 FD BA F3", "04 FD BA F3 FC 01"], (
        "read by the standard rules the first record swallows a data byte"
    )
    known: tuple[bytes, ...] = tuple(
        sorted(
            (
                bytes.fromhex("04FDBAF3"),
                bytes.fromhex("04FDBAF3FC01"),
                bytes.fromhex("042C"),
            ),
            key=len,
            reverse=True,
        )
    )
    records, more = mbus_codec.parse_records(data, known)
    assert more is False
    assert [
        (r.key, int.from_bytes(r.data, "little", signed=True)) for r in records
    ] == [
        ("04 FD BA F3", 970),
        ("04 FD BA F3 FC 01", 980),
        ("04 2C", -5),
    ]


# --------------------------------------------------------------------------- #
# the protocol and the read plan                                               #
# --------------------------------------------------------------------------- #


def test_the_protocol_loads_with_text_keys_and_names_its_transport() -> None:
    settings: protocol_settings = protocol_settings(PROTOCOL)
    assert settings.settings["transport"] == "serial_mbus"
    assert settings.settings["register_key_type"] == "text"
    keys: set[str] = {
        entry.register_key for entry in settings.get_registry_map(Registry_Type.HOLDING)
    }
    assert {
        "1:04 06",
        "1:04 06#2",
        "3:04 06#3",
        "3:04 86 FC 01#2",
        "5:04 FB 15",
        "7:02 FD 0C#2",
        "7:01 FD 67#2",
    } <= keys


def test_the_polled_read_stops_at_the_last_enabled_telegram_and_the_startup_read_goes_to_seven(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make_rs485(monkeypatch, FakePort())
    assert transport._needed_telegrams(startup=False) == 5, (
        "telegram 6 is shipped read-disabled"
    )
    assert transport._needed_telegrams(startup=True) == 7
    assert transport._poll_commands() == [0, 1]
    assert transport._startup_commands() == {1}
    assert (
        make_rs485(monkeypatch, FakePort(), max_telegrams="3")._needed_telegrams(
            startup=True
        )
        == 3
    )


def test_max_telegrams_is_validated(monkeypatch: pytest.MonkeyPatch) -> None:
    for bad in ("0", "33", "-2"):
        with pytest.raises(ValueError, match="max_telegrams"):
            make_rs485(monkeypatch, FakePort(), max_telegrams=bad)


@pytest.mark.parametrize(
    ("key", "data", "expected"),
    [
        (
            "1:04 2C",
            (-230).to_bytes(4, "little", signed=True),
            (-230).to_bytes(4, "big", signed=True),
        ),
        ("1:04 FD C7 FC 01", (23010).to_bytes(4, "little"), (23010).to_bytes(4, "big")),
        ("4:02 FF 94 FF 50", (50010).to_bytes(2, "little"), (50010).to_bytes(2, "big")),
    ],
)
def test_a_value_is_re_encoded_to_the_declared_width_and_sign(
    monkeypatch: pytest.MonkeyPatch, key: str, data: bytes, expected: bytes
) -> None:
    transport: Any = make_rs485(monkeypatch, FakePort())
    entry: Any = next(
        e
        for e in transport._registry_map()
        if e.register_key == key and not e.description_source
    )
    assert transport._encode_value(entry, data) == expected
    assert transport._encode_value(entry, b"\xff" * (len(data) - 1) + b"\x7f") is None


# --------------------------------------------------------------------------- #
# RS485                                                                       #
# --------------------------------------------------------------------------- #


def poll(transport: Any) -> dict[str, Any]:
    return transport.read_data()


def test_a_full_rs485_poll_decodes_the_meter(monkeypatch: pytest.MonkeyPatch) -> None:
    meter: Meter = Meter()
    out: dict[str, Any] = poll(make_rs485(monkeypatch, FakePort(responder=meter)))

    assert out["energy_active_import"] == 123456
    assert out["energy_reactive_import"] == 2345
    assert out["energy_active_export"] == 7890
    assert out["tariff_in_use"] == 2
    assert out["active_power"] == -2300
    assert out["phase_2_active_power"] == -800
    assert approx(out["phase_1_n_voltage"], 230.1)
    assert approx(out["line_12_voltage"], 398.5)
    assert approx(out["phase_1_current"], 12.345)
    assert approx(out["neutral_current"], 0.25)
    assert approx(out["frequency"], 50.01)
    assert approx(out["power_factor"], 0.97)
    assert approx(out["phase_2_power_factor"], -0.95)
    assert approx(out["reactive_power"], 360.0)
    assert approx(out["apparent_power"], 7200.0)
    assert out["partial_energy_active_import"] == 777
    assert out["balance_energy_active"] == -4321
    assert out["phase_2_energy_active_import"] == 4002
    assert out["phase_2_energy_active_export"] == 502
    assert out["phase_3_energy_reactive_export"] == 703


def test_the_values_the_meter_marks_not_available_are_left_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out: dict[str, Any] = poll(make_rs485(monkeypatch, FakePort(responder=Meter())))
    assert "phase_3_power_factor" not in out, (
        "7FFFFFFF is the P06's way of saying it has no third phase"
    )
    assert "phase_1_power_factor" in out


def test_the_information_telegram_is_decoded_at_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out: dict[str, Any] = poll(make_rs485(monkeypatch, FakePort(responder=Meter())))
    assert out["product_order_id"] == 100
    assert out["model"] == 151
    assert out["model_desc"] == "Countis P36"
    assert out["firmware_release"] == 3456
    assert out["serial_number_high"] == 0x1234
    assert out["serial_number_low"] == 0x5678
    assert out["wiring_mode_desc"] == "3 phases, 4 wires, 3 currents"
    assert out["ct_secondary"] == 5
    assert out["ct_primary"] == 100
    assert out["pt_primary"] == 400
    assert out["current_direction_desc"] == "I1 reversed,I3 reversed"
    assert out["demand_integration_time"] == 15


def test_the_frame_count_bit_toggles_and_each_read_starts_with_a_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    meter: Meter = Meter()
    transport: Any = make_rs485(monkeypatch, FakePort(responder=meter))
    poll(transport)
    assert meter.fcb_errors == 0
    # the polled read: reset, five telegrams alternating 7B 5B; then the startup read: reset, seven telegrams
    assert meter.controls[:6] == [0x40, 0x7B, 0x5B, 0x7B, 0x5B, 0x7B]
    assert meter.controls[6:] == [0x40, 0x7B, 0x5B, 0x7B, 0x5B, 0x7B, 0x5B, 0x7B]


def test_the_startup_read_is_made_once_per_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    meter: Meter = Meter()
    transport: Any = make_rs485(monkeypatch, FakePort(responder=meter))
    poll(transport)
    first: int = len(meter.controls)
    out: dict[str, Any] = poll(transport)
    assert len(meter.controls) - first == 6, "one reset and five telegrams"
    assert out["model_desc"] == "Countis P36", "the startup values are kept"
    assert out["active_power"] == -2300


def test_reset_can_be_switched_off(monkeypatch: pytest.MonkeyPatch) -> None:
    meter: Meter = Meter()
    poll(make_rs485(monkeypatch, FakePort(responder=meter), send_nke="false"))
    assert 0x40 not in meter.controls


def test_a_meter_with_fewer_telegrams_ends_the_read_at_its_last(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    meter: Meter = Meter(telegrams={1: T1, 2: T2, 3: T3})
    out: dict[str, Any] = poll(make_rs485(monkeypatch, FakePort(responder=meter)))
    assert out["energy_active_import"] == 123456
    assert "frequency" not in out
    assert "model" not in out


def test_a_silent_meter_gives_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make_rs485(monkeypatch, FakePort(), timeout="0.05")
    assert poll(transport) == {}


def test_an_answer_from_another_address_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other: Meter = Meter(address=2)
    port: FakePort = FakePort(
        responder=lambda request: (
            telegram_bytes(2, T1, more=True) if request[1] != 0x40 else bytes([0xE5])
        )
    )
    assert poll(make_rs485(monkeypatch, port, timeout="0.05")) == {}
    assert other.address == 2


def test_a_corrupt_telegram_is_rejected_unless_checksums_are_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    meter: Meter = Meter()

    def corrupt(request: bytes) -> bytes | None:
        reply: bytes | None = meter(request)
        if reply is not None and len(reply) > 5 and meter.next_telegram == 3:
            return reply[:-3] + bytes([reply[-3] ^ 0x55]) + reply[-2:]
        return reply

    strict: dict[str, Any] = poll(
        make_rs485(monkeypatch, FakePort(responder=corrupt), timeout="0.05")
    )
    assert strict["energy_active_import"] == 123456, "telegram 1 is intact"
    assert "phase_1_energy_active_import" not in strict, (
        "the read stops at the damaged telegram 2"
    )
    meter2: Meter = Meter()

    def corrupt2(request: bytes) -> bytes | None:
        reply: bytes | None = meter2(request)
        if reply is not None and len(reply) > 5 and meter2.next_telegram == 4:
            return reply[:-3] + bytes([reply[-3] ^ 0x55]) + reply[-2:]
        return reply

    tolerant: dict[str, Any] = poll(
        make_rs485(
            monkeypatch,
            FakePort(responder=corrupt2),
            timeout="0.05",
            ignore_checksum_errors="true",
        )
    )
    assert tolerant["phase_2_energy_active_import"] == 4002


def test_two_meters_share_one_bus_by_address(monkeypatch: pytest.MonkeyPatch) -> None:
    first: Meter = Meter(address=1)
    second_telegrams: dict[int, list[bytes]] = {
        **METER,
        1: [record("04 06", 9)] + T1[1:],
    }
    second: Meter = Meter(address=2, telegrams=second_telegrams)
    port: FakePort = FakePort(
        responder=lambda request: first(request) if request[2] == 1 else second(request)
    )
    one: Any = make_rs485(monkeypatch, port, address="1")
    two: Any = serial_mbus(
        DummySettings(
            port="/dev/ttyUSB0", protocol_version=PROTOCOL, timeout="0.3", address="2"
        )
    )  # type: ignore[arg-type]
    two._log = MagicMock()
    assert poll(one)["energy_active_import"] == 123456
    assert poll(two)["energy_active_import"] == 9


def test_the_rs485_transport_is_the_length_family_at_2400_baud_8e1() -> None:
    assert issubclass(serial_mbus, serial_base)
    assert serial_mbus.START == b"\x68"
    assert serial_mbus.DEFAULT_BAUDRATE == 2400
    assert serial_mbus.LENGTH_ADJUST == 5, (
        "a long frame is 6 bytes longer than its length field: 1 + L + 5"
    )
    assert serial_mbus.transport_type == "scraper"


def test_the_client_returns_a_long_frame_by_its_length_and_the_ack_only_when_asked() -> (
    None
):
    client: Any = mbus_client.__new__(mbus_client)
    frame: bytes = telegram_bytes(1, T1[:2], more=False)
    client._buffer = bytearray(
        bytes([0xE5, 0x00]) + frame + bytes([0x10, 0x5B, 0x01, 0x5C, 0x16, 0xE5])
    )
    client.accept_ack = False
    assert client._take_frame(2) == frame, (
        "the stale E5, the noise and the short frame are skipped"
    )
    assert client._take_frame(2) is None
    client._buffer = bytearray([0xE5])
    client.accept_ack = True
    assert client._take_frame(2) == bytes([0xE5])
    client._buffer = bytearray(frame[:10])
    assert client._take_frame(2) is None, (
        "a frame that has not arrived in full is kept waiting"
    )


# --------------------------------------------------------------------------- #
# TCP                                                                         #
# --------------------------------------------------------------------------- #


def test_the_frame_finder_returns_the_ack_and_joins_slices_of_a_telegram() -> None:
    frame: bytes = telegram_bytes(1, T1, more=True)
    buffer: bytearray = bytearray(b"\x00\x01" + bytes([0xE5]))
    assert serial_network_mbus.extract_frame(buffer) == bytes([0xE5])
    found: list[bytes | None] = []
    for start in range(0, len(frame), 17):
        buffer += frame[start : start + 17]
        found.append(serial_network_mbus.extract_frame(buffer))
    assert found[:-1] == [None] * (len(found) - 1)
    assert found[-1] == frame
    assert buffer == bytearray()


def test_the_frame_finder_resynchronizes_on_a_false_start_and_splits_two_frames() -> (
    None
):
    frame: bytes = telegram_bytes(1, T1[:3], more=False)
    buffer: bytearray = bytearray(bytes([0x68, 0x05]) + frame + frame)
    assert serial_network_mbus.extract_frame(buffer) == frame
    assert serial_network_mbus.extract_frame(buffer) == frame
    assert serial_network_mbus.extract_frame(buffer) is None


def test_a_full_tcp_poll_of_a_simulated_meter(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    meter: Meter = Meter()
    server: FakeSerialServer = serial_server(responder=meter, slice_size=13)
    out: dict[str, Any] = poll(make_tcp(monkeypatch, server))
    assert out["energy_active_import"] == 123456
    assert out["model_desc"] == "Countis P36"
    assert approx(out["frequency"], 50.01)
    assert meter.fcb_errors == 0
    assert meter.controls[:4] == [0x40, 0x7B, 0x5B, 0x7B]
    assert serial_network_mbus.DEFAULT_PORT == 10001


def test_an_unasked_telegram_from_another_meter_does_not_confuse_the_tcp_poll(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    pushed: bytes = telegram_bytes(2, [record("04 06", 1)], more=False)
    server: FakeSerialServer = serial_server(responder=Meter(), pushed=pushed)
    assert poll(make_tcp(monkeypatch, server))["energy_active_import"] == 123456


def test_a_silent_tcp_meter_gives_nothing(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    assert (
        poll(
            make_tcp(
                monkeypatch,
                serial_server(responder=lambda request: None),
                timeout="0.2",
            )
        )
        == {}
    )


def test_the_protocol_json_is_valid() -> None:
    settings: dict[str, Any] = json.loads(
        (REPO / "protocols" / "socomec" / f"{PROTOCOL}.json").read_text(
            encoding="utf-8"
        )
    )
    assert settings["register_key_type"] == "text"
    assert settings["baud"] == 2400
    assert settings["model_codes"]["150"] == "Countis P06"
    assert settings["wiring_codes"]["5"] == "3 phases, 4 wires, 3 currents"
