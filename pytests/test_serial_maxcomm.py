# Description: Unit tests for the SolarMax MaxComm transports (serial_maxcomm over RS485 and serial_network_maxcomm over TCP), the MaxComm codec and the solarmax_maxcomm protocol.
# File: test_serial_maxcomm.py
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

# pyright: reportPrivateUsage=false
# These tests deliberately exercise protected members (_batches, _encode_value, _process_raw, _round_trip, ...).
"""
Unit tests for the MaxComm transports.

MaxComm has no public specification, so the frames here are the ones the community published: the request payloads from
the Home Assistant, openHAB and python-solarmax threads (each with its length and checksum), and a captured reply. The
codec is held to them byte for byte, and then the two transports run against a simulated inverter that answers any
key query with a frame it builds itself. No hardware is involved: the serial port and the TCP server are fakes.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from conftest import DummySettings
from network_support import FakeSerialServer, ServerFactory, make_transport
from serial_support import FakePort, install_serial_layer

from classes.protocol_settings import Registry_Type, protocol_settings
from classes.transports import serial_frame_transport as frame_transport_module
from classes.transports.serial_base import serial_base
from classes.transports.serial_maxcomm import serial_maxcomm
from classes.transports.serial_maxcomm_base import maxcomm_codec
from classes.transports.serial_network_maxcomm import serial_network_maxcomm

REPO: Path = Path(__file__).resolve().parent.parent
PROTOCOL: str = "solarmax_maxcomm"

PUBLISHED_REQUESTS: list[tuple[str, int]] = [
    ("{FB;01;3E|64:IDC;UL1;TKK;IL1;SYS;TNF;UDC;PAC;PRL;KT0;SYS|0F66}", 0x01),
    ("{FB;01;26|64:KDY;KMT;KT0;KYR;PAC|08BC}", 0x01),
    ("{FB;01;1E|64:PAM;SAL;SYS|06A4}", 0x01),
    ("{FB;6F;3E|64:UL1;IL1;PAC;UDC;IDC;KDY;KMT;KT0;KYR;PRL;TKK|0F65}", 0x6F),
    ("{FB;F8;26|64:KDY;KMT;KT0;KYR;PAC|08D9}", 0xF8),
    (
        "{FB;02;82|64:UDC;IDC;UL1;IL1;PAC;PRL;TNF;KDY;KLD;KMT;KLM;KYR;KLY;KT0;TKK;SYS;KHR;CAC;TYP;SWV;BDN;ADR;PIN;DDY;DMT;DYR;TMI;THR|2286}",
        0x02,
    ),
]
""" request payloads published in community threads, with the address each was sent to """

PUBLISHED_REPLY: str = "{01;FB;70|64:IDC=407;UL1=A01;TKK=2C;IL1=46D;SYS=4E28,0;TNF=1383;UDC=B7D;PAC=16A6;PRL=2B;KT0=48C;SYS=4E28,0|1A5F}"
""" a captured reply from an inverter at address 1 """

INVERTER: dict[str, str] = {
    "ADR": "1",
    "TYP": "4E48",
    "SWV": "11",
    "BDN": "6D",
    "PIN": "1770",
    "UL1": "A01",
    "IL1": "46D",
    "TNF": "1383",
    "UDC": "B7D",
    "IDC": "407",
    "PDC": "1770",
    "PAC": "16A6",
    "PRL": "2B",
    "TKK": "2C",
    "KDY": "2E",
    "KMT": "62",
    "KYR": "699",
    "KT0": "B256",
    "KHR": "1F40",
    "CAC": "3E8",
    "SYS": "4E28,0",
    "SAL": "0",
    "DDY": "1B",
    "DMT": "B",
    "DYR": "1A",
    "THR": "9",
    "TMI": "1E",
}
""" what a simulated inverter holds, in the hexadecimal the wire uses """


@pytest.fixture(autouse=True)
def fast_serial_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    The frame client sleeps 10 ms after every byte it reads, so a 150 byte reply takes a second and a half. Real ports
    deliver that time anyway; the fake delivers it at once, so the sleep is removed to keep these tests fast.
    """
    monkeypatch.setattr(frame_transport_module.time, "sleep", lambda _seconds: None) # type: ignore


class InverterPort(FakePort):
    """
    A fake RS485 port whose inverter answers a request. The frame client clears its input buffer after it writes, so a
    reply queued during write() would be thrown away: the reply is held back and arrives once the buffer is cleared.
    """

    def write(self, data: bytes) -> int:
        self.written.append(bytes(data))
        self.arrives_after_reset = (
            self.responder(bytes(data)) if self.responder is not None else None
        )
        return len(data)


