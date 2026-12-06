# Description: Tests for the Delta RS485 transport (serial_delta) and the delta_rpi_* protocol maps.
# File: test_serial_delta.py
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

"""
Unit tests for classes.transports.serial_delta.

The framing and CRC follow Delta Energy Systems (Germany) GmbH "Public Solar Inverter Communication Protocol
(Version 1.2)": the CRC-16 test vector (the ASCII string "123456789" gives 0xBB3D), the request and response frame
layouts, and the measurement and setup blocks of sections 8.4, 8.8, 8.9 and 9.4, whose documented sizes are 155, 163,
158 and 59 bytes.  The transport is run against a simulated inverter on the shared FakePort, so there is no hardware.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from conftest import DummySettings, approx
from serial_support import FakePort, install_serial_layer

from classes.protocol_settings import Registry_Type, protocol_settings
from classes.transports.serial_delta import (
    ACK,
    COMMAND_IDENTIFICATION,
    COMMAND_MEASUREMENT,
    COMMAND_SETUP,
    COMMAND_SOFTWARE_VERSION,
    ENQ,
    ETX,
    NAK,
    STX,
    VARIANT_NAMES,
    calculate_crc,
    parse_variants,
    serial_delta,
)
from classes.transports.serial_length_transport import serial_length_transport

PROTOCOLS: Path = Path(__file__).resolve().parent.parent / "protocols" / "delta"
ADDRESS: int = 5


def frame(kind: int, address: int, command: int, data: bytes = b"") -> bytes:
    """A response frame built independently of the transport."""
    body: bytes = (
        bytes([kind, address, len(data) + 2, command >> 8, command & 0xFF]) + data
    )
    return (
        bytes([STX]) + body + calculate_crc(body).to_bytes(2, "little") + bytes([ETX])
    )


def make(
    monkeypatch: pytest.MonkeyPatch,
    port: FakePort | None = None,
    protocol: str = "delta_rpi_m_series",
    **values: Any,
) -> Any:
    install_serial_layer(monkeypatch, port)
    merged: dict[str, Any] = {
        "port": "/dev/ttyUSB0",
        "protocol_version": protocol,
        "address": ADDRESS,
        "timeout": "0.05",
        **values,
    }
    transport: serial_delta = serial_delta(DummySettings(**merged))  # type: ignore[arg-type]
    transport._log = MagicMock()  # pyright: ignore[reportPrivateUsage]
    return transport


def identification(variant: int = 205, name: bytes = b"RPI M20A") -> bytes:
    return bytes([6, variant]) + name


def measurement_block(layout: str = "8.4") -> bytes:
    """A measurement block with recognizable values at the offsets of Delta's guide."""
    serial_length: int = 13 if layout == "8.9" else 18
    shift: int = 8 if layout in ("8.8", "8.9") else 0
    blk: bytearray = bytearray(155 + shift - (5 if layout == "8.9" else 0))
    blk[0:11] = b"EOE46010010"
    blk[11 : 11 + serial_length] = b"A1234567890123456"[:serial_length]
    base: int = 47 + shift - (5 if layout == "8.9" else 0)

    def put(offset: int, value: int, size: int) -> None:
        blk[offset : offset + size] = (value & ((1 << (8 * size)) - 1)).to_bytes(
            size, "big"
        )

    put(base, 2305, 2)  # AC voltage L1
    put(base + 2, 1234, 2)  # AC current L1
    put(base + 4, 2850, 2)  # AC power L1
    put(base + 6, 5001, 2)  # AC frequency L1
    put(base + 36, 6100, 2)  # PV1 voltage
    put(base + 38, 512, 2)  # PV1 current
    put(base + 40, 3120, 2)  # PV1 power
    put(base + 48, 8500, 2)  # AC power
    put(base + 54, 12345, 4)  # energy today, Wh
    put(base + 62, 4321, 4)  # total energy, kWh
    put(base + 70, -5, 2)  # temperature
    blk[base + 72] = (
        0x03  # status AC output 1: a 0x03 byte inside the data, which must not end the frame
    )
    return bytes(blk)


