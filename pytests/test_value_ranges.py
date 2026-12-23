"""CSV ``values`` ranges, readings and commands all use published units; only the device sees raw."""

import logging
import math
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from classes.protocol_settings import (
    Data_Type,
    DataAdjustments,
    NotReversibleError,
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)
from classes.transports.modbus_base import TransportWriteMode, modbus_base
from pytests.test_protocol_settings import make_entry, make_protocol

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols"


@pytest.mark.parametrize(("value", "ok"), [(40, 1), ("52.0", 1), (46.5, 1), (39.9, 0), (400, 0)])
def test_published_values_are_checked_against_the_published_range(value: float | str, ok: int) -> None:
    """A 0.1 V row with range 40-52 accepts 40.0 V to 52.0 V."""
    proto: protocol_settings = make_protocol()
    volts: registry_map_entry = make_entry(value_min=40, value_max=52, unit_mod=0.1)
    assert proto.validate_registry_entry(volts, value) == ok


def test_offset_is_reversed() -> None:
    """raw - 50 = degrees C, so 65 C is raw 115."""
    proto: protocol_settings = make_protocol()
    temp: registry_map_entry = make_entry(adjustments={"Offset": -50})
    assert proto.encode_for_write(temp, 65, check_range=False) == 115


@pytest.mark.parametrize("name", ["High_Low", "Context"])
def test_irreversible_rows_are_refused(name: str) -> None:
    """A write must never guess at the inverse of a formula."""
    with pytest.raises(NotReversibleError):
        DataAdjustments.encode_value(make_entry(adjustments={name: "x/1000"}), 1)


def test_every_writable_row_round_trips() -> None:
    """Decoding a raw value and encoding it again must give the same raw value, in every map."""
    failures: list[str] = []
    for descriptor in PROTOCOLS.rglob("*.json"):
        proto: protocol_settings = protocol_settings(descriptor.stem)
        for entries in proto.registry_map.values():
            for entry in entries:
                if entry.write_mode not in (WriteMode.WRITE, WriteMode.WRITEONLY) or proto.get_entry_code_dict(entry):
                    continue
                if entry.data_type in (Data_Type.ASCII, Data_Type.STRING, Data_Type.STRING16, Data_Type.STRING32):
                    continue
                low: int = int(max(entry.value_min, -(2 ** 31)))
                high: int = int(min(entry.value_max, 2 ** 31))
                for raw in (low, (low + high) // 2, high):
                    decoded: int | float | str = DataAdjustments(logging.getLogger(__name__)).apply_adjustments(raw, entry, "post_decode")
                    encoded: float = DataAdjustments.encode_value(entry, decoded)
                    if not math.isclose(encoded, raw, abs_tol=1e-6):
                        failures.append(f"{descriptor.stem}.{entry.variable_name}: {raw} -> {decoded} -> {encoded}")
    assert not failures


def test_modbus_write_reverses_offset_and_unit_mod() -> None:
    """A published 65 with raw = (65 + 50) / 1 must reach the device as 115."""
    transport: modbus_base = modbus_base.__new__(modbus_base)
    proto: protocol_settings = make_protocol()
    entry: registry_map_entry = make_entry(adjustments={"Offset": -50}, data_type=Data_Type.SHORT, value_min=0, value_max=100)
    written: list[list[int]] = []

    def capture(_register: int, values: list[int], **_kwargs: object) -> None:
        written.append(values)

    with (
        patch.object(modbus_base, "read_modbus_registers", return_value={0: 100}),
        patch.object(modbus_base, "write_registers", side_effect=capture),
        patch.object(proto, "process_registery", return_value={"voltage": 50}),
    ):
        transport.protocolSettings = proto
        transport.write_mode = TransportWriteMode.WRITE
        transport._log = MagicMock()  # pyright: ignore[reportPrivateUsage]
        transport.transport_name = "test"
        transport.write_variable(entry, 65, Registry_Type.HOLDING)
    assert written == [[115]]
