# Description: Tests for the danfoss_ulx (UniLynx) and danfoss_slx (SLX) protocol definitions read through serial_comlynx.
# File: test_danfoss_ulx_slx.py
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
Unit tests for the UniLynx (danfoss_ulx) and SLX (danfoss_slx) maps.

The expected module, index and sub-index of every UniLynx row are pinned here from appendix C of Danfoss "ComLynx and
EtherLynx User Guide" (L00410320-04_01), so a change to the map has to be a deliberate change to the guide's table. The
transport itself is covered by test_serial_comlynx.py; here it is only used to poll a simulated inverter end to end.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest
from conftest import approx
from serial_support import FakePort
from test_serial_comlynx import (
    PRODUCT,
    SERIAL,
    TOTAL_ENERGY_VALUE,
    content_of,
    inverter,
    make,
    request_name,
)

from classes.protocol_settings import Registry_Type, protocol_settings
from classes.transports.serial_comlynx import COMMAND_NODE_INFORMATION

REPO: Path = Path(__file__).resolve().parent.parent
DANFOSS: Path = REPO / "protocols" / "danfoss"

ULX_MODULES: set[int] = {1, 2, 3, 4, 13, 14}
""" DC modules 1-3, the AC module 4, the RS485 bridge 13 and the display 14 """
SLX_MODULES: set[int] = {8}
""" the communication board """

PROTOCOL_MODULES: dict[str, set[int]] = {
    "danfoss_ulx": ULX_MODULES,
    "danfoss_slx": SLX_MODULES,
}

# variable name -> (module, index, sub-index, wire width in bytes), from appendix C of the guide
ULX_GUIDE: dict[str, tuple[int, int, int, int]] = {
    "hardware_type_ac": (4, 0x1E, 0x14, 1),
    "hardware_type_dc1": (1, 0x1E, 0x14, 1),
    "hardware_type_dc2": (2, 0x1E, 0x14, 1),
    "hardware_type_dc3": (3, 0x1E, 0x14, 1),
    "software_version": (4, 0x32, 0x01, 4),
    "software_version_bridge": (13, 0x32, 0x01, 4),
    "software_version_display": (14, 0x32, 0x01, 4),
    "software_version_dc1": (1, 0x32, 0x01, 4),
    "software_version_dc2": (2, 0x32, 0x01, 4),
    "software_version_dc3": (3, 0x32, 0x01, 4),
    "operation_mode": (4, 0x0A, 0x02, 1),
    "modules_in_use_mask": (4, 0x0A, 0x0A, 2),
    "latest_event": (13, 0x0A, 0x28, 1),
    "latest_event_module": (13, 0x0A, 0x29, 1),
    "ac_power": (4, 0x01, 0x01, 4),
    "total_energy": (4, 0x01, 0x02, 4),
    "energy_today": (4, 0x01, 0x04, 4),
    "dc1_power": (1, 0x01, 0x01, 4),
    "dc2_power": (2, 0x01, 0x01, 4),
    "dc3_power": (3, 0x01, 0x01, 4),
    "dc1_total_energy": (1, 0x01, 0x02, 4),
    "dc2_total_energy": (2, 0x01, 0x02, 4),
    "dc3_total_energy": (3, 0x01, 0x02, 4),
    "dc1_energy_today": (1, 0x01, 0x04, 4),
    "dc2_energy_today": (2, 0x01, 0x04, 4),
    "dc3_energy_today": (3, 0x01, 0x04, 4),
    "grid_power": (13, 0x02, 0x01, 4),
    "grid_voltage": (13, 0x02, 0x14, 2),
    "grid_current": (13, 0x02, 0x15, 2),
    "grid_frequency": (13, 0x02, 0x16, 2),
    "pv1_voltage": (13, 0x02, 0x28, 2),
    "pv2_voltage": (13, 0x02, 0x29, 2),
    "pv3_voltage": (13, 0x02, 0x2A, 2),
    "pv1_current": (13, 0x02, 0x2D, 2),
    "pv2_current": (13, 0x02, 0x2E, 2),
    "pv3_current": (13, 0x02, 0x2F, 2),
}

WIDTH_TYPES: dict[int, str] = {1: "BYTE", 2: "USHORT", 4: "UINT"}


def rows_of(protocol: str) -> list[dict[str, str]]:
    path: Path = DANFOSS / f"{protocol}.registry_map.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def by_name(protocol: str) -> dict[str, dict[str, str]]:
    return {row["variable_name"]: row for row in rows_of(protocol)}