def approx(value: float, expected: float) -> bool:
    return math.isclose(float(value), expected, rel_tol=1e-9, abs_tol=1e-9)


def reply_frame(address: int, pairs: dict[str, str], braces: bool = True) -> str:
    """A reply built from first principles: the length counts the braces and the checksum covers header and data."""
    data: str = f"|64:{';'.join(f'{key}={value}' for key, value in pairs.items())}|"
    length: int = 1 + 2 + 1 + 2 + 1 + 2 + len(data) + 4 + 1
    body: str = f"{address:02X};FB;{length:02X}{data}"
    frame: str = f"{body}{sum(body.encode('ascii')) & 0xFFFF:04X}"
    return "{" + frame + "}" if braces else frame


def inverter(
    address: int = 1, values: dict[str, str] | None = None, braces: bool = True
) -> Any:
    """A responder for the fakes: validates the request and answers the keys it holds."""
    held: dict[str, str] = INVERTER if values is None else values

    def respond(request: bytes) -> bytes | None:
        text: str = request.decode("ascii")
        inner: str = text[1:-1]
        header, data, received = inner.split("|")
        assert sum(f"{header}|{data}|".encode("ascii")) & 0xFFFF == int(received, 16), (
            "request checksum"
        )
        assert int(header.split(";")[2], 16) == len(text), "request length"
        if int(header.split(";")[1], 16) != address:
            return None
        keys: list[str] = data[3:].split(";")
        return reply_frame(
            address, {key: held[key] for key in keys if key in held}, braces
        ).encode("ascii")

    return respond


def make_rs485(
    monkeypatch: pytest.MonkeyPatch, port: FakePort | None = None, **values: Any
) -> Any:
    install_serial_layer(monkeypatch, port)
    merged: dict[str, Any] = {
        "port": "/dev/ttyUSB0",
        "protocol_version": PROTOCOL,
        "timeout": "0.3",
        "address": "1",
        **values,
    }
    transport: serial_maxcomm = serial_maxcomm(DummySettings(**merged))  # type: ignore[arg-type]
    transport._log = MagicMock()
    return transport


def make_tcp(
    monkeypatch: pytest.MonkeyPatch, server: FakeSerialServer, **values: Any
) -> Any:
    return make_transport(
        serial_network_maxcomm,
        monkeypatch,
        server,
        protocol_version=PROTOCOL,
        address="1",
        **values,
    )


# --------------------------------------------------------------------------- #
# the codec                                                                   #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(("frame", "address"), PUBLISHED_REQUESTS)
def test_requests_match_the_published_frames_byte_for_byte(
    frame: str, address: int
) -> None:
    keys: list[str] = frame[1:-1].split("|")[1][3:].split(";")
    assert maxcomm_codec.build_request(address, keys) == frame
    assert maxcomm_codec.build_request(address, keys, braces=False) == frame[1:-1]


def test_a_published_reply_validates_and_splits_into_records() -> None:
    parsed: tuple[int, str] | None = maxcomm_codec.parse_reply(PUBLISHED_REPLY)
    assert parsed is not None
    assert parsed[0] == 1
    records: dict[str, str] = maxcomm_codec.parse_records(parsed[1])
    assert records["UL1"] == "A01"
    assert records["SYS"] == "4E28,0"
    assert maxcomm_codec.parse_reply(PUBLISHED_REPLY[1:-1]) == parsed, (
        "the braces are optional"
    )


@pytest.mark.parametrize(
    "frame",
    [
        PUBLISHED_REPLY.replace("1A5F", "1A5E"),  # a wrong checksum
        PUBLISHED_REPLY.replace("|64:IDC=407", "|64:IDC=408"),  # corrupted data
        PUBLISHED_REPLY.replace(";70|", ";71|"),  # a wrong length
        PUBLISHED_REPLY.replace(";FB;", ";FA;"),  # not addressed to the master
        PUBLISHED_REPLY.replace("|64:", "|C8:"),  # not the data port
        PUBLISHED_REPLY.replace("{", ""),  # an unbalanced brace
        "{01;FB;00|64:SYS=752F}",  # no checksum section
        "",
    ],
)
def test_an_invalid_reply_is_rejected(frame: str) -> None:
    assert maxcomm_codec.parse_reply(frame) is None


def test_verification_can_be_switched_off_for_a_link_that_reformats_frames() -> None:
    parsed: tuple[int, str] | None = maxcomm_codec.parse_reply(
        PUBLISHED_REPLY.replace("1A5F", "0000"), verify=False
    )
    assert parsed is not None
    assert parsed[0] == 1