def inverter(
    responses: dict[int, bytes], *, asleep: bool = False, address: int = ADDRESS
) -> Callable[[bytes], bytes | None]:
    """A simulated inverter: ACKs the commands it has data for and NAKs the others, like the real one."""

    def respond(written: bytes) -> bytes | None:
        if asleep:
            return None
        command: int = (written[4] << 8) | written[5]
        if command in responses:
            return frame(ACK, address, command, responses[command])
        return frame(NAK, address, command)

    return respond


# --------------------------------------------------------------------------- #
# the CRC                                                                     #
# --------------------------------------------------------------------------- #


def test_the_crc_matches_the_guides_test_vector() -> None:
    assert calculate_crc(b"123456789") == 0xBB3D
    assert calculate_crc(b"123456789" + bytes([0x3D, 0xBB])) == 0x0000, (
        "the guide appends the CRC low byte first and expects zero"
    )


def test_the_crc_of_nothing_is_zero_not_all_ones() -> None:
    assert calculate_crc(b"") == 0x0000, "the guide initializes the CRC to zero"


# --------------------------------------------------------------------------- #
# requests                                                                    #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("command", "cmd", "sub"),
    [
        (COMMAND_IDENTIFICATION, 0, 0),
        (COMMAND_SOFTWARE_VERSION, 0, 64),
        (COMMAND_MEASUREMENT, 96, 1),
        (COMMAND_SETUP, 96, 2),
    ],
    ids=["identification", "software version", "measurement", "setup"],
)
def test_a_request_is_stx_enq_address_length_command_sub_command_crc_etx(
    monkeypatch: pytest.MonkeyPatch, command: int, cmd: int, sub: int
) -> None:
    request: bytes = make(monkeypatch).build_frame(command)
    assert request[:6] == bytes([STX, ENQ, ADDRESS, 2, cmd, sub])
    assert request[-1] == ETX
    assert len(request) == 9
    assert int.from_bytes(request[6:8], "little") == calculate_crc(request[1:6]), (
        "the CRC covers everything between STX and itself, low byte first"
    )


def test_the_guides_commands_are_the_documented_numbers() -> None:
    assert (
        COMMAND_IDENTIFICATION,
        COMMAND_SOFTWARE_VERSION,
        COMMAND_MEASUREMENT,
        COMMAND_SETUP,
    ) == (0x0000, 0x0040, 0x6001, 0x6002)


@pytest.mark.parametrize("command", [0x0080, 0x6082, 0x0020 | 0x80, 0x1_0000, -1])
def test_a_write_or_malformed_command_is_refused(
    monkeypatch: pytest.MonkeyPatch, command: int
) -> None:
    with pytest.raises(ValueError, match="only reads|16 bit"):
        make(monkeypatch).build_frame(command)


def test_the_address_is_the_configured_one(monkeypatch: pytest.MonkeyPatch) -> None:
    assert make(monkeypatch, address=200).build_frame(COMMAND_MEASUREMENT)[2] == 200


@pytest.mark.parametrize("address", [0, 255, -1])
def test_a_broadcast_or_invalid_address_is_refused(
    monkeypatch: pytest.MonkeyPatch, address: int
) -> None:
    with pytest.raises(ValueError, match="address"):
        make(monkeypatch, address=address)


@pytest.mark.parametrize(
    ("baudrate", "gap_ms"),
    [(2400, 48.0), (4800, 24.0), (9600, 12.0), (19200, 6.0), (38400, 3.0)],
)
def test_the_gap_between_requests_follows_the_guides_timing_table(
    baudrate: int, gap_ms: float
) -> None:
    assert serial_delta.frame_gap(baudrate) * 1000 == approx(gap_ms)


def test_the_transport_waits_the_gap_after_every_exchange(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pauses: list[float] = []
    monkeypatch.setattr("classes.transports.serial_delta.time.sleep", pauses.append)
    transport: Any = make(
        monkeypatch,
        FakePort(responder=inverter({COMMAND_MEASUREMENT: measurement_block("8.4")})),
    )
    transport._read_command(COMMAND_MEASUREMENT)  # pyright: ignore[reportPrivateUsage]
    transport._read_command(COMMAND_SETUP)  # pyright: ignore[reportPrivateUsage]
    assert pauses == [approx(0.006)] * 3, (
        "the identification handshake, the measurement request and the refused setup request"
    )


def test_it_is_a_scraper_on_the_length_family_with_the_protocol_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch)
    assert (
        isinstance(transport, serial_length_transport)
        and transport.transport_type == "scraper"
    )
    assert transport.baudrate == 19200 and transport._timeout == approx(0.05)  # pyright: ignore[reportPrivateUsage]
    assert serial_delta.DEFAULT_TIMEOUT == approx(1.0), (
        "a sleeping inverter must not cost five seconds per request"
    )