def comments_of(protocol: str) -> dict[str, str]:
    path: Path = DANFOSS / f"{protocol}.registry_map.csv"
    found: dict[str, str] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.reader(handle):
            if row and row[0].startswith("# "):
                key, _, text = row[0][2:].partition(":")
                found[key] = text
    return found


def codes_of(protocol: str) -> dict[str, dict[str, str]]:
    data: dict[str, Any] = json.loads(
        (DANFOSS / f"{protocol}.json").read_text(encoding="utf-8")
    )
    return {key: value for key, value in data.items() if key.endswith("_codes")}


def decode(protocol: str, raw: dict[int, bytes]) -> dict[str, int | float | str]:
    settings: protocol_settings = protocol_settings(protocol)
    return settings.process_registery(
        raw, settings.get_registry_map(Registry_Type.CUSTOM_BUS)
    )


def command_of(row: dict[str, str]) -> int:
    return int(row["register"].split(".")[0], 16)


PROTOCOLS: list[str] = ["danfoss_ulx", "danfoss_slx"]


# --------------------------------------------------------------------------- #
# both maps                                                                   #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("protocol", PROTOCOLS)
def test_the_map_loads_and_names_are_unique(protocol: str) -> None:
    names: list[str] = [row["variable_name"] for row in rows_of(protocol)]
    assert len(names) == len(set(names))
    settings: protocol_settings = protocol_settings(protocol)
    assert settings.get_registry_map(Registry_Type.CUSTOM_BUS)


@pytest.mark.parametrize("protocol", PROTOCOLS)
def test_the_map_has_its_comment_rows(protocol: str) -> None:
    assert set(comments_of(protocol)) == {"SOURCES", "PROTOCOL", "SCOPE", "STATIC"}


@pytest.mark.parametrize("protocol", PROTOCOLS)
def test_the_protocol_file_selects_the_comlynx_transport(protocol: str) -> None:
    settings: dict[str, Any] = json.loads(
        (DANFOSS / f"{protocol}.json").read_text(encoding="utf-8")
    )
    assert settings["transport"] == "serial_comlynx"
    assert settings["baud"] == 19200
    assert settings["byteorder"] == "little_endian_byte_swap-DCBA"
    for key in (
        "send_holding_register",
        "send_input_register",
        "send_coil_register",
        "send_discrete_register",
    ):
        assert settings[key] is False, key


@pytest.mark.parametrize("protocol", PROTOCOLS)
def test_every_register_is_0xmmiiss_with_a_valid_module(protocol: str) -> None:
    for row in rows_of(protocol):
        command: int = command_of(row)
        if command == COMMAND_NODE_INFORMATION:
            continue
        module, index, sub_index = command >> 16, (command >> 8) & 0xFF, command & 0xFF
        assert module in PROTOCOL_MODULES[protocol], row["variable_name"]
        assert 0 <= index <= 0xFF and 0 <= sub_index <= 0xFF
        assert row["register"].endswith(".0"), row["variable_name"]
        assert command <= 0xFFFFFF


@pytest.mark.parametrize("protocol", PROTOCOLS)
def test_rows_are_read_only(protocol: str) -> None:
    assert {row["writable"] for row in rows_of(protocol)} <= {"R", "RD"}


@pytest.mark.parametrize("protocol", PROTOCOLS)
def test_node_information_rows_are_startup(protocol: str) -> None:
    rows: dict[str, dict[str, str]] = by_name(protocol)
    assert rows["product_number"]["register"] == "0x13.0"
    assert rows["serial_number"]["register"] == "0x13.12"
    for name in ("product_number", "serial_number"):
        assert rows[name]["read_interval"] == "startup"
        assert rows[name]["data_type"] == "ASCII.11"


# --------------------------------------------------------------------------- #
# SLX                                                                         #
# --------------------------------------------------------------------------- #


def test_the_slx_map_has_no_pv_input_2_or_3_rows() -> None:
    names: set[str] = set(by_name("danfoss_slx"))
    assert not {name for name in names if name.startswith(("pv2_", "pv3_"))}
    assert {"pv1_voltage", "pv1_current", "pv1_power", "pv1_energy"} <= names


def test_the_slx_map_is_the_tlx_map_without_pv_inputs_2_and_3() -> None:
    tlx: dict[str, dict[str, str]] = by_name("danfoss_tlx")
    slx: dict[str, dict[str, str]] = by_name("danfoss_slx")
    removed: set[str] = set(tlx) - set(slx)
    assert removed == {
        f"pv{n}_{kind}"
        for n in (2, 3)
        for kind in ("voltage", "current", "power", "energy")
    }
    for name, row in slx.items():
        for key in ("register", "unit", "data_type", "read_interval", "writable"):
            assert row[key] == tlx[name][key], (name, key)


