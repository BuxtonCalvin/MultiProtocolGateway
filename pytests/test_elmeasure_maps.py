"""Anchor checks for the Elmeasure maps."""

import pytest

from classes.protocol_settings import Registry_Type, protocol_settings


@pytest.mark.parametrize(
    ("name", "count", "anchor", "variable"),
    [
        ("elmeasure_basic", 19, 132, "vll_average"),
        ("elmeasure_energy_process_monitor", 39, 214, "status_di_1"),
        ("elmeasure_little_genius_plus", 30, 214, "rpm"),
        ("elmeasure_mps8000_mpu5110", 50, 238, "current_r_phase_angle"),
        ("elmeasure_prepaid_1p_prepaid_3p", 27, 166, "energy_dg"),
    ],
)
def test_anchor_rows(name: str, count: int, anchor: int, variable: str) -> None:
    rows = {
        e.register: e
        for e in protocol_settings(name).get_registry_map(Registry_Type.HOLDING)
    }
    assert len(rows) == count
    assert rows[anchor].variable_name == variable
    assert rows[148].data_type.name == "FLOAT32"