# --------------------------------------------------------------------------- #
# responses                                                                   #
# --------------------------------------------------------------------------- #


def test_an_ack_decodes_to_the_command_and_the_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    decoded: SimpleNamespace | None = make(monkeypatch).decode_frame(
        frame(ACK, ADDRESS, COMMAND_MEASUREMENT, b"\x01\x02\x03")
    )
    assert decoded is not None
    assert decoded.command == COMMAND_MEASUREMENT and decoded.payload == b"\x01\x02\x03"


def test_a_response_with_no_data_is_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    decoded: SimpleNamespace | None = make(monkeypatch).decode_frame(
        frame(ACK, ADDRESS, COMMAND_SETUP)
    )
    assert decoded is not None and decoded.payload == b""


def test_a_nak_is_a_refusal_and_is_logged(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make(monkeypatch)
    assert transport.decode_frame(frame(NAK, ADDRESS, 0x6001)) is None
    assert "refused" in transport._log.warning.call_args.args[0]  # pyright: ignore[reportPrivateUsage]


def test_a_response_from_another_inverter_is_ignored_quietly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch)
    assert (
        transport.decode_frame(frame(ACK, ADDRESS + 1, COMMAND_MEASUREMENT, b"\x00"))
        is None
    )
    transport._log.warning.assert_not_called()  # pyright: ignore[reportPrivateUsage]


def test_a_wrong_crc_is_discarded(monkeypatch: pytest.MonkeyPatch) -> None:
    corrupted: bytearray = bytearray(
        frame(ACK, ADDRESS, COMMAND_MEASUREMENT, b"\x00\x01")
    )
    corrupted[6] ^= 0xFF
    transport: Any = make(monkeypatch)
    assert transport.decode_frame(bytes(corrupted)) is None
    assert "CRC error" in transport._log.warning.call_args.args[0]  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize(
    "bad",
    [
        b"\x02\x06",
        bytes([0x00]) + frame(ACK, ADDRESS, 0x6001)[1:],
        frame(ACK, ADDRESS, 0x6001)[:-1] + b"\x00",
        frame(ACK, ADDRESS, 0x6001)[:3] + b"\x09" + frame(ACK, ADDRESS, 0x6001)[4:],
    ],
    ids=["short", "start", "end", "length"],
)
def test_a_malformed_frame_is_rejected_and_logged(
    monkeypatch: pytest.MonkeyPatch, bad: bytes
) -> None:
    transport: Any = make(monkeypatch)
    assert transport.decode_frame(bad) is None
    transport._log.warning.assert_called()  # pyright: ignore[reportPrivateUsage]


def test_an_unknown_link_byte_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make(monkeypatch)
    assert transport.decode_frame(frame(0x07, ADDRESS, 0x6001, b"\x00")) is None
    transport._log.warning.assert_called()  # pyright: ignore[reportPrivateUsage]


# --------------------------------------------------------------------------- #
# the connection and the variant check                                        #
# --------------------------------------------------------------------------- #


def test_connecting_identifies_the_inverter_and_logs_its_variant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port: FakePort = FakePort(
        responder=inverter({COMMAND_IDENTIFICATION: identification(205)})
    )
    transport: Any = make(monkeypatch, port)
    assert transport.connect() is True
    assert port.written[0][4:6] == bytes([0, 0]), (
        "the first request is the identification request, command 0 sub-command 0"
    )
    logged: str = " ".join(call.args[0] for call in transport._log.info.call_args_list)  # pyright: ignore[reportPrivateUsage]
    assert "variant 205" in logged and "RPI M20A" in logged
    transport._log.warning.assert_not_called()  # pyright: ignore[reportPrivateUsage]