def test_the_slx_map_has_no_hardware_type_or_supported_types_row() -> None:
    registers: set[int] = {command_of(row) for row in rows_of("danfoss_slx")}
    assert 0x081E14 not in registers and 0x081E32 not in registers


def test_the_slx_sensor_rows_are_read_disabled_and_nothing_else_is() -> None:
    disabled: set[str] = {
        name for name, row in by_name("danfoss_slx").items() if row["writable"] == "RD"
    }
    assert disabled == {"irradiance", "ambient_temperature", "pv_array_temperature"}


def test_the_slx_static_rows_are_startup() -> None:
    rows: dict[str, dict[str, str]] = by_name("danfoss_slx")
    for name in ("nominal_power", "software_version"):
        assert rows[name]["read_interval"] == "startup"


def test_the_slx_operation_mode_table_covers_codes_0_to_89() -> None:
    codes: dict[str, str] = codes_of("danfoss_slx")["operation_mode_codes"]
    assert sorted(int(code) for code in codes) == list(range(90))
    assert codes == codes_of("danfoss_tlx")["operation_mode_codes"]
    assert codes["65"] == "On grid, producing" and codes["72"].startswith("Fail safe")


def test_the_slx_values_decode_lsb_first() -> None:
    out: dict[str, int | float | str] = decode(
        "danfoss_slx",
        {
            0x080102: TOTAL_ENERGY_VALUE,
            0x080228: (3105).to_bytes(2, "little") + b"\x00\x00",
            0x080246: (4321).to_bytes(4, "little"),
            0x080A02: (62).to_bytes(2, "little") + b"\x00\x00",
        },
    )
    assert out["total_energy"] == approx(120000.0)
    assert out["pv1_voltage"] == approx(310.5)
    assert out["grid_power"] == 4321
    assert out["operation_mode_desc"] == "On grid, producing"


# --------------------------------------------------------------------------- #
# UniLynx                                                                     #
# --------------------------------------------------------------------------- #


def test_the_ulx_map_matches_the_guide_row_for_row() -> None:
    rows: dict[str, dict[str, str]] = by_name("danfoss_ulx")
    for name, (module, index, sub_index, width) in ULX_GUIDE.items():
        assert name in rows, name
        expected: int = (module << 16) | (index << 8) | sub_index
        assert command_of(rows[name]) == expected, f"{name}: {expected:#08x}"
        assert rows[name]["data_type"] == WIDTH_TYPES[width], name


def test_the_ulx_map_has_no_rows_beyond_the_guide_table() -> None:
    extra: set[str] = set(by_name("danfoss_ulx")) - set(ULX_GUIDE)
    assert extra == {"product_number", "serial_number"}


def test_unilynx_has_no_pv_power_row() -> None:
    names: set[str] = set(by_name("danfoss_ulx"))
    assert not {name for name in names if name.startswith("pv") and "power" in name}


def test_the_ulx_live_values_come_from_the_smoothed_module_13() -> None:
    rows: dict[str, dict[str, str]] = by_name("danfoss_ulx")
    for name in (
        "grid_power",
        "grid_voltage",
        "grid_current",
        "grid_frequency",
        "pv1_voltage",
        "pv1_current",
        "pv2_voltage",
        "pv2_current",
    ):
        assert command_of(rows[name]) >> 16 == 13, name
        assert "5 s apart" in rows[name]["note"] or "smoothed" in rows[name]["note"]
    for name in ("ac_power", "total_energy", "energy_today", "operation_mode"):
        assert command_of(rows[name]) >> 16 == 4, name
    assert "smoothed" in comments_of("danfoss_ulx")["SCOPE"]


def test_the_ulx_static_rows_are_startup() -> None:
    rows: dict[str, dict[str, str]] = by_name("danfoss_ulx")
    startup: set[str] = {
        name for name, row in rows.items() if row["read_interval"] == "startup"
    }
    assert startup == {
        "product_number",
        "serial_number",
        "hardware_type_ac",
        "hardware_type_dc1",
        "hardware_type_dc2",
        "hardware_type_dc3",
        "software_version",
        "software_version_bridge",
        "software_version_display",
        "software_version_dc1",
        "software_version_dc2",
        "software_version_dc3",
    }


