"""Anchor checks for the Electropribor Shch02/72/96/120 map."""

from classes.protocol_settings import Registry_Type, protocol_settings

NAME = "electropribor_shch_02_72_96_120"


def test_anchor_rows() -> None:
    settings = protocol_settings(NAME)
    rows = {e.register: e for e in settings.get_registry_map(Registry_Type.INPUT)}
    assert len(rows) == 20
    assert rows[0].variable_name == "result"
    assert rows[4].data_type.name == "SHORT"
    assert rows[11].variable_name == "result_divisor"
    assert rows[256].variable_name == "firmware_version"
    coils = settings.get_registry_map(Registry_Type.COIL)
    assert {e.register for e in coils} == {0, 1}


def test_word_order_scaling_and_startup() -> None:
    settings = protocol_settings(NAME)
    rows = settings.get_registry_map(Registry_Type.INPUT)
    adjustments = {e.register: str(e.adjustments) for e in rows}
    assert "CDAB" in adjustments[0]
    assert "ABCD" in adjustments[2]
    assert "result_divisor" in adjustments[4]
    startup = {e.register for e in rows if e.read_at_startup}
    assert startup == {11, 256}
