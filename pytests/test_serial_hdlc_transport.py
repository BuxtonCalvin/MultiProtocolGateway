# Description: Tests for the HDLC framing family of serial transports (flags, byte stuffing, FCS-16, echo suppression).
# File: test_serial_hdlc_transport.py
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
Unit tests for classes.transports.serial_hdlc_transport.

The vectors are worked examples from Danfoss "ComLynx and EtherLynx User Guide" (L00410320-04_01), chapter 4: the ping
and node information requests, a request with a documented checksum, and the byte stuffing example.  The client is
tested through the real serial_hdlc_client against the shared FakePort, so there is no hardware.
"""

from __future__ import annotations

import pytest
from serial_support import FakePort, install_serial_layer

from classes.transports.serial_hdlc_transport import (
    ESCAPE,
    FCS_GOOD,
    FLAG,
    calculate_fcs,
    fcs16,
    serial_hdlc_client,
    stuff,
    unstuff,
)

# --- vectors from the ComLynx guide -------------------------------------------------------------------------
PING_NETWORK_1: bytes = bytes.fromhex("7EFF0300021FFF00153B3F7E")
PING_NETWORK_1_SUBNET_1: bytes = bytes.fromhex("7EFF03000211FF001579917E")
NODE_INFORMATION_REQUEST: bytes = bytes.fromhex(
    "7EFF03000212031D13" + "FF" * 29 + "C9357E"
)
PARAMETER_REQUEST: bytes = bytes.fromhex("7EFF03000212030A01C804D0010280000000008EE77E")
STUFFING_EXAMPLE: bytes = bytes.fromhex("7EFF0300027D5D7D5E001599C97E")
""" content 0xFF 0x03 0x00 0x02 0x7D 0x7E 0x00 0x15 with FCS 0x99 0xC9, as it goes on the wire """
STUFFING_CONTENT: bytes = bytes.fromhex("FF0300027D7E0015")


def content_of(wire: bytes) -> bytes:
    """The message content of a documented frame: no flags, no stuffing, no FCS."""
    unstuffed: bytes | None = unstuff(wire[1:-1])
    assert unstuffed is not None
    return unstuffed[:-2]


def frame_of(content: bytes) -> bytes:
    """A frame built independently of the client."""
    return bytes([FLAG]) + stuff(content + calculate_fcs(content)) + bytes([FLAG])


def make_client(
    monkeypatch: pytest.MonkeyPatch,
    port: FakePort | None = None,
    timeout: float = 0.05,
    max_frame: int = 261,
) -> serial_hdlc_client:
    install_serial_layer(monkeypatch, port)
    client: serial_hdlc_client = serial_hdlc_client("/dev/ttyUSB0", 19200, max_frame)
    client.timeout = timeout
    return client


# --------------------------------------------------------------------------- #
# FCS and byte stuffing                                                       #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "wire",
    [
        PING_NETWORK_1,
        PING_NETWORK_1_SUBNET_1,
        NODE_INFORMATION_REQUEST,
        PARAMETER_REQUEST,
        STUFFING_EXAMPLE,
    ],
)
def test_the_guides_frames_carry_a_valid_fcs(wire: bytes) -> None:
    unstuffed: bytes | None = unstuff(wire[1:-1])
    assert unstuffed is not None
    assert fcs16(unstuffed) == FCS_GOOD


@pytest.mark.parametrize(
    ("wire", "fcs"),
    [
        (PING_NETWORK_1, "3b3f"),
        (PING_NETWORK_1_SUBNET_1, "7991"),
        (NODE_INFORMATION_REQUEST, "c935"),
        (PARAMETER_REQUEST, "8ee7"),
        (STUFFING_EXAMPLE, "99c9"),
    ],
)
def test_the_fcs_is_calculated_low_byte_first(wire: bytes, fcs: str) -> None:
    assert calculate_fcs(content_of(wire)).hex() == fcs


def test_the_fcs_table_matches_the_published_start_of_the_ppp_table() -> None:
    """RFC 1662 and the guide's appendix B list 0x0000, 0x1189, 0x2312, 0x329b, ... as the first entries."""
    from classes.transports.serial_hdlc_transport import FCS_TABLE

    assert FCS_TABLE[:4] == (0x0000, 0x1189, 0x2312, 0x329B)
    assert FCS_TABLE[255] == 0x0F78


def test_byte_stuffing_matches_the_guides_example() -> None:
    assert stuff(STUFFING_CONTENT) == bytes.fromhex("FF0300027D5D7D5E0015")
    assert unstuff(stuff(STUFFING_CONTENT)) == STUFFING_CONTENT


def test_stuffing_round_trips_every_byte_value() -> None:
    everything: bytes = bytes(range(256))
    stuffed: bytes = stuff(everything)
    assert FLAG not in stuffed, "a stuffed message never contains the flag"
    assert unstuff(stuffed) == everything


def test_a_dangling_escape_is_not_a_frame() -> None:
    assert unstuff(bytes([0x01, ESCAPE])) is None


