"""Anchor checks for the Mitsubishi register maps."""

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)


def test_mitsubishi_9900a_anchors_scaling_startup_and_codes() -> None:
    protocol: protocol_settings = protocol_settings("mitsubishi_9900a")
    entries: dict[str, registry_map_entry] = {
        entry.variable_name: entry
        for entry in protocol.get_registry_map(Registry_Type.HOLDING)
    }
    assert entries["bypass_frequency"].register == 1105
    assert entries["bypass_frequency"].unit_mod == 0.1
    assert entries["battery_capacity_remaining"].unit_mod == 0.01
    assert entries["module_kva"].read_at_startup
    assert entries["alarm_register_10"].register == 2035
    codes: dict[str, str] = protocol.get_entry_code_dict(entries["alarm_register_1"])
    assert len(codes) == 103
    assert codes["1"].startswith("UF001")
