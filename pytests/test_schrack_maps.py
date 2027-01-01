# Description: Tests for the Schrack NA96 map.
# File: test_schrack_maps.py

"""
Tests for the Schrack NA96 map.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest

from classes.protocol_settings import (
    DataAdjustments,
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "schrack"


def _load() -> tuple[protocol_settings, dict[str, registry_map_entry]]:
    protocol: protocol_settings = protocol_settings("schrack_na96")
    return protocol, {
        entry.variable_name: entry
        for entry in protocol.get_registry_map(Registry_Type.HOLDING)
    }


def _adjust(name: str, raw: int, context: dict[str, int | float | str]) -> float:
    _, entries = _load()
    settings: dict[str, Any] = json.loads(
        (PROTOCOLS / "schrack_na96.json").read_text(encoding="utf-8")
    )
    engine: DataAdjustments = DataAdjustments(
        logging.getLogger(__name__), context_variables=settings["context_variables"]
    )
    view: dict[str, int | float | str] = dict(context)
    view.update(engine.evaluate_context_variables(context))
    return float(engine.apply_adjustments(raw, entries[name], "context", view))


def test_anchors_and_startup() -> None:
    _, entries = _load()
    assert entries["voltage_l1_n"].register == 0x1000
    assert entries["active_power_total"].register == 0x1014
    assert entries["frequency"].register == 0x1026
    assert entries["power_factor_total"].register == 0x1024
    assert entries["current_transformer_ratio"].register == 0x1200
    assert {name for name, entry in entries.items() if entry.read_at_startup} == {
        "current_transformer_ratio",
        "voltage_transformer_ratio",
        "device_configuration",
        "device_identifier",
    }
    assert entries["voltage_l1_n"].unit_mod == 0.001
    assert entries["voltage_transformer_ratio"].unit_mod == 0.1


@pytest.mark.parametrize(
    ("ct", "vt", "expected"),
    [(100, 1.0, 12.34), (4999, 1.0, 12.34), (5000, 1.0, 1234.0), (600, 100.0, 1234.0)],
)
def test_power_scale_and_sign(ct: int, vt: float, expected: float) -> None:
    context: dict[str, int | float | str] = {
        "current_transformer_ratio": ct,
        "voltage_transformer_ratio": vt,
        "active_power_sign": 0,
    }
    assert _adjust("active_power_total", 1234, context) == pytest.approx(expected)
    context["active_power_sign"] = 1
    assert _adjust("active_power_total", 1234, context) == pytest.approx(-expected)


@pytest.mark.parametrize(
    ("ratio", "kwh_per_count"),
    [(1, 0.01), (10, 0.1), (100, 1.0), (1000, 10.0), (10000, 100.0), (200000, 100.0)],
)
def test_energy_scale(ratio: int, kwh_per_count: float) -> None:
    context: dict[str, int | float | str] = {
        "current_transformer_ratio": ratio,
        "voltage_transformer_ratio": 1,
    }
    value: float = _adjust("positive_active_energy", 1000, context)
    assert value == pytest.approx(1000 * kwh_per_count)


def test_no_attribution_left() -> None:
    for path in PROTOCOLS.iterdir():
        text: str = path.read_text(encoding="utf-8")
        assert "qbs-attribution" not in text
        assert "PARTIAL MAP" not in text