def test_an_inverter_of_another_variant_gets_a_warning_naming_the_right_protocol_layout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(
        monkeypatch,
        FakePort(
            responder=inverter(
                {COMMAND_IDENTIFICATION: identification(214, b"RPI H5A")}
            )
        ),
    )
    assert transport.connect() is True, (
        "the inverter answered, so it is connected; the values are what is in doubt"
    )
    warning: str = transport._log.warning.call_args.args[0]  # pyright: ignore[reportPrivateUsage]
    assert (
        "variant 214" in warning
        and "RPI H5A" in warning
        and "misread" in warning
        and "200" in warning
    )


@pytest.mark.parametrize(
    ("protocol", "variant"),
    [
        ("delta_rpi_m_series", 203),
        ("delta_rpi_h_series", 211),
        ("delta_rpi_gen2", 218),
        ("delta_rpi_m_series", 27),
    ],
)
def test_a_matching_variant_gives_no_warning(
    monkeypatch: pytest.MonkeyPatch, protocol: str, variant: int
) -> None:
    transport: Any = make(
        monkeypatch,
        FakePort(responder=inverter({COMMAND_IDENTIFICATION: identification(variant)})),
        protocol=protocol,
    )
    assert transport.connect() is True
    transport._log.warning.assert_not_called()  # pyright: ignore[reportPrivateUsage]


def test_an_inverter_that_is_asleep_stays_disconnected_without_a_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch, FakePort(responder=inverter({}, asleep=True)))
    assert transport.connect() is False and transport.connected is False
    transport._log.warning.assert_not_called()  # pyright: ignore[reportPrivateUsage]


def test_the_variant_list_parses_from_a_string_or_a_list() -> None:
    assert parse_variants("207, 208;209") == frozenset({207, 208, 209})
    assert parse_variants([200, "201"]) == frozenset({200, 201})
    assert parse_variants("") == frozenset() and parse_variants(None) == frozenset()


def test_every_variant_of_the_guides_rpi_range_is_named() -> None:
    assert all(variant in VARIANT_NAMES for variant in range(200, 223))
    assert VARIANT_NAMES[205] == "RPI M20A" and VARIANT_NAMES[218] == "RPI M50A"


# --------------------------------------------------------------------------- #
# the protocol maps                                                           #
# --------------------------------------------------------------------------- #

ANCHORS: dict[str, dict[str, int]] = {
    # offsets derived by adding up the field sizes of Delta's guide, sections 8.4, 8.8 and 8.9
    "delta_rpi_m_series": {
        "part_number": 0,
        "serial_number": 11,
        "ac_voltage_l1": 47,
        "ac_voltage_l2": 59,
        "ac_voltage_l3": 71,
        "pv1_voltage": 83,
        "pv2_voltage": 89,
        "ac_power": 95,
        "bus_voltage_positive": 97,
        "energy_today": 101,
        "runtime_today": 105,
        "total_energy": 109,
        "runtime_total": 113,
        "temperature_inside_rack": 117,
        "status_ac_output_1": 119,
        "limits_dc_2": 134,
        "history_status_1": 135,
        "history_status_10": 153,
    },
    "delta_rpi_h_series": {
        "part_number": 0,
        "serial_number": 11,
        "ac_voltage_l1": 55,
        "ac_voltage_l2": 67,
        "ac_voltage_l3": 79,
        "pv1_voltage": 91,
        "pv2_voltage": 97,
        "ac_power": 103,
        "bus_voltage_positive": 105,
        "energy_today": 109,
        "runtime_today": 113,
        "total_energy": 117,
        "runtime_total": 121,
        "temperature_inside_rack": 125,
        "status_ac_output_1": 127,
        "limits_dc_2": 142,
        "history_status_1": 143,
        "history_status_10": 161,
    },
    "delta_rpi_gen2": {
        "part_number": 0,
        "serial_number": 11,
        "ac_voltage_l1": 50,
        "ac_voltage_l2": 62,
        "ac_voltage_l3": 74,
        "pv1_voltage": 86,
        "pv2_voltage": 92,
        "ac_power": 98,
        "bus_voltage_positive": 100,
        "energy_today": 104,
        "runtime_today": 108,
        "total_energy": 112,
        "runtime_total": 116,
        "temperature_inside_rack": 120,
        "status_ac_output_1": 122,
        "limits_dc_2": 137,
        "history_status_1": 138,
        "history_status_10": 156,
    },
}
BLOCK_SIZES: dict[str, int] = {
    "delta_rpi_m_series": 155,
    "delta_rpi_h_series": 163,
    "delta_rpi_gen2": 158,
}
SIZES: dict[str, int] = {"BYTE": 1, "USHORT": 2, "SHORT": 2, "UINT": 4}