def test_a_long_request_gets_a_three_digit_length() -> None:
    keys: list[str] = [f"K{index:02d}" for index in range(60)]
    frame: str = maxcomm_codec.build_request(1, keys)
    length_field: str = frame[1:-1].split("|")[0].split(";")[2]
    assert len(length_field) == 3
    assert int(length_field, 16) == len(frame)


def test_a_repeated_key_keeps_its_last_value_and_junk_is_ignored() -> None:
    assert maxcomm_codec.parse_records("SYS=1,0;KT0=A;SYS=2,0;;BROKEN;=5") == {
        "SYS": "2,0",
        "KT0": "A",
    }


# --------------------------------------------------------------------------- #
# the protocol and its batches                                                #
# --------------------------------------------------------------------------- #


def test_the_protocol_loads_with_text_keys_and_names_its_transport() -> None:
    settings: protocol_settings = protocol_settings(PROTOCOL)
    assert settings.settings["transport"] == "serial_maxcomm"
    assert settings.settings["register_key_type"] == "text"
    entries: list[Any] = settings.get_registry_map(Registry_Type.HOLDING)
    keys: set[str] = {entry.register_key for entry in entries}
    assert {"PAC", "UL1", "KT0", "SYS", "SYS,1", "SAL", "PIN"} <= keys
    assert (
        len(
            {
                entry.register
                for entry in entries
                if entry.register_key in ("SYS", "SYS,1")
            }
        )
        == 2
    )


def test_startup_keys_are_queried_before_the_polled_keys_in_batches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make_rs485(monkeypatch, FakePort(), keys_per_query="4")
    batches: list[tuple[bool, list[str]]] = transport._batches()
    startup: list[list[str]] = [keys for is_startup, keys in batches if is_startup]
    polled: list[list[str]] = [keys for is_startup, keys in batches if not is_startup]
    assert [key for keys in startup for key in keys] == [
        "ADR",
        "TYP",
        "SWV",
        "BDN",
        "PIN",
    ]
    assert all(len(keys) <= 4 for keys in startup + polled)
    assert batches.index((True, startup[-1])) < batches.index((False, polled[0])), (
        "startup queries come first"
    )
    assert transport._startup_commands() == set(range(len(startup)))
    assert transport._poll_commands() == list(range(len(batches)))
    assert [key for keys in polled for key in keys].count("SYS") == 1, (
        "SYS and SYS,1 are one key on the wire"
    )


def test_keys_per_query_is_validated(monkeypatch: pytest.MonkeyPatch) -> None:
    for bad in ("0", "41", "-1"):
        with pytest.raises(ValueError, match="keys_per_query"):
            make_rs485(monkeypatch, FakePort(), keys_per_query=bad)


# --------------------------------------------------------------------------- #
# decoding                                                                    #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("key", "text", "expected"),
    [
        ("UL1", "A01", (2561).to_bytes(2, "big")),
        ("TKK", "2C", (44).to_bytes(2, "big", signed=True)),
        (
            "TKK",
            "FFEC",
            (-20).to_bytes(2, "big", signed=True),
        ),  # a negative temperature arrives in two's complement
        ("KT0", "B256", (45654).to_bytes(4, "big")),
        ("PAC", "16A6", (5798).to_bytes(4, "big")),
    ],
)
def test_a_value_is_encoded_by_its_declared_type(
    monkeypatch: pytest.MonkeyPatch, key: str, text: str, expected: bytes
) -> None:
    transport: Any = make_rs485(monkeypatch, FakePort())
    entry: Any = next(
        entry
        for entry in transport._registry_map()
        if entry.register_key == key and not entry.description_source
    )
    assert transport._encode_value(entry, text) == expected


@pytest.mark.parametrize(
    ("key", "text"), [("UL1", "GHI"), ("UL1", ""), ("UL1", "FFFFFFFF")]
)
def test_a_value_that_is_not_a_number_of_its_type_is_skipped(
    monkeypatch: pytest.MonkeyPatch, key: str, text: str
) -> None:
    transport: Any = make_rs485(monkeypatch, FakePort())
    entry: Any = next(
        entry
        for entry in transport._registry_map()
        if entry.register_key == key and not entry.description_source
    )
    assert transport._encode_value(entry, text) is None


