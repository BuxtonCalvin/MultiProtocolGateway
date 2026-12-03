# Description: Tests for the Danfoss ComLynx transport (serial_comlynx) and its danfoss_tlx protocol definition.
# File: test_serial_comlynx.py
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
Unit tests for classes.transports.serial_comlynx.

The request vectors are worked examples from Danfoss "ComLynx and EtherLynx User Guide" (L00410320-04_01), chapter 4:
the ping and Get Node Information requests and the Embedded CAN Kingdom parameter request and reply for the total
energy (module 4, index 0x01, sub-index 0x02) of inverter (1, 2, 3), whose value bytes 00 0E 27 07 are 120 000 kWh.
Two checksums the guide prints are wrong (the parameter reply repeats the request's, and the node information reply's
does not validate), so those replies are built here with a calculated FCS.

The transport is run against a simulated inverter on the shared FakePort, through the real HDLC client, so there is no
hardware.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from conftest import DummySettings, approx
from serial_support import FakePort, install_serial_layer, unplug

from classes.protocol_settings import Registry_Type, protocol_settings
from classes.transports.serial_comlynx import (
    COMMAND_NODE_INFORMATION,
    COMMAND_PING,
    parameter_command,
    serial_comlynx,
)
from classes.transports.serial_hdlc_transport import (
    FLAG,
    calculate_fcs,
    serial_hdlc_transport,
    stuff,
    unstuff,
)

REPO: Path = Path(__file__).resolve().parent.parent
TLX_MAP: Path = REPO / "protocols" / "danfoss" / "danfoss_tlx.registry_map.csv"

# --- vectors from the ComLynx guide: master (0, 0, 2) and inverter (1, 2, 3) ---------------------------------
MASTER: bytes = bytes.fromhex("0002")
NODE: bytes = bytes.fromhex("1203")
PING_CONTENT: bytes = bytes.fromhex("FF03000212030015")
NODE_INFORMATION_CONTENT: bytes = bytes.fromhex("FF03000212031D13") + b"\xff" * 29
TOTAL_ENERGY_REQUEST: bytes = bytes.fromhex("FF03000212030A01C804D001028000000000")
TOTAL_ENERGY_COMMAND: int = 0x040102
""" module 4, index 0x01, sub-index 0x02 """
TOTAL_ENERGY_VALUE: bytes = bytes.fromhex("000E2707")
""" LSB first: 0x07270E00 Wh is 120 000 kWh """

PRODUCT: bytes = b"A0020000303\x00"
SERIAL: bytes = b"123400H2106\x00"


def wire(content: bytes) -> bytes:
    """A frame as it goes on the bus, built independently of the client."""
    return bytes([FLAG]) + stuff(content + calculate_fcs(content)) + bytes([FLAG])


def content_of(frame: bytes) -> bytes:
    """The message content of a frame the transport wrote."""
    unstuffed: bytes | None = unstuff(frame[1:-1])
    assert unstuffed is not None
    return unstuffed[:-2]


def message(source: bytes, destination: bytes, message_type: int, data: bytes) -> bytes:
    return b"\xff\x03" + source + destination + bytes([len(data), message_type]) + data


def parameter_reply(
    command: int, value: bytes, flags: int = 0x40 | 0x07, source: bytes = NODE
) -> bytes:
    module: int = (command >> 16) & 0xF
    data: bytes = (
        bytes([0xC8, 0x0D, module << 4, (command >> 8) & 0xFF, command & 0xFF, flags])
        + value
    )
    return message(source, MASTER, 0x01, data)


def error_reply(message_type: int, code: int) -> bytes:
    return message(NODE, MASTER, message_type, bytes([code]))


NODE_INFORMATION_REPLY: bytes = message(
    NODE, MASTER, 0x93, PRODUCT + SERIAL + bytes([1, 2, 3, 0, 0])
)
PING_REPLY: bytes = message(NODE, MASTER, 0x95, b"")