def test_the_ulx_optional_hardware_is_read_disabled() -> None:
    rows: dict[str, dict[str, str]] = by_name("danfoss_ulx")
    disabled: set[str] = {name for name, row in rows.items() if row["writable"] == "RD"}
    expected: set[str] = {"pv3_voltage", "pv3_current", "software_version_display"}
    for module in (1, 2, 3):
        expected |= {
            f"dc{module}_power",
            f"dc{module}_total_energy",
            f"dc{module}_energy_today",
            f"hardware_type_dc{module}",
            f"software_version_dc{module}",
        }
    assert disabled == expected
    for name in ("pv3_voltage", "pv3_current", "pv2_voltage", "pv2_current"):
        assert "fewer than" in rows[name]["note"] or name.startswith("pv1")
    for name in ("pv2_voltage", "pv2_current", "pv3_voltage", "pv3_current"):
        assert "fewer than" in rows[name]["note"], name


def test_the_ulx_notes_name_the_software_requirement_of_module_13() -> None:
    rows: dict[str, dict[str, str]] = by_name("danfoss_ulx")
    for name in ("grid_voltage", "grid_current", "grid_frequency", "latest_event"):
        assert "1.02" in rows[name]["note"], name


def test_the_guides_worked_example_decodes_to_120_000_kwh() -> None:
    out: dict[str, int | float | str] = decode(
        "danfoss_ulx", {0x040102: TOTAL_ENERGY_VALUE}
    )
    assert out["total_energy"] == approx(120000.0)


def test_ulx_values_decode_least_significant_byte_first_in_every_width() -> None:
    out: dict[str, int | float | str] = decode(
        "danfoss_ulx",
        {
            0x040A02: bytes([6, 0, 0, 0]),
            0x040A0A: (0x16).to_bytes(2, "little") + b"\x00\x00",
            0x0D0214: (231).to_bytes(2, "little") + b"\x00\x00",
            0x0D0215: (6500).to_bytes(2, "little") + b"\x00\x00",
            0x0D0216: (5001).to_bytes(2, "little") + b"\x00\x00",
            0x0D0228: (3105).to_bytes(2, "little") + b"\x00\x00",
            0x0D022D: (4200).to_bytes(2, "little") + b"\x00\x00",
            0x040101: (1500).to_bytes(4, "little"),
            0x040104: (12345).to_bytes(4, "little"),
            0x043201: (102).to_bytes(4, "little"),
        },
    )
    assert out["operation_mode"] == 6, "8 bit"
    assert out["modules_in_use_mask"] == 0x16, "16 bit"
    assert out["grid_voltage"] == approx(231.0)
    assert out["grid_current"] == approx(6.5), "mA to A"
    assert out["grid_frequency"] == approx(50.01), "Hz/100"
    assert out["pv1_voltage"] == approx(310.5), "V/10"
    assert out["pv1_current"] == approx(4.2)
    assert out["ac_power"] == 1500, "32 bit"
    assert out["energy_today"] == approx(12.345), "Wh to kWh"
    assert out["software_version"] == approx(1.02), "/100"


def test_a_byte_row_ignores_the_other_value_bytes() -> None:
    out: dict[str, int | float | str] = decode(
        "danfoss_ulx", {0x0D0A28: bytes([13, 0xAA, 0xBB, 0xCC])}
    )
    assert out["latest_event"] == 13


def test_the_node_information_strings_decode() -> None:
    out: dict[str, int | float | str] = decode(
        "danfoss_ulx", {0x13: PRODUCT + SERIAL + bytes([1, 2, 3, 0, 0])}
    )
    assert out["product_number"] == "A0020000303"
    assert out["serial_number"] == "123400H2106"


# --------------------------------------------------------------------------- #
# UniLynx code tables                                                         #
# --------------------------------------------------------------------------- #


def test_the_ulx_operation_mode_table_has_the_three_documented_modes() -> None:
    codes: dict[str, str] = codes_of("danfoss_ulx")["operation_mode_codes"]
    assert codes == {"4": "Standby", "5": "Connecting", "6": "Grid"}


@pytest.mark.parametrize(
    ("raw", "text"),
    [(4, "Standby"), (5, "Connecting"), (6, "Grid")],
)
def test_the_ulx_operation_mode_is_described(raw: int, text: str) -> None:
    out: dict[str, int | float | str] = decode(
        "danfoss_ulx", {0x040A02: bytes([raw, 0, 0, 0])}
    )
    assert out["operation_mode_desc"] == text