def test_the_published_reply_decodes_to_the_inverters_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make_rs485(monkeypatch, FakePort())
    parsed: tuple[int, str] | None = maxcomm_codec.parse_reply(PUBLISHED_REPLY)
    assert parsed is not None
    out: dict[str, Any] = transport._process_raw({0: parsed[1].encode("ascii")})
    assert approx(out["grid_voltage"], 256.1)
    assert approx(out["grid_current"], 11.33)
    assert approx(out["grid_frequency"], 49.95)
    assert approx(out["pv1_voltage"], 294.1)
    assert approx(out["pv1_current"], 10.31)
    assert approx(out["active_power"], 2899.0)
    assert out["relative_output"] == 43
    assert out["inverter_temperature"] == 44
    assert out["energy_total"] == 1164
    assert out["status"] == 20008
    assert out["status_desc"] == "Mains operation"
    assert out["status_detail"] == 0


def test_the_second_value_of_sys_and_the_alarm_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make_rs485(monkeypatch, FakePort())
    out: dict[str, Any] = transport._process_raw({0: b"SYS=4E24,2;SAL=104"})
    assert out["status"] == 20004
    assert out["status_desc"] == "Operation on MPP"
    assert out["status_detail"] == 2
    assert out["alarm_desc"] == "Earth leakage current too high,Fan failure", (
        "0x104 sets bits 2 and 8"
    )
    assert transport._process_raw({0: b"SAL=200"})["alarm_desc"] == "Fuse failure"
    assert transport._process_raw({0: b"SAL=0"})["alarm_desc"] == ""


