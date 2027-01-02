"""Anchor checks for the Enerdis Enerium maps."""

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


def test_enerium_100_200_manual_map() -> None:
    rows = _rows("enerdis_enerium_100_200")
    assert rows[1280].unit_mod == 0.01
    assert rows[1294].unit_mod == 0.0001
    assert rows[2566].data_type.name == "UINT"
    assert rows[2568].unit == "MWh"
    assert rows[26628].read_at_startup
    text: str = _text("enerdis", "enerdis_enerium_100_200")
    assert "qbs-attribution" not in text
    assert "PARTIAL MAP" not in text


def test_enerium_mixed_maps_keep_preview_rows_disabled() -> None:
    for protocol, preview_register in (
        ("enerdis_enerium_30", 2013),
        ("enerdis_enerium_50_150", 2454),
        ("enerdis_enerium_power_monitor_100_200_300", 2454),
    ):
        assert _rows(protocol)[preview_register].write_mode.name == "READDISABLED"
        assert f"qbs-attribution:{protocol}" in _text("enerdis", protocol)


def test_enerium_model_differences() -> None:
    assert _rows("enerdis_enerium_30")[1348].variable_name == "frequency"
    assert _rows("enerdis_enerium_50_150")[1326].unit_mod == 0.0001
    assert _rows("enerdis_enerium_power_monitor_100_200_300")[27798].read_at_startup
