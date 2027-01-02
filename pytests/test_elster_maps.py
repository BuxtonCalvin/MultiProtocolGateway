"""Anchor checks for the Elster A110C/A1100 map."""

from classes.protocol_settings import Registry_Type, protocol_settings


def test_anchor_rows() -> None:
    rows = {
        e.register: e
        for e in protocol_settings("elster_a110c_a1100").get_registry_map(
            Registry_Type.INPUT
        )
    }
    assert sorted(rows) == list(range(0, 32, 2))
    assert rows[0].data_type.name == "INT"
    assert rows[16].variable_name == "meter1_import_rate1"
    assert rows[16].data_type.name == "FLOAT32"
    assert rows[22].variable_name == "meter1_export_rate2"


def test_a1140_a1700_powercom3_map() -> None:
    rows = {
        e.register: e
        for e in protocol_settings("elster_a1140_a1700").get_registry_map(
            Registry_Type.INPUT
        )
    }
    assert len(rows) == 88
    assert rows[100].data_type.name == "FLOAT32"
    assert rows[130].variable_name == "frequency"
    assert rows[200].data_type.name == "FLOAT64"
    assert rows[200].unit_mod == 0.001
    assert rows[420].read_at_startup