# --------------------------------------------------------------------------- #
# the client: writing                                                         #
# --------------------------------------------------------------------------- #


def test_write_adds_the_fcs_the_stuffing_and_the_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port: FakePort = FakePort()
    client: serial_hdlc_client = make_client(monkeypatch, port)
    for wire in (
        PING_NETWORK_1,
        NODE_INFORMATION_REQUEST,
        PARAMETER_REQUEST,
        STUFFING_EXAMPLE,
    ):
        client.write(content_of(wire))
        assert port.written[-1] == wire


# --------------------------------------------------------------------------- #
# the client: reading                                                         #
# --------------------------------------------------------------------------- #


def test_read_returns_the_content_without_flags_stuffing_or_fcs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client: serial_hdlc_client = make_client(
        monkeypatch, FakePort(chunks=[STUFFING_EXAMPLE])
    )
    assert client.read() == STUFFING_CONTENT


def test_a_frame_arriving_a_byte_at_a_time_is_assembled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client: serial_hdlc_client = make_client(
        monkeypatch, FakePort(chunks=[bytes([b]) for b in PARAMETER_REQUEST])
    )
    assert client.read() == content_of(PARAMETER_REQUEST)


def test_noise_ahead_of_the_frame_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    client: serial_hdlc_client = make_client(
        monkeypatch, FakePort(chunks=[b"\x00\x13\x37" + PING_NETWORK_1])
    )
    assert client.read() == content_of(PING_NETWORK_1)


def test_two_flags_between_frames_do_not_produce_an_empty_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A frame that ends in a flag followed by a frame that starts with one is the guide's usual picture: 0x7E 0x7E."""
    client: serial_hdlc_client = make_client(
        monkeypatch, FakePort(chunks=[PING_NETWORK_1 + PING_NETWORK_1_SUBNET_1])
    )
    assert client.read() == content_of(PING_NETWORK_1)
    assert client.read(reset_buffer=False) == content_of(PING_NETWORK_1_SUBNET_1)


def test_one_shared_flag_between_frames_also_works(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shared: bytes = PING_NETWORK_1 + PING_NETWORK_1_SUBNET_1[1:]
    client: serial_hdlc_client = make_client(monkeypatch, FakePort(chunks=[shared]))
    assert client.read() == content_of(PING_NETWORK_1)
    assert client.read(reset_buffer=False) == content_of(PING_NETWORK_1_SUBNET_1)


def test_a_frame_with_a_wrong_fcs_is_discarded_and_the_next_one_returned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corrupted: bytearray = bytearray(PING_NETWORK_1)
    corrupted[8] ^= 0x01
    client: serial_hdlc_client = make_client(
        monkeypatch, FakePort(chunks=[bytes(corrupted) + PING_NETWORK_1_SUBNET_1])
    )
    assert client.read() == content_of(PING_NETWORK_1_SUBNET_1)
    assert client.fcs_errors == 1


def test_a_lone_corrupt_frame_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    corrupted: bytearray = bytearray(PING_NETWORK_1)
    corrupted[2] ^= 0x10
    client: serial_hdlc_client = make_client(
        monkeypatch, FakePort(chunks=[bytes(corrupted)])
    )
    assert client.read() is None
    assert client.fcs_errors == 1


def test_an_incomplete_frame_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    client: serial_hdlc_client = make_client(
        monkeypatch, FakePort(chunks=[PING_NETWORK_1[:-3]])
    )
    assert client.read() is None


def test_silence_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    assert make_client(monkeypatch).read() is None


def test_the_echo_of_what_was_just_written_is_not_the_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Half-duplex RS485 adapters often echo the transmitter. The echo is dropped and the reply returned."""
    reply: bytes = frame_of(bytes.fromhex("FF03120300020095"))

    def echo_then_reply(written: bytes) -> bytes:
        return written + reply

    client: serial_hdlc_client = make_client(
        monkeypatch, FakePort(responder=echo_then_reply)
    )
    client.write(content_of(PING_NETWORK_1))
    assert client.read(reset_buffer=False) == content_of(reply)


def test_an_echo_with_no_reply_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    client: serial_hdlc_client = make_client(
        monkeypatch, FakePort(responder=lambda written: written)
    )
    client.write(content_of(PING_NETWORK_1))
    assert client.read(reset_buffer=False) is None, (
        "an inverter that is asleep leaves only the echo"
    )


def test_a_frame_longer_than_the_limit_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    long_frame: bytes = frame_of(bytes(40))
    client: serial_hdlc_client = make_client(
        monkeypatch, FakePort(chunks=[long_frame + PING_NETWORK_1]), max_frame=20
    )
    assert client.read() == content_of(PING_NETWORK_1)


def test_the_signature_is_the_frame_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    assert make_client(monkeypatch, max_frame=100).signature == (100,)


def test_close_releases_the_port_and_is_repeatable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port: FakePort = FakePort()
    client: serial_hdlc_client = make_client(monkeypatch, port)
    client.close()
    client.close()
    assert port.close_calls == 1
