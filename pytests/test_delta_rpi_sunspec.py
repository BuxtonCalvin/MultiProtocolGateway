# Description: Tests for the delta_rpi_sunspec protocol: SunSpec discovery over a Delta-style model chain on RS485.
# File: test_delta_rpi_sunspec.py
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
Delta RPI inverters can run SunSpec over Modbus RTU instead of their own protocol.  The SunSpec Alliance certifies the
RPI M30A, M50A, H7U and H10U for models 1, 103, 120, 121, 122, 123, 127 and 160.  The protocol file is made entirely of
template rows, so the model chain the provider discovers on connect decides every address.

These tests build a Delta-style register image (the certified models with three MPPT modules and real values in them),
run the repo's own discovery against it at three base addresses, and decode what the map then reads.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

import pytest
from conftest import approx
from discovery_helpers import (
    FakeReader,
    chain_image,
    discover_and_apply,
    holding,
    load,
)

from classes.discovery.startup import startup_entries
from classes.protocol_settings import Registry_Type, protocol_settings

PROTOCOLS: Path = Path(__file__).resolve().parent.parent / "protocols" / "delta"
NAME: str = "delta_rpi_sunspec"
MODULES: int = 3
CHAIN: list[tuple[int, int]] = [
    (1, 66),
    (103, 50),
    (120, 26),
    (121, 30),
    (122, 44),
    (123, 24),
    (127, 10),
    (160, 8 + 20 * MODULES),
]


def headers(base: int) -> dict[int, int]:
    """model id -> address of its header in the chain."""
    address: int = base + 2
    found: dict[int, int] = {}
    for model_id, length in CHAIN:
        found[model_id] = address
        address += 2 + length
    return found


def text(value: str, registers: int) -> dict[int, int]:
    raw: bytes = value.encode("ascii").ljust(registers * 2, b"\x00")
    return {
        index: (raw[2 * index] << 8) | raw[2 * index + 1] for index in range(registers)
    }


def device(base: int = 40000, modules: int = MODULES) -> dict[int, int]:
    """A Delta-style SunSpec device: the certified chain with plausible values at the standard offsets."""
    chain: list[tuple[int, int]] = [
        (m, 8 + 20 * modules if m == 160 else n) for m, n in CHAIN
    ]
    words: dict[int, int] = chain_image(chain, base=base)
    at: dict[int, int] = {}
    address: int = base + 2
    for model_id, length in chain:
        at[model_id] = address
        address += 2 + length

    def put(model: int, offset: int, *values: int) -> None:
        for index, value in enumerate(values):
            words[at[model] + offset + index] = value & 0xFFFF

    for offset, value in (
        (2, "Delta Electronics"),
        (18, "RPI M50A"),
        (34, "Opt"),
        (42, "1.2.3"),
        (50, "SN0001234"),
    ):
        for index, word in text(value, 16 if offset in (2, 18, 50) else 8).items():
            words[at[1] + offset + index] = word
    put(1, 66, 1)
    # model 103: current -2, voltage -1, power 0, frequency -2, apparent 0, reactive 0, power factor -1, energy 0, temperature -1
    put(
        103,
        2,
        1234,
        412,
        413,
        409,
        0xFFFE,
        4001,
        4002,
        4003,
        2305,
        2306,
        2304,
        0xFFFF,
        8500,
        0,
        5001,
        0xFFFE,
        8700,
        0,
        0xFFFF - 499,
        0,
        980,
        0xFFFF,
    )
    put(
        103, 24, 0x0001, 0xE240, 0
    )  # energy 123456 Wh, high word first, then its scale factor
    put(103, 34, 455)
    put(103, 37, 0xFFFF)  # temperature scale factor -1
    put(103, 38, 4, 7, 0x0000, 0x0010)  # state MPPT, vendor state 7, event flags: bit 4
    put(120, 2, 4, 50000, 0, 50000, 0)
    put(120, 12, 725, 0xFFFF)
    put(121, 2, 50000)
    put(121, 20, 5000)
    put(121, 22, 0)
    put(121, 31, 0xFFFE)
    put(122, 2, 0b0111, 0, 0b0001)
    put(123, 4, 1, 1000, 0, 0, 0, 0)
    put(123, 23, 0xFFFF, 0, 0)
    put(160, 2, 0xFFFE, 0xFFFF, 0, 0)  # current -2, voltage -1, power 0, energy 0
    put(160, 8, modules)
    for k in range(modules):
        module: int = 10 + 20 * k
        for index, word in text(f"String {k + 1}", 8).items():
            words[at[160] + module + 1 + index] = word
        put(160, module + 9, 512 + k, 6100 + k, 3120 + k, 0x0000, 1000 * (k + 1))
        put(160, module + 17, 4)
    return words