def make(
    monkeypatch: pytest.MonkeyPatch, port: FakePort | None = None, **values: Any
) -> Any:
    install_serial_layer(monkeypatch, port)
    merged: dict[str, Any] = {
        "port": "/dev/ttyUSB0",
        "protocol_version": "danfoss_tlx",
        "address": 3,
        "network": 1,
        "subnet": 2,
        "timeout": "0.05",
        **values,
    }
    transport: serial_comlynx = serial_comlynx(DummySettings(**merged))  # type: ignore[arg-type]
    transport._log = MagicMock()  # pyright: ignore[reportPrivateUsage]
    return transport


def inverter(
    parameters: dict[int, bytes],
    *,
    asleep: bool = False,
    echo: bool = False,
    node_information: bytes = NODE_INFORMATION_REPLY,
) -> Callable[[bytes], bytes | None]:
    """A simulated inverter: answers a ping, Get Node Information and any parameter it has, like the real one."""

    def respond(written: bytes) -> bytes | None:
        if asleep:
            return written if echo else None
        request: bytes = content_of(written)
        reply: bytes | None = None
        if request[7] == 0x15:
            reply = PING_REPLY
        elif request[7] == 0x13:
            reply = node_information
        elif request[7] == 0x01:
            module: int = request[9]
            command: int = (module << 16) | (request[11] << 8) | request[12]
            if command in parameters:
                reply = parameter_reply(command, parameters[command])
            else:
                reply = parameter_reply(command, b"\x00\x00\x00\x00", flags=0x40 | 0x20)
        if reply is None:
            return None
        return (written if echo else b"") + wire(reply)

    return respond


# --------------------------------------------------------------------------- #
# the transport                                                               #
# --------------------------------------------------------------------------- #


def test_it_is_a_scraper_built_on_the_hdlc_family(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch)
    assert isinstance(transport, serial_hdlc_transport)
    assert transport.transport_type == "scraper"
    assert (
        serial_comlynx.DEFAULT_BAUDRATE,
        serial_comlynx.MIN_ADDRESS,
        serial_comlynx.MAX_ADDRESS,
    ) == (19200, 0, 254)


def test_the_baud_rate_defaults_to_the_comlynx_speed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert make(monkeypatch).baudrate == 19200


@pytest.mark.parametrize(
    "values",
    [
        {"address": 255},
        {"address": -1},
        {"network": 0},
        {"network": 15},
        {"subnet": 15},
        {"subnet": -1},
        {"master_address": 255},
    ],
    ids=[
        "broadcast",
        "negative",
        "network 0",
        "network 15",
        "subnet 15",
        "subnet -1",
        "master 255",
    ],
)
def test_out_of_range_addressing_is_refused(
    monkeypatch: pytest.MonkeyPatch, values: dict[str, Any]
) -> None:
    with pytest.raises(ValueError, match="must be"):
        make(monkeypatch, **values)


# --------------------------------------------------------------------------- #
# requests                                                                    #
# --------------------------------------------------------------------------- #


def test_the_ping_request_matches_the_guide(monkeypatch: pytest.MonkeyPatch) -> None:
    assert make(monkeypatch).build_frame(COMMAND_PING) == PING_CONTENT


