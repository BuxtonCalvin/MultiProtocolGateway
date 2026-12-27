"""Flag registers of the Growatt, Huawei, Siemens and Sungrow maps must decode to names."""

import pytest
from discovery_helpers import load

from classes.protocol_settings import (
    Data_Type,
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

FLAG_TYPES: tuple[Data_Type, ...] = (Data_Type.BIT8_FLAGS, Data_Type.BIT16_FLAGS, Data_Type.BIT32_FLAGS)

# Sungrow reserves every bit of bms_fault_2.
NO_TABLE: set[str] = {"bms_fault_2"}

PROTOCOLS: list[str] = [
    "growatt_2020_v1.24",
    "growatt_mid_series",
    "growatt_min_series",
    "growatt_mod_series",
    "growatt_spa_series",
    "growatt_sph_series",
    "growatt_v0.14",
    "growatt_wit_series",
    "huawei_sun2000",
    "siemens_pac2200",
    "siemens_pac3200",
    "siemens_pac3220",
    "siemens_pac4200",
    "sungrow_hybrid",
]


@pytest.mark.parametrize("name", PROTOCOLS)
def test_every_flag_row_has_a_code_table(name: str) -> None:
    proto: protocol_settings = load(name)
    missing: set[str] = {
        entry.variable_name
        for rows in proto.registry_map.values()
        for entry in rows
        if entry.data_type in FLAG_TYPES and not proto.get_entry_code_dict(entry)
    }
    assert missing <= NO_TABLE


def test_sungrow_flag_words_are_read_low_word_first() -> None:
    proto: protocol_settings = load("sungrow_hybrid")
    rows: list[registry_map_entry] = [
        row for row in proto.get_registry_map(Registry_Type.INPUT) if row.variable_name.startswith("inverter_alarm")
    ]

    # 0x4000 in the second (high) word is bit 30
    values: dict[str, int | float | str] = proto.process_registery({rows[0].register: b"\x00\x00\x40\x00"}, rows)

    assert values == {"inverter_alarm": str(1 << 30), "inverter_alarm_desc": "Meter Communication Alarm"}


@pytest.mark.parametrize(
    ("value", "bits", "expected"),
    [("16", 8, 16), (16, 8, 16), (16.0, 8, 16), ("00001000", 8, 16), ("0", 16, 0), ("255", 8, 255),
     ("256", 8, None), ("-1", 8, None), ("1.5", 8, None), ("Grid disconnected", 32, None)],
)
def test_parse_flag_value(value: int | float | str, bits: int, expected: int | None) -> None:
    assert protocol_settings.parse_flag_value(value, bits) == expected


def test_a_published_flag_number_passes_validation() -> None:
    proto: protocol_settings = load("sungrow_hybrid")
    row: registry_map_entry = next(
        row for row in proto.get_registry_map(Registry_Type.INPUT) if row.variable_name == "inverter_alarm"
    )

    assert proto.validate_registry_entry(row, str(1 << 30)) == 1
    assert proto.validate_registry_entry(row, str(1 << 32)) == 0


@pytest.mark.parametrize("name", ["growatt_2020_v1.24", "growatt_mid_series", "growatt_sph_series", "growatt_wit_series"])
def test_growatt_fault_bitcode_is_read_from_registers_106_and_107(name: str) -> None:
    proto: protocol_settings = load(name)
    rows: list[registry_map_entry] = [
        row for row in proto.get_registry_map(Registry_Type.INPUT) if row.variable_name.startswith("fault_bitcode")
    ]

    values: dict[str, int | float | str] = proto.process_registery({106: 0x0100, 107: 0x0002}, rows)

    assert values == {"fault_bitcode": str(0x01000002), "fault_bitcode_desc": "Communication error,No Utility"}


@pytest.mark.parametrize("name", ["sungrow_hybrid", "sungrow_sg"])
def test_sungrow_uses_wire_addresses_and_low_word_first(name: str) -> None:
    proto: protocol_settings = load(name)
    rows: list[registry_map_entry] = proto.get_registry_map(Registry_Type.INPUT)
    by_name: dict[str, registry_map_entry] = {row.variable_name: row for row in rows}

    # Sungrow's document numbers, less one
    assert by_name["device_type_code"].register == 4999
    assert by_name["total_dc_power"].register == 5016

    values: dict[str, int | float | str] = proto.process_registery({5016: 0x86A0, 5017: 0x0001}, [by_name["total_dc_power"]])
    assert values["total_dc_power"] == 100000


@pytest.mark.parametrize("variable", ["battery_current", "battery_power"])
def test_sungrow_battery_values_are_signed(variable: str) -> None:
    proto: protocol_settings = load("sungrow_hybrid")
    row: registry_map_entry = next(
        row for row in proto.get_registry_map(Registry_Type.INPUT) if row.variable_name == variable
    )

    assert row.data_type == Data_Type.SHORT
