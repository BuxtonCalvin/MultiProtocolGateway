# Description: Tests for the Tense TPM 05 map.
# File: test_tense_maps.py

"""
Tests for the Tense TPM 05 map.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "tense"
NAME: str = "tense_tpm_05"
HOLDING: Registry_Type = Registry_Type.HOLDING


def _entries() -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings(NAME)
    return {entry.variable_name: entry for entry in protocol.get_registry_map(HOLDING)}


@pytest.mark.parametrize(
    ("variable", "address"),
    [("ct_ratio", 4000), ("voltage_l1_n", 4002), ("active_import_energy_l1", 4040), ("apparent_energy_total", 4078), ("thdi_3p", 4087), ("il3_harmonic_63", 2382)],
)
def test_anchor_addresses(variable: str, address: int) -> None:
    assert _entries()[variable].register == address


def test_startup_rows_read_only_and_no_attribution() -> None:
    entries: dict[str, registry_map_entry] = _entries()
    assert len(entries) == 98
    assert {name for name, entry in entries.items() if entry.read_at_startup} == {"ct_ratio", "vt_ratio"}
    assert all(entry.write_mode == WriteMode.READ for entry in entries.values())
    text: str = (PROTOCOLS / f"{NAME}.holding_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs" not in text.lower()
    assert "PARTIAL MAP" not in text


@pytest.mark.parametrize(
    ("variable", "raw", "expected"),
    [("voltage_l1_n", 2300, 4600.0), ("current_l1", 1500, 150.0), ("active_power_total", 10, 20000), ("frequency_l1", 5000, 50)],
)
def test_ratio_adjustments(variable: str, raw: int, expected: float) -> None:
    protocol: protocol_settings = protocol_settings(NAME)
    entry: registry_map_entry = _entries()[variable]
    protocol.static_values.update({"ct_ratio": 100, "vt_ratio": 20})
    values: dict[str, int | float | str] = protocol.process_registery({entry.register: raw.to_bytes(2, "big")}, [entry])
    assert values[variable] == pytest.approx(expected)


def test_vt_ratio_scale() -> None:
    protocol: protocol_settings = protocol_settings(NAME)
    entry: registry_map_entry = _entries()["vt_ratio"]
    assert protocol.process_registery({entry.register: (200).to_bytes(2, "big")}, [entry])["vt_ratio"] == 20