def test_nothing_is_decoded_without_replies_or_a_protocol(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make_rs485(monkeypatch, FakePort())
    assert transport._process_raw({}) == {}
    assert transport._process_raw({0: b""}) == {}
    transport.protocolSettings = None
    assert transport._process_raw({0: b"UL1=A01"}) == {}


# --------------------------------------------------------------------------- #
# RS485                                                                       #
# --------------------------------------------------------------------------- #


def test_a_full_rs485_poll_of_a_simulated_inverter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port: FakePort = InverterPort(responder=inverter(braces=True))
    transport: Any = make_rs485(monkeypatch, port)
    out: dict[str, Any] = transport.read_data()

    assert approx(out["grid_voltage"], 256.1)
    assert approx(out["energy_today"], 4.6)
    assert out["energy_total"] == 45654
    assert approx(out["installed_power"], 3000.0)
    assert out["inverter_type"] == 20040
    assert out["inverter_type_desc"] == "SolarMax 6000S"
    assert out["alarm_desc"] == ""
    assert out["clock_hour"] == 9
    assert all(
        request.startswith(b"{FB;01;") and request.endswith(b"}")
        for request in port.written
    )


def test_the_startup_query_is_sent_once_per_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port: FakePort = InverterPort(responder=inverter())
    transport: Any = make_rs485(monkeypatch, port)
    transport.read_data()
    first: int = len(port.written)
    transport.read_data()
    second: int = len(port.written) - first
    startup_queries: int = len(transport._startup_commands())
    assert startup_queries >= 1
    assert second == first - startup_queries, (
        "the startup rows are served from memory on later cycles"
    )
    assert any(b"ADR;TYP" in request for request in port.written[:first])
    assert not any(b"ADR;TYP" in request for request in port.written[first:])


def test_a_silent_inverter_gives_an_empty_incomplete_poll(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport: Any = make_rs485(monkeypatch, FakePort(), timeout="0.05")
    transport._start_cycle_tracking()
    assert transport.read_data() == {}
    assert transport.get_cycle_result().is_complete is False


def test_a_reply_from_another_inverter_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port: FakePort = InverterPort(
        responder=lambda request: reply_frame(2, INVERTER).encode("ascii")
    )
    transport: Any = make_rs485(monkeypatch, port, timeout="0.05")
    assert transport.read_data() == {}


def test_a_corrupt_reply_is_rejected_unless_checksums_are_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def corrupt(request: bytes) -> bytes | None:
        reply: bytes | None = inverter()(request)
        return reply.replace(b"UL1=A01", b"UL1=A02") if reply else None

    strict: dict[str, Any] = make_rs485(
        monkeypatch, InverterPort(responder=corrupt), timeout="0.05"
    ).read_data()
    assert "grid_voltage" not in strict, (
        "the query whose reply was corrupted is dropped"
    )
    assert strict["clock_hour"] == 9, "the queries whose replies were intact are kept"
    tolerant: Any = make_rs485(
        monkeypatch,
        InverterPort(responder=corrupt),
        timeout="0.05",
        ignore_checksum_errors="true",
    )
    assert approx(tolerant.read_data()["grid_voltage"], 256.2)


def test_two_inverters_share_one_bus_by_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    second_values: dict[str, str] = {**INVERTER, "UL1": "9C4", "KT0": "1"}

    def bus(request: bytes) -> bytes | None:
        return inverter(1)(request) or inverter(2, second_values)(request)

    port: FakePort = InverterPort(responder=bus)
    first: Any = make_rs485(monkeypatch, port, address="1")
    second: Any = serial_maxcomm(
        DummySettings(
            port="/dev/ttyUSB0", protocol_version=PROTOCOL, timeout="0.3", address="2"
        )
    )  # type: ignore[arg-type]
    second._log = MagicMock()
    assert approx(first.read_data()["grid_voltage"], 256.1)
    assert approx(second.read_data()["grid_voltage"], 250.0)
    assert second.read_data()["energy_total"] == 1


def test_the_rs485_transport_is_built_on_the_frame_family() -> None:
    assert issubclass(serial_maxcomm, serial_base)
    assert serial_maxcomm.SOI == b"{"
    assert serial_maxcomm.EOI == b"}"
    assert serial_maxcomm.LISTEN_ONLY is False
    assert serial_maxcomm.FRAME_BRACES is False


# --------------------------------------------------------------------------- #
# TCP                                                                         #
# --------------------------------------------------------------------------- #


def test_the_frame_finder_joins_slices_and_skips_noise() -> None:
    frame: bytes = PUBLISHED_REPLY.encode("ascii")
    buffer: bytearray = bytearray()
    found: list[bytes | None] = []
    for start in range(0, len(frame), 9):
        buffer += (b"\x00\xffjunk" if start == 0 else b"") + frame[start : start + 9]
        found.append(serial_network_maxcomm.extract_frame(buffer))
    assert found[:-1] == [None] * (len(found) - 1)
    assert found[-1] == frame
    assert buffer == bytearray()


def test_the_frame_finder_resynchronizes_on_a_new_opening_brace() -> None:
    buffer: bytearray = bytearray(b"{01;FB;" + PUBLISHED_REPLY.encode("ascii"))
    assert serial_network_maxcomm.extract_frame(buffer) == PUBLISHED_REPLY.encode(
        "ascii"
    )


def test_two_frames_in_one_read_come_out_one_at_a_time() -> None:
    frame: bytes = PUBLISHED_REPLY.encode("ascii")
    buffer: bytearray = bytearray(frame + frame)
    assert serial_network_maxcomm.extract_frame(buffer) == frame
    assert serial_network_maxcomm.extract_frame(buffer) == frame
    assert serial_network_maxcomm.extract_frame(buffer) is None


def test_a_full_tcp_poll_of_a_simulated_inverter(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(responder=inverter(), slice_size=11)
    transport: Any = make_tcp(monkeypatch, server)
    out: dict[str, Any] = transport.read_data()

    assert approx(out["grid_voltage"], 256.1)
    assert out["status_desc"] == "Mains operation"
    assert out["energy_total"] == 45654
    assert all(
        request.startswith(b"{FB;01;") and request.endswith(b"}")
        for request in server.requests
    )
    assert serial_network_maxcomm.DEFAULT_PORT == 12345


def test_an_unasked_frame_from_another_inverter_does_not_confuse_the_poll(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    pushed: bytes = reply_frame(2, {"UL1": "9C4"}).encode("ascii")
    server: FakeSerialServer = serial_server(responder=inverter(), pushed=pushed)
    out: dict[str, Any] = make_tcp(monkeypatch, server).read_data()
    assert approx(out["grid_voltage"], 256.1)


def test_a_tcp_inverter_that_does_not_answer_gives_nothing(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    transport: Any = make_tcp(
        monkeypatch, serial_server(responder=lambda request: None), timeout="0.2"
    )
    assert transport.read_data() == {}


def test_the_network_transport_declares_its_defaults() -> None:
    assert serial_network_maxcomm.FRAME_BRACES is True
    assert serial_network_maxcomm.MAX_ADDRESS == 255
    assert serial_network_maxcomm.transport_type == "scraper"
    assert serial_maxcomm.transport_type == "scraper"


def test_the_protocol_json_is_valid_and_names_both_code_tables() -> None:
    settings: dict[str, Any] = json.loads(
        (REPO / "protocols" / "solarmax" / f"{PROTOCOL}.json").read_text(
            encoding="utf-8"
        )
    )
    assert settings["register_key_type"] == "text"
    assert settings["status_codes"]["20008"] == "Mains operation"
    assert settings["alarm_codes"]["b3"] == "Midpoint earth fuse failure"
    assert settings["inverter_type_codes"]["20040"] == "SolarMax 6000S"