def test_the_node_information_request_matches_the_guide(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert (
        make(monkeypatch).build_frame(COMMAND_NODE_INFORMATION)
        == NODE_INFORMATION_CONTENT
    )


def test_the_parameter_request_matches_the_guide(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert make(monkeypatch).build_frame(TOTAL_ENERGY_COMMAND) == TOTAL_ENERGY_REQUEST


def test_a_parameter_command_packs_module_index_and_sub_index() -> None:
    assert parameter_command(4, 0x01, 0x02) == TOTAL_ENERGY_COMMAND == 0x040102
    assert parameter_command(8, 0x02, 0x46) == 0x080246


def test_the_node_address_is_network_subnet_then_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other: bytes = make(monkeypatch, network=14, subnet=0, address=254).build_frame(
        COMMAND_PING
    )
    assert other[4:6] == bytes([0xE0, 0xFE])


def test_the_master_address_can_be_changed(monkeypatch: pytest.MonkeyPatch) -> None:
    assert make(monkeypatch, master_address=9).build_frame(COMMAND_PING)[2:4] == bytes(
        [0x00, 0x09]
    )


@pytest.mark.parametrize(
    "command", [0x0000FF, 0x000102, 0x100000 + 0x0102, 0x01000000, 0x14]
)
def test_a_command_that_is_not_a_parameter_is_refused(
    monkeypatch: pytest.MonkeyPatch, command: int
) -> None:
    with pytest.raises(ValueError, match="neither a node command"):
        make(monkeypatch).build_frame(command)


# --------------------------------------------------------------------------- #
# replies                                                                     #
# --------------------------------------------------------------------------- #


def test_the_parameter_reply_decodes_to_the_command_and_the_value_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    decoded: SimpleNamespace | None = make(monkeypatch).decode_frame(
        parameter_reply(TOTAL_ENERGY_COMMAND, TOTAL_ENERGY_VALUE)
    )
    assert decoded is not None
    assert decoded.command == TOTAL_ENERGY_COMMAND
    assert decoded.payload == TOTAL_ENERGY_VALUE
    assert decoded.data_type == 7


def test_the_reply_bit_of_the_type_byte_is_not_required_for_parameters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The guide's own parameter reply has type 0x01; the direction comes from the addresses."""
    assert parameter_reply(TOTAL_ENERGY_COMMAND, TOTAL_ENERGY_VALUE)[7] == 0x01
    assert (
        make(monkeypatch).decode_frame(
            parameter_reply(TOTAL_ENERGY_COMMAND, TOTAL_ENERGY_VALUE)
        )
        is not None
    )


def test_the_ping_and_node_information_replies_decode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch)
    ping: SimpleNamespace | None = transport.decode_frame(PING_REPLY)
    assert ping is not None and ping.command == COMMAND_PING and ping.payload == b""
    information: SimpleNamespace | None = transport.decode_frame(NODE_INFORMATION_REPLY)
    assert information is not None and information.command == COMMAND_NODE_INFORMATION
    assert information.payload[0:11] == b"A0020000303"
    assert information.payload[12:23] == b"123400H2106"
    assert information.payload[24:27] == bytes([1, 2, 3])


@pytest.mark.parametrize(
    ("reply", "why"),
    [
        (
            message(NODE, bytes.fromhex("0003"), 0x95, b""),
            "addressed to another master",
        ),
        (
            message(bytes.fromhex("1204"), MASTER, 0x95, b""),
            "from another inverter on the bus",
        ),
        (
            parameter_reply(
                TOTAL_ENERGY_COMMAND, TOTAL_ENERGY_VALUE, source=bytes.fromhex("1204")
            ),
            "a parameter from another inverter",
        ),
    ],
    ids=["other master", "other node", "other node parameter"],
)
def test_replies_that_are_not_for_this_exchange_are_ignored_quietly(
    monkeypatch: pytest.MonkeyPatch, reply: bytes, why: str
) -> None:
    transport: Any = make(monkeypatch)
    assert transport.decode_frame(reply) is None, why
    transport._log.warning.assert_not_called()


@pytest.mark.parametrize(
    "frame",
    [
        b"\xff\x03",
        b"\x00\x03" + PING_REPLY[2:],
        PING_REPLY[:-1] + b"\x00",
        message(NODE, MASTER, 0x93, PRODUCT),
        message(NODE, MASTER, 0x7F, b""),
        message(NODE, MASTER, 0x01, b"\xc8\x0d\x40\x01\x02"),
        message(NODE, MASTER, 0x01, b"\x00\x0d\x40\x01\x02\x47\x00\x0e\x27\x07"),
        message(NODE, MASTER, 0x01, b"\xc8\x0d\x40\x01\x02\x07\x00\x0e\x27\x07"),
    ],
    ids=[
        "short",
        "header",
        "size",
        "node information size",
        "unknown type",
        "short parameter",
        "document number",
        "not a reply",
    ],
)
def test_an_invalid_reply_is_rejected_and_logged(
    monkeypatch: pytest.MonkeyPatch, frame: bytes
) -> None:
    transport: Any = make(monkeypatch)
    assert transport.decode_frame(frame) is None
    transport._log.warning.assert_called()


def test_a_parameter_the_inverter_does_not_support_is_dropped_quietly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch)
    reply: bytes = parameter_reply(
        TOTAL_ENERGY_COMMAND, b"\x00\x00\x00\x00", flags=0x40 | 0x20
    )
    assert transport.decode_frame(reply) is None
    transport._log.warning.assert_not_called()


