# Description: Unit tests for the JBD BMS transport (serial_jbd) and its jbd_bms protocol definition.
# File: test_serial_jbd.py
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
# These tests deliberately exercise protected members (_read_command, _process_raw, _poll_commands, ...).
"""
Unit tests for classes.transports.serial_jbd.

The test vectors are the worked examples in the JBD communication protocol document (read requests,
the 0x03/0x04/0x05 replies and the 17-cell narrative example), so decoding is checked against the
manufacturer's own numbers. No hardware is involved: the serial port is faked.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from conftest import DummySettings, approx
from serial_support import FakePort, install_serial_layer, unplug

from classes.protocol_settings import Registry_Type, protocol_settings
from classes.transports.serial_jbd import serial_jbd
from classes.transports.serial_length_transport import serial_length_transport

REPO: Path = Path(__file__).resolve().parent.parent

# --- vectors from the JBD protocol document -------------------------------------------------------------
REQUEST_03: bytes = bytes.fromhex("DDA50300FFFD77")
REQUEST_04: bytes = bytes.fromhex("DDA50400FFFC77")
REQUEST_05: bytes = bytes.fromhex("DDA50500FFFB77")
RESPONSE_03_EXAMPLE_1: bytes = bytes.fromhex("DD03001B1700000002D003E8000020780000000000001048030F020B760B82FBFF77")
RESPONSE_04_15_CELLS: bytes = bytes.fromhex("DD04001E0F660F630F630F640F3E0F630F370F5B0F650F3B0F630F630F3C0F660F3DF9F977")
RESPONSE_05_VERSION: bytes = bytes.fromhex("DD05000A30313233343536373839FDE977")
NARRATIVE_03: bytes = bytes.fromhex("DD03001F19DFF8240DA50FA00002249100000000000012570311040B980BA90B960B97F89A77")
NARRATIVE_04: bytes = bytes.fromhex("DD0400220EC80EC80ECB0ECF0ECA0EC70ECA0ECD0EC90ECA0ECB0ECB0EC80ECC0EC80EC90EC9F18777")

ENTER_FACTORY_FRAME: bytes = bytes.fromhex("DD5A00025678FF3077")
EXIT_FACTORY_FRAME: bytes = bytes.fromhex("DD5A01020000FFFD77")
EEPROM_COMMANDS: list[int] = [*range(0x10, 0x46), 0xA0, 0xA1, 0xA2]
ALL_COMMANDS: list[int] = [3, 4, 5, *EEPROM_COMMANDS]

def payload_of(frame: bytes) -> bytes:
    return frame[4:4 + frame[3]]


def jbd_frame(command: int, data: bytes, status: int = 0) -> bytes:
    """A JBD response built independently of the transport."""
    body: bytes = bytes([status, len(data)]) + data
    return bytes([0xDD, command]) + body + ((0x10000 - sum(body)) & 0xFFFF).to_bytes(2, "big") + b"\x77"


def make(monkeypatch: pytest.MonkeyPatch, port: FakePort | None = None, **values: Any) -> Any:
    install_serial_layer(monkeypatch, port)
    merged: dict[str, Any] = {"port": "/dev/ttyUSB0", "protocol_version": "jbd_bms", "timeout": "0.05", **values}
    transport: serial_jbd = serial_jbd(DummySettings(**merged))  # type: ignore[arg-type]
    transport._log = MagicMock()
    return transport


def eeprom_payload(command: int) -> bytes:
    """Return a realistic 2-byte or ASCII payload for JBD EEPROM command ``0x10``–``0xA2``."""
    samples: dict[int, bytes] = {
        0x10: (10000).to_bytes(2, "big"),          # design_capacity = 100.00 Ah
        0x11: (8000).to_bytes(2, "big"),           # cycle_capacity = 80.00 Ah
        0x12: (3600).to_bytes(2, "big"),           # cell_full_voltage = 3.600 V
        0x13: (2700).to_bytes(2, "big"),           # cell_empty_voltage = 2.700 V
        0x20: (5840).to_bytes(2, "big"),           # pack_over_voltage = 58.40 V
        0x24: (3650).to_bytes(2, "big"),           # cell_over_voltage = 3.650 V
        0x2D: (0b0000_0101).to_bytes(2, "big"),    # switch enabled, balance enabled
        0x2E: (0b0000_0011).to_bytes(2, "big"),    # NTC 1 enabled, NTC 2 enabled
        0x2F: (16).to_bytes(2, "big"),             # configured_cell_count = 16
        0xA0: b"JBD48200000",                      # manufacturer_name
        0xA1: b"UP16S019",                         # model_name
        0xA2: b"ECO-LFP48100",                     # barcode
    }
    if command in samples:
        return samples[command]
    if 0x18 <= command <= 0x1F:
        return (2981).to_bytes(2, "big")           # 25.0 °C in 0.1 K
    return (0).to_bytes(2, "big")


def simulated_pack(unanswered: tuple[int, ...] = ()) -> FakePort:
    """A JBD pack that answers live read commands and EEPROM startup commands when unlocked."""
    state: dict[str, bool] = {"factory": False}
    live_replies: dict[bytes, bytes] = {
        REQUEST_03: NARRATIVE_03,
        REQUEST_04: NARRATIVE_04,
        REQUEST_05: RESPONSE_05_VERSION,
    }

    def responder(request: bytes) -> bytes | None:
        if request == ENTER_FACTORY_FRAME:
            state["factory"] = True
            return jbd_frame(0x00, b"")
        if request == EXIT_FACTORY_FRAME:
            state["factory"] = False
            return jbd_frame(0x01, b"")

        cmd: int = request[2]
        if cmd in unanswered:
            return None
        if request in live_replies:
            return live_replies[request]
        if cmd in EEPROM_COMMANDS:
            return jbd_frame(cmd, eeprom_payload(cmd)) if state["factory"] else jbd_frame(cmd, b"", status=0x80)
        return None

    return FakePort(responder=responder)



# --------------------------------------------------------------------------- #
# frames                                                                      #
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("command", "expected"), [(3, REQUEST_03), (4, REQUEST_04), (5, REQUEST_05)])
def test_requests_match_the_documents_frames(monkeypatch: pytest.MonkeyPatch, command: int, expected: bytes) -> None:
    assert make(monkeypatch).build_frame(command) == expected


@pytest.mark.parametrize("frame", [RESPONSE_03_EXAMPLE_1, RESPONSE_04_15_CELLS, RESPONSE_05_VERSION, NARRATIVE_03, NARRATIVE_04])
def test_the_documents_replies_decode(monkeypatch: pytest.MonkeyPatch, frame: bytes) -> None:
    decoded: SimpleNamespace | None = make(monkeypatch).decode_frame(frame)
    assert decoded is not None
    assert decoded.command == frame[1]
    assert decoded.status == 0
    assert decoded.payload == payload_of(frame)


def test_the_checksum_rule() -> None:
    """0x10000 minus the sum of the bytes from the command/status through the data."""
    for frame in (RESPONSE_03_EXAMPLE_1, NARRATIVE_04, RESPONSE_05_VERSION):
        assert serial_jbd.calculate_checksum(frame[2:4 + frame[3]]) == int.from_bytes(frame[4 + frame[3]:6 + frame[3]], "big")


def test_a_frame_is_seven_bytes_longer_than_its_data() -> None:
    """The rule the client uses to find the end of a frame: 4 header bytes, the data, 2 checksum bytes, the end marker."""
    for frame in (RESPONSE_03_EXAMPLE_1, NARRATIVE_04, RESPONSE_05_VERSION):
        assert len(frame) == frame[3] + serial_jbd.LENGTH_OFFSET + serial_jbd.LENGTH_ADJUST


def test_frame_layout_matches_what_the_length_client_needs() -> None:
    assert (serial_jbd.START, serial_jbd.LENGTH_OFFSET, serial_jbd.LENGTH_SIZE) == (b"\xdd", 3, 1)


def mutated(frame: bytes, index: int, value: int) -> bytes:
    changed: bytearray = bytearray(frame)
    changed[index] = value
    return bytes(changed)


@pytest.mark.parametrize(
    "frame",
    [
        mutated(RESPONSE_05_VERSION, 0, 0xDC),                # wrong start
        mutated(RESPONSE_05_VERSION, -1, 0x76),               # wrong end
        RESPONSE_05_VERSION[:5],                              # too short
        mutated(RESPONSE_05_VERSION, 3, 0x0B),                # length byte disagrees with the size
        mutated(RESPONSE_05_VERSION, 8, 0x58),                # a data byte changed: checksum no longer holds
        jbd_frame(0x03, b"\x00\x01", status=0x80),            # the pack refused the command
    ],
    ids=["start", "end", "short", "length", "checksum", "refused"],
)
def test_an_invalid_reply_is_rejected_and_logged(monkeypatch: pytest.MonkeyPatch, frame: bytes) -> None:
    transport: Any = make(monkeypatch)
    assert transport.decode_frame(frame) is None
    transport._log.warning.assert_called()


def test_a_reply_to_a_different_command_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make(monkeypatch)
    transport._exchange = MagicMock(return_value=NARRATIVE_04)
    assert transport._read_command(3) is None


# --------------------------------------------------------------------------- #
# the protocol definition, decoded through the real loader                     #
# --------------------------------------------------------------------------- #

def test_the_protocol_loads_and_names_its_transport() -> None:
    settings = protocol_settings("jbd_bms")
    assert settings.settings["transport"] == "serial_jbd"
    assert int(settings.settings["baud"]) == serial_jbd.DEFAULT_BAUDRATE
    registry_type: Registry_Type = next(iter(settings.registry_map))
    names: list[str] = [entry.variable_name for entry in settings.get_registry_map(registry_type)]
    assert len(names) == len(set(names)), "variable names must be unique"

def test_it_polls_the_three_read_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    assert make(monkeypatch)._poll_commands() == ALL_COMMANDS

def test_the_documents_narrative_example_decodes_to_its_stated_values(monkeypatch: pytest.MonkeyPatch) -> None:
    out: dict[str, Any] = make(monkeypatch)._process_raw({3: payload_of(NARRATIVE_03), 4: payload_of(NARRATIVE_04), 5: payload_of(RESPONSE_05_VERSION)})

    assert out["total_voltage"] == approx(66.23)
    assert out["current"] == approx(-20.12)
    assert out["residual_capacity"] == approx(34.93)
    assert out["nominal_capacity"] == approx(40.0)
    assert out["cycle_count"] == 2
    assert out["state_of_charge"] == 87
    assert out["cell_count"] == 17
    assert out["temperature_sensor_count"] == 4
    for i, expected in enumerate([23.7, 25.4, 23.5, 23.6], start=1):
        assert out[f"temperature_{i}"] == approx(expected)
    assert out["cell_1_voltage"] == approx(3.784)
    assert out["cell_4_voltage"] == approx(3.791)
    assert out["cell_17_voltage"] == approx(3.785)
    assert out["mosfet_status_desc"] == "charging MOSFET on,discharging MOSFET on"
    assert out["hardware_version"] == "0123456789"


def test_cells_and_sensors_the_pack_does_not_have_are_not_published(monkeypatch: pytest.MonkeyPatch) -> None:
    """The map has 32 cell rows and 6 temperature rows; a 17-cell pack with 4 sensors must not get zero-volt phantoms."""
    out: dict[str, Any] = make(monkeypatch)._process_raw({3: payload_of(NARRATIVE_03), 4: payload_of(NARRATIVE_04)})
    assert "cell_17_voltage" in out
    assert "cell_18_voltage" not in out
    assert "cell_32_voltage" not in out
    assert "temperature_4" in out
    assert "temperature_5" not in out
    assert "temperature_6" not in out


def test_a_short_version_string_is_still_published(monkeypatch: pytest.MonkeyPatch) -> None:
    """The map reserves 31 characters for the text, but the pack returns only what it has."""
    out: dict[str, Any] = make(monkeypatch)._process_raw({5: b"JBD-SP04S"})
    assert out["hardware_version"] == "JBD-SP04S"


def test_protection_flags_are_named(monkeypatch: pytest.MonkeyPatch) -> None:
    data: bytearray = bytearray(payload_of(NARRATIVE_03))
    data[16:18] = (0b0000_0000_0000_0101).to_bytes(2, "big")  # cell block over voltage, battery over voltage
    out: dict[str, Any] = make(monkeypatch)._process_raw({3: bytes(data)})
    assert out["protection_status_desc"] == "cell block over voltage,battery over voltage"


def test_a_clean_pack_reports_no_protection(monkeypatch: pytest.MonkeyPatch) -> None:
    assert make(monkeypatch)._process_raw({3: payload_of(NARRATIVE_03)})["protection_status_desc"] == ""


def test_balancing_cells_are_named(monkeypatch: pytest.MonkeyPatch) -> None:
    data: bytearray = bytearray(payload_of(NARRATIVE_03))
    data[12:14] = (0b0000_0000_0000_0110).to_bytes(2, "big")  # cells 2 and 3
    out: dict[str, Any] = make(monkeypatch)._process_raw({3: bytes(data)})
    assert out["balance_status_1_16_desc"] == "cell 2 balancing,cell 3 balancing"


@pytest.mark.parametrize(("flags", "expected"), [(0b00, ""), (0b01, "charging MOSFET on"), (0b10, "discharging MOSFET on")])
def test_each_mosfet_is_reported_on_its_own(monkeypatch: pytest.MonkeyPatch, flags: int, expected: str) -> None:
    data: bytearray = bytearray(payload_of(NARRATIVE_03))
    data[20] = flags
    assert make(monkeypatch)._process_raw({3: bytes(data)})["mosfet_status_desc"] == expected


def test_a_charging_pack_reports_a_positive_current(monkeypatch: pytest.MonkeyPatch) -> None:
    data: bytearray = bytearray(payload_of(NARRATIVE_03))
    data[2:4] = (1500).to_bytes(2, "big")
    assert make(monkeypatch)._process_raw({3: bytes(data)})["current"] == approx(15.0)


def test_a_command_that_did_not_answer_leaves_its_variables_out(monkeypatch: pytest.MonkeyPatch) -> None:
    out: dict[str, Any] = make(monkeypatch)._process_raw({3: payload_of(NARRATIVE_03)})
    assert "total_voltage" in out
    assert "cell_1_voltage" not in out
    assert "hardware_version" not in out


# --------------------------------------------------------------------------- #
# the whole stack: real client, real framing, real protocol, a simulated pack #
# --------------------------------------------------------------------------- #

def test_it_polls_all_read_and_startup_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    assert make(monkeypatch)._poll_commands() == ALL_COMMANDS

def test_a_full_poll_of_a_simulated_pack(monkeypatch: pytest.MonkeyPatch) -> None:
    port: FakePort = simulated_pack()
    transport: Any = make(monkeypatch, port)

    out: dict[str, Any] = transport.read_data()

    assert port.written[0] == ENTER_FACTORY_FRAME
    assert port.written[-1] == EXIT_FACTORY_FRAME
    assert out["total_voltage"] == approx(66.23)
    assert out["cell_17_voltage"] == approx(3.785)
    assert out["hardware_version"] == "0123456789"
    assert out["design_capacity"] == approx(100.0)
    assert out["configured_cell_count"] == 16
    assert out["manufacturer_name"] == "JBD48200000"


def test_startup_eeprom_registers_are_cached_after_first_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    port: FakePort = simulated_pack()
    transport: Any = make(monkeypatch, port)

    first: dict[str, Any] = transport.read_data()
    port.written.clear()
    second: dict[str, Any] = transport.read_data()

    assert port.written == [REQUEST_03, REQUEST_04]
    assert first["hardware_version"] == second["hardware_version"] == "0123456789"
    assert first["design_capacity"] == second["design_capacity"] == approx(100.0)


def test_a_pack_that_stops_answering_one_command_still_gives_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make(monkeypatch, simulated_pack(unanswered=(5,)))
    transport._start_cycle_tracking()

    out: dict[str, Any] = transport.read_data()

    assert "total_voltage" in out
    assert "hardware_version" not in out
    result = transport.get_cycle_result()
    assert (result.expected_units, result.completed_units) == (len(ALL_COMMANDS), len(ALL_COMMANDS) - 1)
    assert result.is_complete is False, "bridges that need a complete cycle must not write this poll"


def test_the_interleaved_read_takes_one_step_per_command(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make(monkeypatch, simulated_pack())
    assert list(transport.read_data_iter()) == [True] * len(ALL_COMMANDS)
    assert transport.get_partial_data()["state_of_charge"] == 87


@pytest.mark.parametrize("noise", [b"\x00\x13\x37", b"\xdd\x03\x00\xff"], ids=["junk", "stray start with an impossible length"])
def test_noise_ahead_of_the_reply_does_not_stop_the_poll(monkeypatch: pytest.MonkeyPatch, noise: bytes) -> None:
    """Junk, and a stray start byte whose length is larger than any JBD reply, are skipped; the exchange still succeeds."""
    def responder(request: bytes) -> bytes | None:
        return noise + NARRATIVE_03 if request == REQUEST_03 else None

    transport: Any = make(monkeypatch, FakePort(responder=responder))
    assert transport._read_command(3) == payload_of(NARRATIVE_03)


def test_a_port_that_is_not_there_yet_returns_nothing_instead_of_raising(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make(monkeypatch, simulated_pack())
    unplug(monkeypatch)
    assert transport.read_data() == {}, "no adapter: the poll is empty, the gateway keeps retrying"


# --------------------------------------------------------------------------- #
# settings and structure                                                      #
# --------------------------------------------------------------------------- #

def test_the_baud_rate_defaults_to_the_packs_usual(monkeypatch: pytest.MonkeyPatch) -> None:
    assert make(monkeypatch).baudrate == 9600
    assert make(monkeypatch, baudrate=19200).baudrate == 19200


def test_jbd_has_no_address(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="0-0"):
        make(monkeypatch, address=1)


def test_it_is_a_scraper_on_the_length_family(monkeypatch: pytest.MonkeyPatch) -> None:
    assert issubclass(serial_jbd, serial_length_transport)
    assert "transport_type" in vars(serial_jbd), "the web UI scanner reads it with ast; it cannot be inherited"
    assert serial_jbd.transport_type == "scraper"
    assert make(monkeypatch).scrape_target != ""


def test_the_protocol_files_are_consistent() -> None:
    meta: dict[str, Any] = json.loads((REPO / "protocols/jbd/jbd_bms.json").read_text(encoding="utf-8"))
    assert meta["transport"] == "serial_jbd"
    rows: list[dict[str, str]] = list(csv.DictReader((REPO / "protocols/jbd/jbd_bms.registry_map.csv").open(newline="", encoding="utf-8")))
    registers: set[str] = {
        row["register"].split(".")[0]
        for row in rows
        if row["register"] and not row["register"].lstrip().startswith("#")
    }
    expected_registers: set[str] = {str(cmd) for cmd in ALL_COMMANDS}
    assert registers == expected_registers, "the map covers live commands (3-5) and EEPROM commands (16-69, 160-162)"
    for name in (
        "protection_status",
        "mosfet_status",
        "balance_status_cells_1-16",
        "balance_status_cells_17-32",
        "function_config",
        "temperature_sensor_mask",
    ):
        assert f"{name}_codes" in meta

def test_jbd_packed_dates_and_delays_decode_to_synthetic_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make(monkeypatch)

    # Snapshot date: 2026-09-22 -> ((26 << 9) | (9 << 5) | 22) = 13622
    packed_date: int = (26 << 9) | (9 << 5) | 22

    # Snapshot raw delay registers (high byte = trigger delay s, low byte = release delay s):
    # 0x3A: 259  (0x0103 -> 1s, 3s)
    # 0x3B: 257  (0x0101 -> 1s, 1s)
    # 0x3C: 771  (0x0303 -> 3s, 3s)
    # 0x3D: 771  (0x0303 -> 3s, 3s)
    # 0x3E: 1112 (0x0458 -> 4s, 88s)
    # 0x3F: 572  (0x023C -> 2s, 60s)
    raw_info: dict[str, int | float | str] = {
        "production_date_raw": packed_date,
        "manufacture_date_raw": packed_date,
        "charge_temperature_delays_raw": 259,
        "discharge_temperature_delays_raw": 257,
        "pack_voltage_delays_raw": 771,
        "cell_voltage_delays_raw": 771,
        "charge_over_current_delays_raw": 1112,
        "discharge_over_current_delays_raw": 572,
    }

    processed: dict[str, int | float | str] = transport.post_process_data(dict(raw_info))

    assert processed["production_date"] == "2026-09-22"
    assert processed["manufacture_date"] == "2026-09-22"

    assert processed["charge_temperature_trigger_delay"] == 1
    assert processed["charge_temperature_release_delay"] == 3
    assert processed["discharge_temperature_trigger_delay"] == 1
    assert processed["discharge_temperature_release_delay"] == 1
    assert processed["pack_voltage_trigger_delay"] == 3
    assert processed["pack_voltage_release_delay"] == 3
    assert processed["cell_voltage_trigger_delay"] == 3
    assert processed["cell_voltage_release_delay"] == 3
    assert processed["charge_over_current_trigger_delay"] == 4
    assert processed["charge_over_current_release_delay"] == 88
    assert processed["discharge_over_current_trigger_delay"] == 2
    assert processed["discharge_over_current_release_delay"] == 60

    # Invalid month/day (e.g. unprogrammed 0) should be skipped cleanly without raising
    invalid: dict[str, int | float | str] = transport.post_process_data({"production_date_raw": 0})
    assert "production_date" not in invalid

    # Every synthetic field produced is declared in synthetic_fields_metadata
    declared_names: set[str] = {entry[0] for entry in transport.synthetic_fields_metadata}
    expected_synthetic: set[str] = {
        "production_date",
        "manufacture_date",
        "charge_temperature_trigger_delay",
        "charge_temperature_release_delay",
        "discharge_temperature_trigger_delay",
        "discharge_temperature_release_delay",
        "pack_voltage_trigger_delay",
        "pack_voltage_release_delay",
        "cell_voltage_trigger_delay",
        "cell_voltage_release_delay",
        "charge_over_current_trigger_delay",
        "charge_over_current_release_delay",
        "discharge_over_current_trigger_delay",
        "discharge_over_current_release_delay",
    }
    assert expected_synthetic <= declared_names