def rows_of(protocol: str) -> list[dict[str, str]]:
    with (PROTOCOLS / f"{protocol}.registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def size_of(row: dict[str, str]) -> int:
    kind: str = row["data_type"]
    return int(kind.split(".")[1]) if kind.startswith("ASCII.") else SIZES[kind]


@pytest.mark.parametrize("protocol", list(BLOCK_SIZES))
def test_the_measurement_rows_fill_the_documented_block_exactly(protocol: str) -> None:
    rows: list[dict[str, str]] = [
        r for r in rows_of(protocol) if r["register"].startswith("0x6001.")
    ]
    spans: list[tuple[int, int]] = sorted(
        (int(r["register"].split(".")[1]), size_of(r)) for r in rows
    )
    assert spans[0][0] == 0
    for (offset, size), (following, _) in zip(spans, spans[1:], strict=False):
        assert offset + size == following, (
            f"{protocol}: a gap or overlap after offset {offset}"
        )
    assert spans[-1][0] + spans[-1][1] == BLOCK_SIZES[protocol], (
        "the sizes in sections 8.4, 8.8 and 8.9 are 155, 163 and 158 bytes"
    )


@pytest.mark.parametrize("protocol", list(ANCHORS))
def test_key_fields_sit_at_the_offsets_derived_from_the_guide(protocol: str) -> None:
    offsets: dict[str, int] = {
        r["variable_name"]: int(r["register"].split(".")[1])
        for r in rows_of(protocol)
        if r["register"].startswith("0x6001.")
    }
    for name, offset in ANCHORS[protocol].items():
        assert offsets[name] == offset, f"{protocol} {name}"


@pytest.mark.parametrize("protocol", list(BLOCK_SIZES))
def test_the_setup_block_is_the_documented_59_bytes_less_the_write_only_store_byte(
    protocol: str,
) -> None:
    rows: list[dict[str, str]] = [
        r for r in rows_of(protocol) if r["register"].startswith("0x6002.")
    ]
    offsets: dict[str, int] = {
        r["variable_name"]: int(r["register"].split(".")[1]) for r in rows
    }
    assert (
        len(rows) == 29
        and offsets["grid_overvoltage_setpoint"] == 0
        and offsets["max_power"] == 54
        and offsets["country_configuration"] == 56
    )
    assert {r["read_interval"] for r in rows} == {"startup"} and {
        r["writable"] for r in rows
    } == {"R"}


@pytest.mark.parametrize("protocol", list(BLOCK_SIZES))
def test_maps_load_names_are_unique_and_nothing_writes(protocol: str) -> None:
    rows: list[dict[str, str]] = rows_of(protocol)
    names: list[str] = [r["variable_name"] for r in rows]
    assert len(names) == len(set(names)) and len(
        {r["documented_name"] for r in rows}
    ) == len(rows)
    assert {r["writable"] for r in rows} == {"R"}
    for row in rows:
        command: int = int(row["register"].split(".")[0], 16)
        assert (
            command
            in (
                COMMAND_IDENTIFICATION,
                COMMAND_SOFTWARE_VERSION,
                COMMAND_MEASUREMENT,
                COMMAND_SETUP,
            )
            and command & 0xFF < 0x80
        )
    assert protocol_settings(protocol).get_registry_map(Registry_Type.CUSTOM_BUS)


def test_every_rpi_variant_belongs_to_exactly_one_protocol() -> None:
    covered: dict[int, list[str]] = {}
    for protocol in BLOCK_SIZES:
        settings: dict[str, Any] = json.loads(
            (PROTOCOLS / f"{protocol}.json").read_text(encoding="utf-8")
        )
        assert settings["transport"] == "serial_delta" and settings["baud"] == 19200
        for variant in parse_variants(settings["variants"]):
            covered.setdefault(variant, []).append(protocol)
    for variant in range(200, 223):
        assert len(covered[variant]) == 1, f"variant {variant}: {covered[variant]}"
    assert (
        covered[207] == ["delta_rpi_h_series"]
        and covered[212] == ["delta_rpi_gen2"]
        and covered[200] == ["delta_rpi_m_series"]
    )


def test_the_old_stub_is_gone() -> None:
    assert not (PROTOCOLS / "delta_rpi.json").exists()


# --------------------------------------------------------------------------- #
# polling a simulated inverter                                                #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("protocol", "layout", "variant"),
    [
        ("delta_rpi_m_series", "8.4", 205),
        ("delta_rpi_h_series", "8.8", 211),
        ("delta_rpi_gen2", "8.9", 214),
    ],
)
def test_a_full_poll_decodes_the_values_through_each_layout(
    monkeypatch: pytest.MonkeyPatch, protocol: str, layout: str, variant: int
) -> None:
    responses: dict[int, bytes] = {
        COMMAND_IDENTIFICATION: identification(variant),
        COMMAND_SOFTWARE_VERSION: bytes([1, 5]),
        COMMAND_MEASUREMENT: measurement_block(layout),
        COMMAND_SETUP: (2530).to_bytes(2, "big")
        + bytes(54)
        + (1).to_bytes(2, "big")
        + b"\x01",
    }
    transport: Any = make(
        monkeypatch, FakePort(responder=inverter(responses)), protocol=protocol
    )
    out: dict[str, Any] = transport.read_data()
    assert out["part_number"] == "EOE46010010"
    assert (
        out["ac_voltage_l1"] == approx(230.5)
        and out["ac_current_l1"] == approx(12.34)
        and out["ac_power_l1"] == 2850
    )
    assert out["ac_frequency_l1"] == approx(50.01)
    assert (
        out["pv1_voltage"] == approx(610.0)
        and out["pv1_current"] == approx(5.12)
        and out["pv1_power"] == 3120
    )
    assert (
        out["ac_power"] == 8500
        and out["energy_today"] == approx(12.345)
        and out["total_energy"] == 4321
    )
    assert out["temperature_inside_rack"] == -5
    assert out["status_ac_output_1"] == 3, (
        "a 0x03 byte inside the data must not end the frame"
    )
    assert (
        out["variant"] == variant
        and out["software_version_major"] == 1
        and out["software_version_minor"] == 5
    )
    assert (
        out["grid_overvoltage_setpoint"] == approx(253.0)
        and out["country_configuration_desc"] == "Insulation enabled"
    )
    transport._log.warning.assert_not_called()  # pyright: ignore[reportPrivateUsage]