def test_a_missing_can_reply_is_debug_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """The inverter modules are powered off at night, which is normal."""
    transport: Any = make(monkeypatch)
    assert transport.decode_frame(error_reply(0x01 | 0x20, 0xA0)) is None
    transport._log.warning.assert_not_called()
    transport._log.debug.assert_called()


@pytest.mark.parametrize(
    ("message_type", "code", "name"),
    [
        (0x41, 0x01, "FCS checksum error"),
        (0x41, 0x02, "framing error"),
        (0x21, 0x10, "message not supported"),
        (0x21, 0x12, "illegal number of data bytes"),
    ],
)
def test_other_error_replies_are_logged_by_name(
    monkeypatch: pytest.MonkeyPatch, message_type: int, code: int, name: str
) -> None:
    transport: Any = make(monkeypatch)
    assert transport.decode_frame(error_reply(message_type, code)) is None
    assert name in transport._log.warning.call_args.args[0]


# --------------------------------------------------------------------------- #
# the connection                                                              #
# --------------------------------------------------------------------------- #


def test_connecting_pings_the_inverter_and_logs_who_answered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port: FakePort = FakePort(responder=inverter({}))
    transport: Any = make(monkeypatch, port)
    assert transport.connect() is True
    assert transport.connected is True
    assert content_of(port.written[0]) == PING_CONTENT
    assert content_of(port.written[1]) == NODE_INFORMATION_CONTENT
    logged: str = " ".join(call.args[0] for call in transport._log.info.call_args_list)
    assert "A0020000303" in logged
    assert "123400H2106" in logged


def test_an_inverter_that_is_asleep_stays_disconnected_without_a_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch, FakePort(responder=inverter({}, asleep=True)))
    assert transport.connect() is False
    assert transport.connected is False
    transport._log.warning.assert_not_called()


def test_the_echo_of_the_ping_is_not_taken_for_an_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(
        monkeypatch, FakePort(responder=inverter({}, asleep=True, echo=True))
    )
    assert transport.connect() is False


def test_the_handshake_works_through_an_echoing_adapter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch, FakePort(responder=inverter({}, echo=True)))
    assert transport.connect() is True


def test_a_port_that_is_not_plugged_in_is_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch, FakePort(responder=inverter({})))
    unplug(monkeypatch)
    assert transport.connect() is False


# --------------------------------------------------------------------------- #
# the protocol definition                                                     #
# --------------------------------------------------------------------------- #


def tlx_rows() -> list[dict[str, str]]:
    with TLX_MAP.open(newline="", encoding="utf-8") as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_the_protocol_file_selects_this_transport_at_the_comlynx_baud_rate() -> None:
    settings: dict[str, Any] = json.loads(
        (REPO / "protocols" / "danfoss" / "danfoss_tlx.json").read_text(
            encoding="utf-8"
        )
    )
    assert settings["transport"] == "serial_comlynx"
    assert settings["baud"] == 19200
    assert settings["byteorder"] == "little_endian_byte_swap-DCBA", (
        "parameter values arrive LSB first"
    )
    assert (
        settings["send_holding_register"] is False
        and settings["send_input_register"] is False
    )


