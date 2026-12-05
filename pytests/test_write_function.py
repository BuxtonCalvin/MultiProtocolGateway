# Description: The write_function protocol option switches single-register writes between function 16 and function 6.
# File: test_write_function.py
#
# Copyright 2026 Kevin Burke
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://apache.org
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
MPG writes holding registers with Modbus function 16 (Write Multiple Registers), even when only one register changes.
A few devices accept only function 6 (Write Single Register), which is what their own dongles send.  The protocol JSON
option ``write_function`` set to ``6`` makes MPG use function 6 whenever a write is exactly one register.  A value that
spans several registers can only be written with function 16, so it still uses it.  Any other value is reported once and
ignored.
"""

# These tests deliberately exercise the transport's private write helpers.
# pyright: strict, reportPrivateUsage=false

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from threading import RLock
from unittest.mock import MagicMock

import pytest

from classes.protocol_settings import (
    WRITE_FUNCTION_MULTIPLE,
    WRITE_FUNCTION_SINGLE,
    protocol_settings,
)
from classes.transports import modbus_base as modbus_base_module

HEADER: list[str] = [
    "register",
    "variable_name",
    "documented_name",
    "unit",
    "data_type",
    "values",
    "read_interval",
    "writable",
    "adjustments",
    "note",
    "ha_device_class",
    "ha_state_class",
    "ha_entity_category",
]
ROWS: list[list[str]] = [
    ["100", "setpoint", "Setpoint", "", "USHORT", "", "", "RW", "", "", "", "", ""],
    ["200", "counter", "Counter", "", "UINT", "", "", "RW", "", "", "", "", ""],
]
PROTOCOLS_DIR: Path = Path(__file__).resolve().parents[1] / "protocols"


def _protocol(tmp_path: Path, **settings: object) -> protocol_settings:
    with (tmp_path / "probe.holding_registry_map.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        writer.writerows(ROWS)
    base: dict[str, object] = {"transport": "modbus_rtu", "batch_size": 40}
    base.update(settings)
    (tmp_path / "probe.json").write_text(json.dumps(base), encoding="utf-8")
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings("probe", settings_dir=str(tmp_path))
    finally:
        logging.disable(logging.NOTSET)


def _response(*, error: bool = False) -> MagicMock:
    response = MagicMock()
    response.isError.return_value = error
    response.function_code = 6
    return response


def _device_id(device_id: int | None = None) -> int:
    return 5


def _transport(
    protocol: protocol_settings, monkeypatch: pytest.MonkeyPatch
) -> tuple[modbus_base_module.modbus_base, MagicMock, MagicMock]:
    """Return the transport, its mocked pymodbus client and its mocked logger."""
    client = MagicMock()
    client.write_register.return_value = _response()
    client.write_registers.return_value = _response()
    log = MagicMock()
    base = modbus_base_module.modbus_base.__new__(modbus_base_module.modbus_base)
    base.client = client
    base.transport_name = "transport.test"
    base.write_enabled = True
    base._log = log
    base.protocolSettings = protocol
    lock = RLock()
    monkeypatch.setattr(base, "_get_port_lock", lambda: lock)
    monkeypatch.setattr(base, "_get_device_id", _device_id)
    return base, client, log


def test_the_default_is_function_16(tmp_path: Path) -> None:
    assert _protocol(tmp_path).write_function == WRITE_FUNCTION_MULTIPLE == 16


@pytest.mark.parametrize(
    ("value", "expected"),
    [(6, 6), ("6", 6), (" 6 ", 6), (16, 16), ("16", 16), ("", 16)],
)
def test_accepted_values(tmp_path: Path, value: object, expected: int) -> None:
    assert _protocol(tmp_path, write_function=value).write_function == expected


@pytest.mark.parametrize("value", [7, "abc", True, 0, 3.5, "0x10"])
def test_invalid_values_fall_back_to_function_16_with_one_warning(
    tmp_path: Path, value: object, caplog: pytest.LogCaptureFixture
) -> None:
    protocol: protocol_settings = _protocol(tmp_path, write_function=value)
    with caplog.at_level(logging.WARNING):
        assert protocol.write_function == WRITE_FUNCTION_MULTIPLE
        assert protocol.write_function == WRITE_FUNCTION_MULTIPLE
    warnings = [r for r in caplog.records if "write_function" in r.getMessage()]
    assert len(warnings) == 1, "an invalid value is reported once, not on every write"
    assert "6" in warnings[0].getMessage()
    assert "16" in warnings[0].getMessage()


def test_default_protocol_writes_one_register_with_function_16(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, client, _ = _transport(_protocol(tmp_path), monkeypatch)
    assert base.write_registers(100, [7], variable_name="setpoint") is True
    client.write_registers.assert_called_once_with(100, [7], device_id=5)
    client.write_register.assert_not_called()


def test_function_6_writes_one_register_with_write_register(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, client, log = _transport(_protocol(tmp_path, write_function=6), monkeypatch)
    assert base.write_registers(100, [7], variable_name="setpoint") is True
    client.write_register.assert_called_once_with(100, 7, device_id=5)
    client.write_registers.assert_not_called()
    confirmation: str = str(log.info.call_args.args[0])
    assert (
        "write_register to register 100 ('setpoint') confirmed by device"
        in confirmation
    )


def test_a_multi_register_value_still_uses_function_16(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, client, log = _transport(_protocol(tmp_path, write_function=6), monkeypatch)
    assert base.write_registers(200, [1, 2], variable_name="counter") is True
    client.write_registers.assert_called_once_with(200, [1, 2], device_id=5)
    client.write_register.assert_not_called()
    assert "function 16" in log.debug.call_args.args[0]


def test_explicit_function_16_behaves_like_the_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, client, _ = _transport(_protocol(tmp_path, write_function=16), monkeypatch)
    assert base.write_registers(100, [7]) is True
    client.write_registers.assert_called_once_with(100, [7], device_id=5)
    client.write_register.assert_not_called()


def test_a_rejected_function_6_write_is_reported_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, client, log = _transport(_protocol(tmp_path, write_function=6), monkeypatch)
    client.write_register.return_value = _response(error=True)
    assert base.write_registers(100, [7], variable_name="setpoint") is False
    message: str = str(log.error.call_args.args[0])
    assert message.startswith("write_register to register 100 ('setpoint') failed")


def test_an_exception_from_function_6_is_logged_and_returns_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, client, log = _transport(_protocol(tmp_path, write_function=6), monkeypatch)
    client.write_register.side_effect = OSError("port closed")
    assert base.write_registers(100, [7]) is False
    assert (
        "write_register to register 100 raised an exception"
        in log.error.call_args.args[0]
    )


def test_writes_stay_disabled_unless_enabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, client, _ = _transport(_protocol(tmp_path, write_function=6), monkeypatch)
    base.write_enabled = False
    assert base.write_registers(100, [7]) is False
    client.write_register.assert_not_called()
    client.write_registers.assert_not_called()


def test_a_protocol_object_without_the_setting_means_function_16() -> None:
    assert modbus_base_module._write_function(object()) == WRITE_FUNCTION_MULTIPLE
    assert modbus_base_module._write_function(MagicMock()) == WRITE_FUNCTION_MULTIPLE


def test_the_powmr_family_protocols_write_with_function_6() -> None:
    for name, folder in (
        ("next_power_victor_nm_re", "next_power"),
        ("powmr_hvm", "powmr"),
    ):
        data: dict[str, object] = json.loads(
            (PROTOCOLS_DIR / folder / f"{name}.json").read_text(encoding="utf-8")
        )
        assert data["write_function"] == WRITE_FUNCTION_SINGLE, name
        logging.disable(logging.CRITICAL)
        try:
            assert protocol_settings(name).write_function == 6, name
        finally:
            logging.disable(logging.NOTSET)


def test_protocols_that_need_function_16_keep_the_default() -> None:
    logging.disable(logging.CRITICAL)
    try:
        for name in ("easun_smg_ii", "marstek_venus_c", "mennekes_amtron"):
            assert protocol_settings(name).write_function == 16, name
    finally:
        logging.disable(logging.NOTSET)


def test_afore_t4_declares_the_function_its_pdf_documents_and_stays_read_only() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOLS_DIR / "afore" / "afore_bnt_t4.json").read_text(encoding="utf-8")
    )
    assert data["write_function"] == WRITE_FUNCTION_SINGLE
    with (PROTOCOLS_DIR / "afore" / "afore_bnt_t4.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        rows: list[dict[str, str]] = [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]
    assert {row["writable"] for row in rows} == {"R"}, (
        "nothing is written until a row is made RW"
    )
