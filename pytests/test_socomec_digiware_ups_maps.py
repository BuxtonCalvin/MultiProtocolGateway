"""Tests for the Socomec Digiware I-31 and U-10/20/30, Multis L40 and UPS (Masterys, NETYS, ITYS) protocols."""

from __future__ import annotations

import csv
import logging
import struct
from pathlib import Path

import pytest

from classes.protocol_settings import Registry_Type, protocol_settings
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "socomec"
NAMES: tuple[str, ...] = (
    "socomec_diris_i31",
    "socomec_diris_u10",
    "socomec_diris_u20",
    "socomec_diris_u30",
    "socomec_masterys",
    "socomec_multis_l20_multis_l40",
    "socomec_netys_pr_netys_rt_itys",
)


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


def _decode(name: str, registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(name)
    return settings.process_registery(registers, settings.get_registry_map(Registry_Type.HOLDING))


def _rows(name: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{name}.holding_registry_map.csv").open(newline="", encoding="utf-8") as handle:
        return [row for row in csv.DictReader(handle) if not row["register"].startswith("#")]


def _u32(address: int, value: int) -> dict[int, int]:
    high, low = struct.unpack(">HH", struct.pack(">I", value))
    return {address: high, address + 1: low}


@pytest.mark.parametrize("name", NAMES)
def test_header_names_and_read_only(name: str) -> None:
    text: str = (PROTOCOL_DIR / f"{name}.holding_registry_map.csv").read_text(encoding="utf-8")
    for key in ("# SOURCES", "# PROTOCOL", "# SCOPE", "# STATIC"):
        assert key in text
    assert "PARTIAL MAP" not in text
    assert "qbs-attribution" not in text
    assert "CC BY" not in text
    rows: list[dict[str, str]] = _rows(name)
    assert {row["writable"] for row in rows} == {"R"}
    names: list[str] = [row["variable_name"] for row in rows]
    assert len(names) == len(set(names))


@pytest.mark.parametrize(
    ("name", "register", "variable"),
    [
        ("socomec_diris_u10", 36867, "network_frequency"),
        ("socomec_diris_u20", 37123, "network_fundamental_phase_1_n_voltage"),
        ("socomec_diris_u30", 36871, "network_frequency"),
        ("socomec_diris_i31", 19841, "load_1_energy_active_import"),
        ("socomec_diris_i31", 23937, "load_3_energy_active_import"),
        ("socomec_multis_l20_multis_l40", 58, "frequency"),
        ("socomec_masterys", 4192, "load_phase_1"),
        ("socomec_netys_pr_netys_rt_itys", 4195, "load_total"),
    ],
)
def test_anchor_addresses(name: str, register: int, variable: str) -> None:
    anchors: dict[str, str] = {row["variable_name"]: row["register"] for row in _rows(name)}
    assert int(anchors[variable].split("_")[0]) == register


def test_digiware_scaling_and_high_word_first() -> None:
    assert _decode("socomec_diris_u10", _u32(36867, 50_010))["network_frequency"] == approx(50.01)
    assert _decode("socomec_diris_u30", {36893: 125})["network_phase_voltage_unbalance"] == approx(1.25)
    values: dict[str, int | float | str] = _decode("socomec_diris_i31", _u32(20506, 70_000) | _u32(19844, 3))
    assert values["load_2_phase_1_current"] == approx(70.0)
    assert values["load_1_energy_active_export"] == 3


def test_multis_scaling_and_signed_power() -> None:
    values: dict[str, int | float | str] = _decode("socomec_multis_l20_multis_l40", _u32(0, 2301) | _u32(20, 0xFFFFFFF6))
    assert values["phase_1_n_voltage"] == approx(230.1)
    assert values["phase_1_active_power"] == approx(-1.0)


def test_ups_serial_bytes_flags_and_scaling() -> None:
    registers: dict[int, int] = {4099: 0x4241, 4100: 0x4443, 4101: 0x4645, 4102: 0x4847, 4103: 0x4A49, 4128: 0x0101, 4211: 500}
    values: dict[str, int | float | str] = _decode("socomec_masterys", registers)
    assert values["serial_number"] == "ABCDEFGHIJ"
    assert values["status_word_1_desc"] == "Mains OK,Standby"
    assert values["output_frequency"] == approx(50.0)


@pytest.mark.parametrize(
    ("name", "startup_variable", "polled_variable"),
    [
        ("socomec_diris_i31", "loads_number", "load_1_frequency"),
        ("socomec_diris_u10", "product_id", "network_frequency"),
        ("socomec_masterys", "serial_number", "counter_1"),
        ("socomec_netys_pr_netys_rt_itys", "nominal_output_voltage", "load_total"),
    ],
)
def test_startup_rows(name: str, startup_variable: str, polled_variable: str) -> None:
    intervals: dict[str, str] = {row["variable_name"]: row["read_interval"] for row in _rows(name)}
    assert intervals[startup_variable] == "startup"
    assert intervals[polled_variable] == ""


def test_netys_addresses_are_a_subset_of_masterys() -> None:
    netys: set[str] = {row["register"] for row in _rows("socomec_netys_pr_netys_rt_itys")}
    assert netys <= {row["register"] for row in _rows("socomec_masterys")}
