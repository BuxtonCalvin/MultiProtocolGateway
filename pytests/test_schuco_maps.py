# Description: The Schüco SGI map and the serial_kaco transport decode Kaco standard protocol replies captured from real inverters.
# File: test_schuco_maps.py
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
The reply bytes are captures of Kaco Powador 6400xi units published with g4bri3lDev/kaco-rs485 (Apache-2.0).
Schüco SGI inverters are built like Kaco inverters; no Schüco capture is public.
"""

from __future__ import annotations

import logging
import socket
import threading
from typing import cast

import pytest

from classes.protocol_settings import protocol_settings
from classes.transports.serial_kaco import kaco_codec, serial_kaco
from classes.transports.serial_network import serial_network_client
from classes.transports.serial_network_kaco import serial_network_kaco
from pytests.conftest import approx

PROTOCOL: str = "schuco_whitelabeled"

REPLIES: dict[str, bytes] = {
    "0": bytes.fromhex(
        "0a2a30313020202034203339382e352020302e3536202020323233203233302e302020302e3932202020"
        "31393920203239202020393736312097203634303078690d"
    ),
    "3": bytes.fromhex(
        "0a2020333032382020393736312020393532333220203935323332202020202031313a31342020373338"
        "38383a3034202037333838383a30340d"
    ),
    "8": bytes.fromhex("0a2a303138204b3232322e3336444520363831370d"),
    "9": bytes.fromhex("0a2a3031392036343030786920af0d"),
}


class _ReplayKaco(serial_kaco):
    """serial_kaco with the wire replaced by captured replies and no port behind it."""

    def __init__(self, settings: protocol_settings) -> None:
        self.protocolSettings = settings
        self.address = 1
        self.ignore_checksum_errors = False
        self._log = logging.getLogger(__name__)
        self._startup_payloads: dict[int, bytes] = {}
        self._static_names: set[str] = set()

    def _exchange(self, command: int, info: bytes = b"") -> bytes | None:
        return REPLIES[chr(command)]

    def poll(self) -> list[int]:
        return self._poll_commands()

    def startup(self) -> set[int]:
        return self._startup_commands()

    def cycle(self) -> dict[str, int | float | str]:
        raw: dict[int, bytes] = {
            command: cast(bytes, self._read_command(command)) for command in self.poll()
        }
        return self._process_raw(raw)


def _transport() -> _ReplayKaco:
    logging.disable(logging.CRITICAL)
    try:
        return _ReplayKaco(protocol_settings(PROTOCOL))
    finally:
        logging.disable(logging.NOTSET)


def test_captured_replies_decode() -> None:
    values: dict[str, int | float | str] = _transport().cycle()

    assert values["inverter_type"] == "6400xi"
    assert values["firmware_version"] == "K222.36DE 6817"
    assert values["status"] == 4
    assert values["status_desc"] == "MPP tracking"
    assert values["pv1_voltage"] == approx(398.5)
    assert values["pv1_current"] == approx(0.56)
    assert values["pv1_power"] == 223
    assert values["grid_voltage"] == approx(230.0)
    assert values["grid_current"] == approx(0.92)
    assert values["ac_power"] == 199
    assert values["inverter_temperature"] == 29
    assert values["daily_energy"] == 9761
    assert values["daily_peak_power"] == 3028
    assert values["total_energy"] == 95232
    assert values["total_operating_time"] == "73888:04"


def test_identification_commands_are_startup_only() -> None:
    transport: _ReplayKaco = _transport()

    assert transport.startup() == {ord("8"), ord("9")}
    assert sorted(transport.poll()) == [ord(c) for c in "0389"]


def test_request_frame() -> None:
    assert kaco_codec.build_request(1, "0") == b"#010\r"
    assert kaco_codec.build_request(12, "9") == b"#129\r"


@pytest.mark.parametrize("index", [10, 57])
def test_corrupted_measurement_reply_is_rejected(index: int) -> None:
    raw: bytearray = bytearray(REPLIES["0"])
    raw[index] ^= 0x01

    assert kaco_codec.parse_reply(bytes(raw), "0") is None


def test_reply_from_another_inverter_is_ignored() -> None:
    transport: _ReplayKaco = _transport()
    transport.address = 2

    assert transport.decode_frame(REPLIES["0"], "0") is None


def test_command_3_accepts_the_documented_header() -> None:
    raw: bytes = b"\n*013 " + REPLIES["3"][1:].lstrip()

    parsed: tuple[int | None, list[str]] | None = kaco_codec.parse_reply(raw, "3")

    assert parsed is not None
    assert parsed[0] == 1
    assert parsed[1][3] == "95232"


def test_partial_measurement_reply_is_not_complete() -> None:
    assert not kaco_codec.is_complete(REPLIES["0"][:57], "0")
    assert kaco_codec.is_complete(REPLIES["0"], "0")


@pytest.mark.parametrize("command", ["0", "3", "8", "9"])
def test_network_frame_finder_joins_slices_and_skips_noise(command: str) -> None:
    buffer: bytearray = bytearray(b"#010\r")  # an echoed request is noise
    frames: list[bytes] = []
    for byte in REPLIES[command]:
        buffer.append(byte)
        frame: bytes | None = serial_network_kaco.extract_frame(buffer)
        if frame is not None:
            frames.append(frame)

    assert frames == [REPLIES[command]]


@pytest.mark.parametrize("checksum", [0x0D, 0x0A])
def test_network_frame_is_not_cut_at_a_checksum_of_cr_or_lf(checksum: int) -> None:
    raw: bytearray = bytearray(REPLIES["0"])
    raw[kaco_codec.CMD0_CHECKSUM_OFFSET] = checksum

    assert serial_network_kaco.extract_frame(bytearray(raw)) == bytes(raw)
    assert not kaco_codec.is_complete(bytes(raw[:58]), "0")
    assert kaco_codec.is_complete(bytes(raw), "0")


def test_network_client_reads_every_reply_over_tcp() -> None:
    server: socket.socket = socket.create_server(("127.0.0.1", 0))
    port: int = server.getsockname()[1]

    def serve() -> None:
        connection, _address = server.accept()
        with connection:
            for _ in REPLIES:
                request: bytes = connection.recv(16)
                reply: bytes = REPLIES[request[3:4].decode("ascii")]
                connection.sendall(reply[:7])
                connection.sendall(reply[7:])

    thread: threading.Thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    client: serial_network_client = serial_network_client(
        "127.0.0.1", port, "tcp", serial_network_kaco.extract_frame
    )
    try:
        client.connect()
        for command, expected in REPLIES.items():
            client.write(kaco_codec.build_request(1, command))
            assert client.read() == expected
    finally:
        client.close()
        server.close()
        thread.join(timeout=5)