def test_the_measurement_block_is_asked_for_every_cycle_and_the_setup_block_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses: dict[int, bytes] = {
        COMMAND_IDENTIFICATION: identification(205),
        COMMAND_SOFTWARE_VERSION: bytes([1, 5]),
        COMMAND_MEASUREMENT: measurement_block("8.4"),
        COMMAND_SETUP: bytes(59),
    }
    port: FakePort = FakePort(responder=inverter(responses))
    transport: Any = make(monkeypatch, port)
    transport.read_data()
    first: list[int] = [(w[4] << 8) | w[5] for w in port.written]
    port.written.clear()
    transport.read_data()
    second: list[int] = [(w[4] << 8) | w[5] for w in port.written]
    assert COMMAND_SETUP in first and COMMAND_SETUP not in second, (
        "the setup block is static and is read once"
    )
    assert COMMAND_SOFTWARE_VERSION in first and COMMAND_SOFTWARE_VERSION not in second
    assert second == [COMMAND_MEASUREMENT], (
        "one request returns the whole measurement block"
    )


def test_a_sleeping_inverter_gives_an_empty_poll_without_warnings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch, FakePort(responder=inverter({}, asleep=True)))
    assert transport.read_data() == {}
    transport._log.warning.assert_not_called()  # pyright: ignore[reportPrivateUsage]


def test_a_nak_for_one_block_does_not_stop_the_rest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(
        monkeypatch,
        FakePort(
            responder=inverter(
                {
                    COMMAND_IDENTIFICATION: identification(205),
                    COMMAND_MEASUREMENT: measurement_block("8.4"),
                }
            )
        ),
    )
    out: dict[str, Any] = transport.read_data()
    assert (
        out["ac_voltage_l1"] == approx(230.5) and "grid_overvoltage_setpoint" not in out
    )