EVENTS: dict[int, str] = {
    1: "U 3.3",
    2: "U 5.0",
    3: "U 15.0",
    4: "U PV",
    5: "U-SNUBBER",
    7: "U DC-BUS",
    8: "U-GRID",
    9: "F-GRID",
    12: "IPM CURRENT",
    13: "ENS",
    14: "ENS RAM",
    15: "ENS FL. CHKSM",
    16: "ENS EP. CHKSM",
    17: "HW TRIP",
    25: "TEMP HIGH",
    26: "EEPROM_READ",
    27: "EEPROM_COUNTRY_SETTINGS_CHECKSUM",
    29: "EPRM PAR. LIM",
    44: "ENS COM ERR",
    45: "ENS IMPEDANCE",
    48: "PV-CONFIG-ERR",
    50: "GROUND_FAULT",
    51: "ENS_RAM_DIFF",
}


def test_the_ulx_event_table_matches_the_guide_and_the_rest_is_unspecified() -> None:
    codes: dict[str, str] = codes_of("danfoss_ulx")["latest_event_codes"]
    assert sorted(int(code) for code in codes) == list(range(256))
    for code, text in EVENTS.items():
        assert codes[str(code)] == text, code
    unspecified: set[int] = {
        int(code) for code, text in codes.items() if text == "Unspecified event"
    }
    assert unspecified == set(range(256)) - set(EVENTS)


@pytest.mark.parametrize(
    ("raw", "text"), [(13, "ENS"), (50, "GROUND_FAULT"), (6, "Unspecified event")]
)
def test_the_ulx_latest_event_is_described(raw: int, text: str) -> None:
    out: dict[str, int | float | str] = decode(
        "danfoss_ulx", {0x0D0A28: bytes([raw, 0, 0, 0])}
    )
    assert out["latest_event_desc"] == text


def test_the_ulx_hardware_type_ids_are_described() -> None:
    expected: dict[str, str] = {
        "1": "AC module, 1600 W",
        "2": "AC module, 3200 W",
        "3": "AC module, 4800 W",
        "4": "DC module, medium voltage",
        "5": "DC module, high voltage",
    }
    tables: dict[str, dict[str, str]] = codes_of("danfoss_ulx")
    for name in (
        "hardware_type_ac",
        "hardware_type_dc1",
        "hardware_type_dc2",
        "hardware_type_dc3",
    ):
        assert tables[f"{name}_codes"] == expected, name
    out: dict[str, int | float | str] = decode(
        "danfoss_ulx",
        {0x041E14: bytes([3, 0, 0, 0]), 0x011E14: bytes([5, 0, 0, 0])},
    )
    assert out["hardware_type_ac_desc"] == "AC module, 4800 W"
    assert out["hardware_type_dc1_desc"] == "DC module, high voltage"


# --------------------------------------------------------------------------- #
# polling a simulated UniLynx                                                 #
# --------------------------------------------------------------------------- #

SIMULATED_ULX: dict[int, bytes] = {
    0x040A02: bytes([6, 0, 0, 0]),
    0x040102: TOTAL_ENERGY_VALUE,
    0x040104: (12345).to_bytes(4, "little"),
    0x040101: (1500).to_bytes(4, "little"),
    0x041E14: bytes([2, 0, 0, 0]),
    0x043201: (102).to_bytes(4, "little"),
    0x0D3201: (102).to_bytes(4, "little"),
    0x0D0201: (1480).to_bytes(4, "little"),
    0x0D0214: (231).to_bytes(2, "little") + b"\x00\x00",
    0x0D0215: (6500).to_bytes(2, "little") + b"\x00\x00",
    0x0D0216: (5001).to_bytes(2, "little") + b"\x00\x00",
    0x0D0228: (3105).to_bytes(2, "little") + b"\x00\x00",
    0x0D022D: (4200).to_bytes(2, "little") + b"\x00\x00",
    0x0D0A28: bytes([13, 0, 0, 0]),
    0x0D0A29: bytes([4, 0, 0, 0]),
    0x011E14: bytes([4, 0, 0, 0]),
    0x010101: (700).to_bytes(4, "little"),
}