def discovered(base: int = 40000, modules: int = MODULES) -> protocol_settings:
    proto: protocol_settings = load(NAME)
    assert discover_and_apply(proto, FakeReader(device(base, modules))) in (True, False)
    return proto


def decode(
    proto: protocol_settings, words: dict[int, int]
) -> dict[str, int | float | str]:
    logging.disable(logging.CRITICAL)
    try:
        return proto.process_registery(
            words, proto.get_registry_map(Registry_Type.HOLDING)
        )
    finally:
        logging.disable(logging.NOTSET)


def csv_rows() -> list[dict[str, str]]:
    with (PROTOCOLS / f"{NAME}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


# --------------------------------------------------------------------------- #
# the protocol file                                                           #
# --------------------------------------------------------------------------- #


def test_the_protocol_is_sunspec_discovery_over_modbus_rtu_at_the_delta_baud_rate() -> (
    None
):
    settings: dict[str, object] = json.loads(
        (PROTOCOLS / f"{NAME}.json").read_text(encoding="utf-8")
    )
    assert settings["transport"] == "modbus_rtu" and settings["baud"] == 19200
    assert settings["discovery"] == "sunspec"
    assert "sunspec_base_address" not in settings, (
        "Delta's base is not documented, so the provider probes 40000, 0 and 50000"
    )


def test_every_row_is_a_template_row_so_no_address_is_fixed() -> None:
    rows: list[dict[str, str]] = csv_rows()
    assert all(row["register"].startswith("[") for row in rows)
    assert len({row["variable_name"] for row in rows}) == len(rows) and len(
        {row["documented_name"] for row in rows}
    ) == len(rows)
    assert {row["writable"] for row in rows} <= {"R", "RD"}, (
        "nothing in this protocol writes to the inverter"
    )


def test_the_defaults_describe_a_consistent_chain() -> None:
    defaults: dict[str, int] = json.loads(
        (PROTOCOLS / f"{NAME}.json").read_text(encoding="utf-8")
    )["discovery_defaults"]
    assert defaults["model_1_1_base"] + 2 + 66 == defaults["inverter_1_base"]
    assert defaults["inverter_1_base"] + 2 + 50 == defaults["model_120_1_base"]
    assert defaults["model_120_1_base"] + 2 + 26 == defaults["model_121_1_base"]
    assert defaults["model_121_1_base"] + 2 + 30 == defaults["model_122_1_base"]
    assert defaults["model_122_1_base"] + 2 + 44 == defaults["model_123_1_base"]
    assert (
        defaults["model_123_1_base"] + 2 + 24 + 2 + 10 == defaults["model_160_1_base"]
    ), "model 127 sits between 123 and 160"
    assert all(
        defaults[f"mppt_{k}_base"] == defaults["model_160_1_base"] + 10 + 20 * (k - 1)
        for k in range(1, 13)
    )


def test_the_map_loads_without_a_device() -> None:
    assert load(NAME).get_registry_map(Registry_Type.HOLDING)


# --------------------------------------------------------------------------- #
# discovery against a Delta-style chain                                       #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("base", [40000, 0, 50000], ids=["40000", "0", "50000"])
def test_discovery_finds_the_chain_at_any_base_address(base: int) -> None:
    proto: protocol_settings = discovered(base)
    at: dict[int, int] = headers(base)
    rows: dict[str, object] = dict(holding(proto))
    assert holding(proto)["ac_power"].register == at[103] + 14
    assert holding(proto)["manufacturer"].register == at[1] + 2
    assert holding(proto)["max_power_setting"].register == at[121] + 2
    assert holding(proto)["mppt_1_dc_current"].register == at[160] + 10 + 9
    assert rows


def test_modules_the_inverter_lacks_are_removed() -> None:
    names: set[str] = set(holding(discovered(modules=3)))
    assert {"mppt_1_dc_current", "mppt_2_dc_current", "mppt_3_dc_current"} <= names
    assert not any(
        name.startswith(f"mppt_{k}_") for name in names for k in range(4, 13)
    )
    assert "mppt_count" in names
    one: set[str] = set(holding(discovered(modules=1)))
    assert "mppt_1_dc_power" in one and "mppt_2_dc_power" not in one


def test_a_model_the_inverter_does_not_report_removes_its_rows() -> None:
    chain: list[tuple[int, int]] = [(m, n) for m, n in CHAIN if m not in (120, 121)]
    proto: protocol_settings = load(NAME)
    assert discover_and_apply(proto, FakeReader(chain_image(chain, base=40000)))
    names: set[str] = set(holding(proto))
    assert (
        "ac_power" in names
        and "rated_power" not in names
        and "max_power_setting" not in names
    )


# --------------------------------------------------------------------------- #
# decoding                                                                    #
# --------------------------------------------------------------------------- #


def test_the_inverter_block_decodes_with_the_scale_factors_read_from_the_device() -> (
    None
):
    info: dict[str, int | float | str] = decode(discovered(), device())
    assert info["ac_current_total"] == approx(12.34) and info["ac_current_a"] == approx(
        4.12
    )
    assert info["ac_voltage_ab"] == approx(400.1) and info["ac_voltage_an"] == approx(
        230.5
    )
    assert info["ac_power"] == 8500 and info["ac_frequency"] == approx(50.01)
    assert info["ac_apparent_power"] == 8700 and info["ac_reactive_power"] == -500
    assert info["ac_power_factor"] == approx(98.0)
    assert info["ac_energy_total"] == 123456 and info["inverter_temperature"] == approx(
        45.5
    )
    assert info["operating_state"] == 4 and info["operating_state_desc"] == "MPPT"
    assert info["vendor_state"] == 7


def test_the_event_bits_decode_to_their_sunspec_names() -> None:
    info: dict[str, int | float | str] = decode(discovered(), device())
    assert info["alarm_1_desc"] == "Grid disconnect"


def test_identity_nameplate_and_settings_decode() -> None:
    info: dict[str, int | float | str] = decode(discovered(), device())
    assert (
        info["manufacturer"] == "Delta Electronics"
        and info["model_string"] == "RPI M50A"
        and info["serial_number"] == "SN0001234"
    )
    assert info["device_address"] == 1
    assert (
        info["nameplate_der_type_desc"] == "PV"
        and info["rated_power"] == 50000
        and info["rated_current"] == approx(72.5)
    )
    assert info["max_power_setting"] == 50000 and info[
        "nominal_frequency_setting"
    ] == approx(50.0)


def test_status_and_controls_decode_read_only() -> None:
    info: dict[str, int | float | str] = decode(discovered(), device())
    assert (
        info["pv_connection_desc"] == "Connected,Available,Operating"
        and info["ecp_connection_desc"] == "Connected"
    )
    assert (
        info["connect_control_desc"] == "Connect"
        and info["power_limit_percent"] == approx(100.0)
        and info["power_limit_enabled_desc"] == "Disabled"
    )


def test_each_mppt_module_decodes_with_its_own_numbers() -> None:
    info: dict[str, int | float | str] = decode(discovered(), device())
    assert info["mppt_count"] == MODULES
    for k in range(1, MODULES + 1):
        assert info[f"mppt_{k}_name"] == f"String {k}"
        assert info[f"mppt_{k}_dc_current"] == approx((512 + k - 1) / 100)
        assert info[f"mppt_{k}_dc_voltage"] == approx((6100 + k - 1) / 10)
        assert info[f"mppt_{k}_dc_power"] == 3120 + k - 1
        assert info[f"mppt_{k}_dc_energy"] == 1000 * k
        assert info[f"mppt_{k}_state_desc"] == "MPPT"


def test_decoding_is_the_same_at_another_base_address() -> None:
    info: dict[str, int | float | str] = decode(discovered(0), device(0))
    assert (
        info["ac_power"] == 8500
        and info["manufacturer"] == "Delta Electronics"
        and info["mppt_2_dc_power"] == 3121
    )


# --------------------------------------------------------------------------- #
# static rows and optional points                                             #
# --------------------------------------------------------------------------- #


def test_the_static_blocks_are_read_once_through_the_startup_read() -> None:
    proto: protocol_settings = discovered()
    names: set[str] = {
        entry.variable_name for entry in startup_entries(proto, Registry_Type.HOLDING)
    }
    assert {
        "manufacturer",
        "model_string",
        "serial_number",
        "version",
        "device_address",
        "rated_power",
        "max_power_setting",
        "mppt_count",
        "mppt_1_name",
    } <= names
    assert (
        not {
            "ac_power",
            "ac_energy_total",
            "operating_state",
            "mppt_1_dc_power",
            "alarm_1",
        }
        & names
    ), "live values are polled every cycle"


def test_optional_points_are_read_disabled_and_not_polled() -> None:
    disabled: set[str] = {
        row["variable_name"] for row in csv_rows() if row["writable"] == "RD"
    }
    assert {
        "dc_current",
        "dc_voltage",
        "dc_power",
        "cabinet_temperature",
        "temp_other_1",
        "alarm_2",
        "vendor_alarm_3",
        "storage_connection",
    } <= disabled
    assert "ac_power" not in disabled and "mppt_1_dc_current" not in disabled
