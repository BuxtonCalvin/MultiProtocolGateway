"""Anchor checks for the ENTES EMM and EPM-07 maps."""

from pathlib import Path

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)


def _rows(protocol: str) -> dict[int, registry_map_entry]:
    return {
        e.register: e
        for e in protocol_settings(protocol).get_registry_map(Registry_Type.HOLDING)
    }


def _text(brand: str, protocol: str) -> str:
    folder: Path = Path(__file__).resolve().parent.parent / "protocols" / brand
    return (folder / f"{protocol}.holding_registry_map.csv").read_text(encoding="utf-8")


def test_emm_map() -> None:
    rows = _rows("entes_emm")
    assert rows[14].unit_mod == 0.001
    assert rows[24].variable_name == "frequency"
    assert rows[802].data_type.name == "UINT"
    assert rows[16388].read_at_startup
    assert rows[60418].read_at_startup
    text: str = _text("entes", "entes_emm")
    assert "qbs-attribution" not in text
    assert "PARTIAL MAP" not in text


def test_epm_07_map() -> None:
    rows = _rows("entes_epm_07")
    assert rows[0].unit_mod == 0.1
    assert rows[86].data_type.name == "UINT64"
    assert rows[118].variable_name == "min_voltage_l1"
    assert rows[152].write_mode.name == "READDISABLED"
    assert "qbs-attribution:entes_epm_07" in _text("entes", "entes_epm_07")