def test_a_full_poll_of_a_simulated_unilynx(monkeypatch: pytest.MonkeyPatch) -> None:
    port: FakePort = FakePort(responder=inverter(SIMULATED_ULX))
    transport: Any = make(monkeypatch, port, protocol_version="danfoss_ulx")
    out: dict[str, Any] = transport.read_data()
    assert out["total_energy"] == approx(120000.0)
    assert out["energy_today"] == approx(12.345)
    assert out["ac_power"] == 1500 and out["grid_power"] == 1480
    assert out["grid_voltage"] == approx(231.0)
    assert out["grid_current"] == approx(6.5)
    assert out["grid_frequency"] == approx(50.01)
    assert out["pv1_voltage"] == approx(310.5)
    assert out["pv1_current"] == approx(4.2)
    assert out["operation_mode_desc"] == "Grid"
    assert out["latest_event_desc"] == "ENS" and out["latest_event_module"] == 4
    assert out["hardware_type_ac_desc"] == "AC module, 3200 W"
    assert out["software_version"] == approx(1.02)
    assert out["software_version_bridge"] == approx(1.02)
    assert (
        out["product_number"] == "A0020000303" and out["serial_number"] == "123400H2106"
    )
    assert "pv2_voltage" not in out, "the simulated inverter has one PV input"
    assert "pv3_voltage" not in out and "dc1_power" not in out, (
        "read-disabled rows are not polled"
    )
    assert "hardware_type_dc1" not in out


def test_a_unilynx_that_has_not_reached_software_1_02_still_reports_its_ac_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    older: dict[int, bytes] = {
        command: value
        for command, value in SIMULATED_ULX.items()
        if (command >> 16) != 13
    }
    transport: Any = make(
        monkeypatch,
        FakePort(responder=inverter(older)),
        protocol_version="danfoss_ulx",
    )
    out: dict[str, Any] = transport.read_data()
    assert out["total_energy"] == approx(120000.0) and out["ac_power"] == 1500
    assert "grid_voltage" not in out and "latest_event" not in out


def test_a_sleeping_unilynx_gives_an_empty_poll_without_warnings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(
        monkeypatch,
        FakePort(responder=inverter({}, asleep=True)),
        protocol_version="danfoss_ulx",
    )
    assert transport.read_data() == {}
    transport._log.warning.assert_not_called()  # pyright: ignore[reportPrivateUsage]


def test_a_full_poll_of_a_simulated_slx(monkeypatch: pytest.MonkeyPatch) -> None:
    simulated: dict[int, bytes] = {
        0x080102: TOTAL_ENERGY_VALUE,
        0x080228: (3105).to_bytes(2, "little") + b"\x00\x00",
        0x080229: (2000).to_bytes(2, "little") + b"\x00\x00",
        0x080246: (4321).to_bytes(4, "little"),
        0x080A02: (62).to_bytes(2, "little") + b"\x00\x00",
        0x084701: (6000).to_bytes(4, "little"),
    }
    port: FakePort = FakePort(responder=inverter(simulated))
    transport: Any = make(monkeypatch, port, protocol_version="danfoss_slx")
    out: dict[str, Any] = transport.read_data()
    assert out["total_energy"] == approx(120000.0)
    assert out["pv1_voltage"] == approx(310.5)
    assert out["grid_power"] == 4321 and out["nominal_power"] == 6000
    assert out["operation_mode_desc"] == "On grid, producing"
    assert "pv2_voltage" not in out, "SLX has no PV input 2 row to poll"


# --------------------------------------------------------------------------- #
# read disabled (RD) rows are never requested                                 #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("protocol", ["danfoss_ulx", "danfoss_slx", "danfoss_tlx"])
def test_read_disabled_rows_are_not_requested_and_the_rest_are(
    monkeypatch: pytest.MonkeyPatch, protocol: str
) -> None:
    port: FakePort = FakePort(responder=inverter({}))
    transport: Any = make(monkeypatch, port, protocol_version=protocol)
    transport.read_data()
    requested: set[str] = {request_name(content_of(frame)) for frame in port.written}
    for row in rows_of(protocol):
        command: int = command_of(row)
        name: str = (
            "node-info" if command == COMMAND_NODE_INFORMATION else f"{command:#08x}"
        )
        assert (name in requested) == (row["writable"] != "RD"), row["variable_name"]


def test_a_read_disabled_row_that_the_inverter_could_answer_is_not_published(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    simulated: dict[int, bytes] = {
        0x080102: TOTAL_ENERGY_VALUE,
        0x08022A: (2000).to_bytes(2, "little") + b"\x00\x00",
    }
    transport: Any = make(
        monkeypatch,
        FakePort(responder=inverter(simulated)),
        protocol_version="danfoss_tlx",
    )
    out: dict[str, Any] = transport.read_data()
    assert out["total_energy"] == approx(120000.0)
    assert "pv3_voltage" not in out