def test_every_register_is_a_parameter_command_or_node_information() -> None:
    for row in tlx_rows():
        command: int = int(row["register"].split(".")[0], 16)
        assert command == COMMAND_NODE_INFORMATION or (
            0x010000 <= command <= 0x0FFFFF
        ), row["variable_name"]
        assert row["data_type"] != "" and row["variable_name"]


def test_the_map_loads_and_names_are_unique() -> None:
    names: list[str] = [row["variable_name"] for row in tlx_rows()]
    assert len(names) == len(set(names))
    assert protocol_settings("danfoss_tlx").get_registry_map(Registry_Type.CUSTOM_BUS)


def test_static_rows_are_startup_and_optional_hardware_is_read_disabled() -> None:
    rows: dict[str, dict[str, str]] = {row["variable_name"]: row for row in tlx_rows()}
    for name in (
        "product_number",
        "serial_number",
        "nominal_power",
        "software_version",
    ):
        assert rows[name]["read_interval"] == "startup"
    disabled: set[str] = {name for name, row in rows.items() if row["writable"] == "RD"}
    assert disabled == {
        "pv3_voltage",
        "pv3_current",
        "pv3_power",
        "pv3_energy",
        "irradiance",
        "ambient_temperature",
        "pv_array_temperature",
    }
    assert {row["writable"] for row in rows.values()} <= {"R", "RD"}


def test_the_guides_worked_example_decodes_to_120_000_kwh() -> None:
    settings: protocol_settings = protocol_settings("danfoss_tlx")
    out: dict[str, int | float | str] = settings.process_registery(
        {0x080102: TOTAL_ENERGY_VALUE},
        settings.get_registry_map(Registry_Type.CUSTOM_BUS),
    )
    assert out["total_energy"] == approx(120000.0)


def test_values_decode_least_significant_byte_first_in_every_width() -> None:
    settings: protocol_settings = protocol_settings("danfoss_tlx")
    raw: dict[int, bytes] = {
        0x08023C: (2305).to_bytes(2, "little") + b"\x00\x00",
        0x08023F: (6500).to_bytes(4, "little"),
        0x08024C: (-120).to_bytes(4, "little", signed=True),
        0x080246: (4321).to_bytes(4, "little"),
        0x080261: (50012).to_bytes(4, "little"),
        0x080203: (-5).to_bytes(2, "little", signed=True) + b"\x00\x00",
        0x080A02: (62).to_bytes(2, "little") + b"\x00\x00",
        0x083228: (1234).to_bytes(4, "little"),
    }
    out: dict[str, int | float | str] = settings.process_registery(
        raw, settings.get_registry_map(Registry_Type.CUSTOM_BUS)
    )
    assert out["grid_voltage_l1"] == approx(230.5)
    assert out["grid_current_l1"] == approx(6.5)
    assert out["grid_dc_current_l1"] == approx(-0.12), "signed"
    assert out["grid_power"] == 4321
    assert out["grid_frequency_l1"] == approx(50.012)
    assert out["ambient_temperature"] == -5, "signed 16 bit"
    assert (
        out["operation_mode"] == 62
        and out["operation_mode_desc"] == "On grid, producing"
    )
    assert out["software_version"] == approx(12.34)


def test_the_node_information_strings_decode() -> None:
    settings: protocol_settings = protocol_settings("danfoss_tlx")
    out: dict[str, int | float | str] = settings.process_registery(
        {0x13: PRODUCT + SERIAL + bytes([1, 2, 3, 0, 0])},
        settings.get_registry_map(Registry_Type.CUSTOM_BUS),
    )
    assert out["product_number"] == "A0020000303"
    assert out["serial_number"] == "123400H2106"


def test_the_operation_mode_table_covers_every_interval() -> None:
    codes: dict[str, str] = json.loads(
        (REPO / "protocols" / "danfoss" / "danfoss_tlx.json").read_text(
            encoding="utf-8"
        )
    )["operation_mode_codes"]
    assert sorted(int(code) for code in codes) == list(range(90))
    assert {codes["0"], codes["9"]} == {"Off grid, inverter shut down"}
    assert codes["10"] == codes["49"] == "Connecting, booting"
    assert codes["60"] == codes["69"] == "On grid, producing"
    assert codes["70"] == "Fail safe, disconnected after an error"


