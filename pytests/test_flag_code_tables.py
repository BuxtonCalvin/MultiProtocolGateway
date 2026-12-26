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

# No published bit table: Growatt V1.24 gives none for these addresses, and Sungrow reserves every bit of bms_fault_2.
NO_TABLE: set[str] = {"fault_bitcode", "warning_bit_h", "bms_fault_2"}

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

    assert values == {"inverter_alarm": "Meter Communication Alarm", "inverter_alarm_desc": "Meter Communication Alarm"}
