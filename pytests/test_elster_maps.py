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