# --------------------------------------------------------------------------- #
# polling a simulated inverter                                                #
# --------------------------------------------------------------------------- #

SIMULATED: dict[int, bytes] = {
    0x080102: TOTAL_ENERGY_VALUE,
    0x08023C: (2305).to_bytes(2, "little") + b"\x00\x00",
    0x080246: (4321).to_bytes(4, "little"),
    0x080A02: (62).to_bytes(2, "little") + b"\x00\x00",
    0x084701: (10000).to_bytes(4, "little"),
}


def test_a_full_poll_of_a_simulated_inverter(monkeypatch: pytest.MonkeyPatch) -> None:
    port: FakePort = FakePort(responder=inverter(SIMULATED))
    transport: Any = make(monkeypatch, port)
    out: dict[str, Any] = transport.read_data()
    assert out["total_energy"] == approx(120000.0)
    assert out["grid_voltage_l1"] == approx(230.5)
    assert out["grid_power"] == 4321
    assert out["operation_mode_desc"] == "On grid, producing"
    assert out["nominal_power"] == 10000
    assert (
        out["product_number"] == "A0020000303" and out["serial_number"] == "123400H2106"
    )
    assert "pv3_voltage" not in out and "irradiance" not in out, (
        "read-disabled rows are not polled"
    )


def request_name(request: bytes) -> str:
    """ping, node-info or the parameter command as 0xMMIISS."""
    if request[7] == 0x15:
        return "ping"
    if request[7] == 0x13:
        return "node-info"
    return f"{(request[9] << 16) | (request[11] << 8) | request[12]:#08x}"


def test_each_parameter_is_one_request_and_answered_startup_rows_are_read_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port: FakePort = FakePort(responder=inverter(SIMULATED))
    transport: Any = make(monkeypatch, port)
    transport.read_data()
    first: list[str] = [request_name(content_of(frame)) for frame in port.written]
    port.written.clear()
    transport.read_data()
    second: list[str] = [request_name(content_of(frame)) for frame in port.written]

    assert first.count("ping") == 1, "the handshake pings once"
    assert first.count("node-info") == 2, (
        "once for the handshake log and once for the startup rows"
    )
    assert "ping" not in second and "node-info" not in second, (
        "neither is repeated while connected"
    )
    assert "0x084701" in first and "0x084701" not in second, (
        "nominal power was answered, so it is not asked again"
    )
    assert "0x083228" in first and "0x083228" in second, (
        "the software version was not answered, so it is retried"
    )
    assert len(set(second)) == len(second), "no parameter is asked for twice in a cycle"
    assert "0x080102" in second and "0x08023c" in second, (
        "the dynamic parameters are polled every cycle"
    )


def test_an_unsupported_parameter_does_not_stop_the_poll(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(
        monkeypatch, FakePort(responder=inverter({0x080102: TOTAL_ENERGY_VALUE}))
    )
    out: dict[str, Any] = transport.read_data()
    assert out["total_energy"] == approx(120000.0)
    assert "grid_voltage_l1" not in out


def test_a_sleeping_inverter_gives_an_empty_poll_without_warnings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make(monkeypatch, FakePort(responder=inverter({}, asleep=True)))
    assert transport.read_data() == {}
    transport._log.warning.assert_not_called()


def test_a_reply_for_the_wrong_parameter_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An inverter that answers a different parameter than the one asked for must not contaminate the value."""

    def wrong(written: bytes) -> bytes | None:
        request: bytes = content_of(written)
        if request[7] == 0x15:
            return wire(PING_REPLY)
        if request[7] == 0x01:
            return wire(
                parameter_reply(0x08023C, (2305).to_bytes(2, "little") + b"\x00\x00")
            )
        return None

    transport: Any = make(monkeypatch, FakePort(responder=wrong))
    assert transport._read_command(0x080102) is None
    transport._log.warning.assert_called()
