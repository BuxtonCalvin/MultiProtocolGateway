# Description: Shared pytest fixtures for MultiProtocolGateway unit tests.
# File: conftest.py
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

"""Shared pytest fixtures for MultiProtocolGateway unit tests."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest

if TYPE_CHECKING:
    from network_support import Responder, ServerFactory

PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
PYTESTS_DIR: Path = Path(__file__).resolve().parent
if str(PYTESTS_DIR) not in sys.path:
    sys.path.insert(0, str(PYTESTS_DIR))  # lets tests import shared helper modules such as discovery_helpers


def pytest_configure(config: pytest.Config) -> None:
    """Break circular imports by pre-initializing protocol_settings with a mocked sub-dependency."""
    import importlib
    import sys
    import types
    # ugly hack to break circular imports between protocol_settings and eg4_metadata
    # 1. Create a fake empty module for eg4_metadata and put it in Python's cache.
    # This prevents protocol_settings from jumping into the real eg4_metadata too early.
    fake_eg4 = types.ModuleType("classes.eg4_metadata")
    sys.modules["classes.eg4_metadata"] = fake_eg4

    # 2. Now import protocol_settings. It will hit our fake_eg4 and load completely,
    # registering Data_Type, Registry_Type, and everything else in memory.
    importlib.import_module("classes.protocol_settings")

    # 3. Clean up our hack: Remove the fake module from the cache so Python can
    # load the real eg4_metadata properly with all its dependencies.
    del sys.modules["classes.eg4_metadata"]
    importlib.import_module("classes.eg4_metadata")



class DummySettings:
    """Small TransportSettings-compatible test double."""

    def __init__(self, name: str = "transport.test", **values: Any) -> None:
        self.name: str = name
        self.values: dict[str, Any] = values

    def _first_key(self, option: str | list[str]) -> str:
        if isinstance(option, list):
            for key in option:
                if key in self.values:
                    return key
            return option[0]
        return option

    def get(self, option: str | list[str], fallback: Any = None, **kwargs: Any) -> Any:
        return self.values.get(self._first_key(option), fallback)

    def getint(self, option: str | list[str], fallback: Any = None, **kwargs: Any) -> int:
        return int(self.get(option, fallback))

    def getfloat(self, option: str | list[str], fallback: Any = None, **kwargs: Any) -> float:
        return float(self.get(option, fallback))

    def getboolean(self, option: str | list[str], fallback: Any = None, **kwargs: Any) -> bool:
        raw = self.get(option, fallback)
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in {"1", "true", "yes", "on", "enabled", "enable"}

    def __contains__(self, key: object) -> bool:
        return key in self.values

    def __getitem__(self, key: str) -> Any:
        return self.values[key]


@pytest.fixture
def dummy_settings() -> type[DummySettings]:
    """Return the reusable TransportSettings test double class."""
    return DummySettings

def approx(expected: float, rel: float | None = None, abs: float | None = None) -> float:
    """Typed wrapper around pytest.approx for strict type checker."""
    return cast(float, pytest.approx(expected, rel=rel, abs=abs))  # pyright: ignore[reportUnknownMemberType]


@pytest.fixture
def serial_server() -> Iterator[ServerFactory]:
    """
    Factory for the fake serial servers of network_support (a real loopback TCP or UDP socket with a device behind
    it): serial_server(responder=..., slice_size=...) returns one, and every server made is closed at teardown.
    """
    from network_support import FakeSerialServer

    made: list[FakeSerialServer] = []

    def factory(
        responder: Responder | None = None,
        slice_size: int = 0,
        pushed: bytes = b"",
        protocol: str = "tcp",
        port: int = 0,
    ) -> FakeSerialServer:
        server: FakeSerialServer = FakeSerialServer(responder, slice_size, pushed, protocol, port)
        made.append(server)
        return server

    try:
        yield factory
    finally:
        for server in made:
            server.close()
