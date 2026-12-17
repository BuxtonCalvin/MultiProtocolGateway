# Description: Unit tests for gateway startup: the web UI must not wait for transports to connect
# File: test_gateway_startup.py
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

"""Tests for the startup split in Protocol_Gateway / GatewayManager.

A scraper whose device does not answer can keep transport.connect() busy for minutes. These tests pin down that
building a gateway no longer connects anything, that GatewayManager.start() returns while connects are still in
flight (so main() can start the web UI), and that a stop during startup is honored.
"""

from __future__ import annotations

import sys
import threading
import types
from collections.abc import Iterator
from configparser import ConfigParser
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from classes.transports.transport_base import transport_base
from defs.common import TransportSettings
from protocol_gateway import GatewayManager, Protocol_Gateway

WAIT_SECONDS: float = 5.0
STUB_MODULE: str = "classes.transports.stub_startup_transport"


@dataclass
class StubState:
    """What the stub transports did, shared between the test and the transports it builds."""

    connect_order: list[str] = field(default_factory=lambda: [])
    started: dict[str, threading.Event] = field(default_factory=lambda: {})
    gates: dict[str, threading.Event] = field(default_factory=lambda: {})
    failing: set[str] = field(default_factory=lambda: set())
    first_read: dict[str, threading.Event] = field(default_factory=lambda: {})
    wired: list[tuple[str, str, bool]] = field(default_factory=lambda: [])
    """(transport whose init_bridge ran, the transport it was given, whether that transport had connected yet)"""


STATE: StubState = StubState()


class stub_startup_transport(transport_base):  # noqa: N801 - the gateway looks the class up by module name
    """A transport whose connect() can be held open by the test, or made to fail.

    A section with an ``endpoint`` key is a scraper on that bus (its scrape_target is ``<endpoint>:stub:<name>``);
    a section without one is a bridge.
    """

    def __init__(self, settings: TransportSettings) -> None:
        super().__init__(settings)
        self._endpoint: str = settings.get("endpoint", "")
        self.protocol_version = "stub"

    @property
    def scrape_target(self) -> str:
        return f"{self._endpoint}:stub:{self.transport_name}" if self._endpoint else ""

    def read_group_data(self, members: list[transport_base]) -> dict[str, int | float | str]:
        STATE.first_read.setdefault(self.transport_name, threading.Event()).set()
        return {}

    def read_data(self) -> dict[str, int | float | str]:
        STATE.first_read.setdefault(self.transport_name, threading.Event()).set()
        return {}

    def init_bridge(self, from_transport: transport_base) -> None:
        STATE.wired.append((self.transport_name, from_transport.transport_name, from_transport.connected))

    def connect(self) -> bool | None:
        name: str = self.transport_name
        STATE.connect_order.append(name)
        STATE.started.setdefault(name, threading.Event()).set()
        gate: threading.Event | None = STATE.gates.get(name)
        if gate is not None:
            gate.wait(timeout=WAIT_SECONDS)
        if name in STATE.failing:
            msg: str = f"{name} refused to connect"
            raise RuntimeError(msg)
        self.connected = True
        return True


def _quiet_logging(cls: type[Protocol_Gateway], cfg: ConfigParser, base_dir: Path) -> Path:
    """Stand-in for Protocol_Gateway._setup_logging: no global handlers, just the path."""
    return base_dir / "MPG.log"


def _no_messaging(cls: type[Protocol_Gateway], cfg: ConfigParser) -> None:
    """Stand-in for Protocol_Gateway._setup_messaging: nothing to notify in a unit test."""


@pytest.fixture
def stub_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[StubState]:
    """Register the stub transport module and silence logging/messaging setup for one test."""
    STATE.connect_order.clear()
    STATE.started.clear()
    STATE.gates.clear()
    STATE.failing.clear()
    STATE.first_read.clear()
    STATE.wired.clear()
    module: types.ModuleType = types.ModuleType(STUB_MODULE)
    setattr(module, "stub_startup_transport", stub_startup_transport)
    monkeypatch.setitem(sys.modules, STUB_MODULE, module)
    monkeypatch.setattr(Protocol_Gateway, "_setup_logging", classmethod(_quiet_logging))
    monkeypatch.setattr(Protocol_Gateway, "_setup_messaging", classmethod(_no_messaging))
    yield STATE
    for gate in STATE.gates.values():
        gate.set()  # never leave a connect thread parked


def _write_config(tmp_path: Path, transport_names: list[str]) -> Path:
    """A config with one stub transport section per name (read_interval 0, so nothing is scheduled)."""
    lines: list[str] = ["[general]", "read_mode = sequential", ""]
    for name in transport_names:
        lines += [f"[transport.{name}]", "transport = stub_startup_transport", "read_interval = 0", ""]
    config: Path = tmp_path / "config.cfg"
    config.write_text("\n".join(lines), encoding="utf-8")
    return config


def _write_sections(tmp_path: Path, read_mode: str, sections: dict[str, dict[str, str]]) -> Path:
    """A config with one stub section per name; ``sections`` maps a name to its extra keys (endpoint, bridges, ...)."""
    lines: list[str] = ["[general]", f"read_mode = {read_mode}", ""]
    for name, keys in sections.items():
        lines += [f"[transport.{name}]", "transport = stub_startup_transport"]
        lines += [f"{key} = {value}" for key, value in keys.items()]
        lines.append("")
    config: Path = tmp_path / "config.cfg"
    config.write_text("\n".join(lines), encoding="utf-8")
    return config


def test_constructing_a_gateway_without_connect_connects_nothing(stub_environment: StubState, tmp_path: Path) -> None:
    """connect=False builds the transport objects only; connect_transports() then does the connecting."""
    config: Path = _write_config(tmp_path, ["a", "b"])

    gateway: Protocol_Gateway = Protocol_Gateway(str(config), connect=False)
    assert stub_environment.connect_order == []

    gateway.connect_transports()
    assert stub_environment.connect_order == ["transport.a", "transport.b"]


def test_constructing_a_gateway_still_connects_by_default(stub_environment: StubState, tmp_path: Path) -> None:
    """The reload paths build gateways with the default arguments and rely on them coming back connected."""
    config: Path = _write_config(tmp_path, ["a"])

    Protocol_Gateway(str(config))

    assert stub_environment.connect_order == ["transport.a"]


def test_manager_start_returns_while_a_transport_is_still_connecting(stub_environment: StubState, tmp_path: Path) -> None:
    """start() must hand control back (so the web UI can start) even though a connect() is still blocked."""
    config: Path = _write_config(tmp_path, ["slow"])
    gate: threading.Event = threading.Event()
    stub_environment.gates["transport.slow"] = gate
    manager: GatewayManager = GatewayManager(str(config), config)
    started: list[Protocol_Gateway] = []

    caller: threading.Thread = threading.Thread(target=lambda: started.append(manager.start()), daemon=True)
    caller.start()
    caller.join(timeout=WAIT_SECONDS)

    try:
        assert not caller.is_alive(), "GatewayManager.start() blocked on a transport that is still connecting"
        assert stub_environment.started.setdefault("transport.slow", threading.Event()).wait(timeout=WAIT_SECONDS)
        assert manager.current is started[0]
        assert manager.status is not None
        assert manager.status.ok is True
    finally:
        gate.set()
        manager.stop()


def test_stop_during_startup_skips_remaining_connects_and_polling(stub_environment: StubState, tmp_path: Path) -> None:
    """A stop requested while the first connect() is still blocked is honored as soon as it returns."""
    config: Path = _write_config(tmp_path, ["first", "second"])
    gate: threading.Event = threading.Event()
    stub_environment.gates["transport.first"] = gate
    manager: GatewayManager = GatewayManager(str(config), config)
    gateway: Protocol_Gateway = manager.start()
    assert stub_environment.started.setdefault("transport.first", threading.Event()).wait(timeout=WAIT_SECONDS)

    assert gateway.stop(timeout=0.2) is False  # still busy connecting; stop reports that honestly
    gate.set()

    assert gateway.stop(timeout=WAIT_SECONDS) is True
    assert stub_environment.connect_order == ["transport.first"]


def test_a_connect_failure_at_startup_is_reported_as_fatal(stub_environment: StubState, tmp_path: Path) -> None:
    """The web UI is up by then, so the failure shows in the gateway status instead of dying with the thread."""
    config: Path = _write_config(tmp_path, ["broken"])
    stub_environment.failing.add("transport.broken")
    manager: GatewayManager = GatewayManager(str(config), config)

    manager.start()
    assert stub_environment.started.setdefault("transport.broken", threading.Event()).wait(timeout=WAIT_SECONDS)
    deadline: threading.Event = threading.Event()
    for _ in range(100):
        if manager.status is not None and not manager.status.ok:
            break
        deadline.wait(timeout=0.05)

    assert manager.status is not None
    assert manager.status.ok is False
    assert manager.status.fatal is True
    assert "transport.broken" in manager.status.message or "refused to connect" in manager.status.message


def test_bridges_connect_before_scrapers_regardless_of_config_order(stub_environment: StubState, tmp_path: Path) -> None:
    """A slow scraper listed first must not keep a bridge (a section with no endpoint) waiting behind it."""
    config: Path = _write_sections(tmp_path, "sequential", {
        "scraper_one": {"endpoint": "bus1", "read_interval": "15"},
        "bridge_one": {"read_interval": "0"},
        "scraper_two": {"endpoint": "bus2", "read_interval": "15"},
        "bridge_two": {"read_interval": "0"},
    })

    Protocol_Gateway(str(config))

    assert stub_environment.connect_order == [
        "transport.bridge_one", "transport.bridge_two", "transport.scraper_one", "transport.scraper_two",
    ]


@pytest.mark.parametrize("read_mode", ["concurrent", "interleaved", "sequential"])
def test_blocked_scraper_does_not_delay_another_scrapers_first_read(
    stub_environment: StubState, tmp_path: Path, read_mode: str,
) -> None:
    """In every read mode, a scraper stuck in connect() leaves a scraper on another bus free to connect and read."""
    config: Path = _write_sections(tmp_path, read_mode, {
        "slow": {"endpoint": "busA", "read_interval": "1"},
        "fast": {"endpoint": "busB", "read_interval": "1"},
    })
    gate: threading.Event = threading.Event()
    stub_environment.gates["transport.slow"] = gate
    manager: GatewayManager = GatewayManager(str(config), config)
    manager.start()

    try:
        assert stub_environment.first_read.setdefault("transport.fast", threading.Event()).wait(timeout=WAIT_SECONDS)
        assert stub_environment.started.setdefault("transport.slow", threading.Event()).is_set()
        assert not stub_environment.first_read.get("transport.slow", threading.Event()).is_set()

        gate.set()  # the stuck device finally answers: it is then read like any other
        assert stub_environment.first_read.setdefault("transport.slow", threading.Event()).wait(timeout=WAIT_SECONDS)
    finally:
        gate.set()
        manager.stop()


def test_scrapers_on_one_bus_connect_one_after_another(stub_environment: StubState, tmp_path: Path) -> None:
    """Two sections that share a bus (one cached client, one RS485 line) never connect at the same moment."""
    config: Path = _write_sections(tmp_path, "concurrent", {
        "first": {"endpoint": "shared", "read_interval": "1"},
        "second": {"endpoint": "shared", "read_interval": "1"},
    })
    gate: threading.Event = threading.Event()
    stub_environment.gates["transport.first"] = gate
    manager: GatewayManager = GatewayManager(str(config), config)
    manager.start()

    try:
        assert stub_environment.started.setdefault("transport.first", threading.Event()).wait(timeout=WAIT_SECONDS)
        threading.Event().wait(timeout=0.3)
        assert "transport.second" not in stub_environment.started or not stub_environment.started.setdefault("transport.second", threading.Event()).is_set()

        gate.set()
        assert stub_environment.started.setdefault("transport.second", threading.Event()).wait(timeout=WAIT_SECONDS)
    finally:
        gate.set()
        manager.stop()


def test_each_scraper_is_wired_to_its_bridge_after_its_own_connect(stub_environment: StubState, tmp_path: Path) -> None:
    """init_bridge() uses what connect() discovers, so it must run only once that scraper has finished connecting."""
    config: Path = _write_sections(tmp_path, "concurrent", {
        "scraper": {"endpoint": "bus", "read_interval": "1", "bridge": "transport.sink"},
        "sink": {"read_interval": "0"},
    })

    Protocol_Gateway(str(config))

    assert ("transport.sink", "transport.scraper", True) in stub_environment.wired
    assert ("transport.scraper", "transport.sink", True) in stub_environment.wired


def test_stop_waits_for_a_scraper_that_is_still_connecting(stub_environment: StubState, tmp_path: Path) -> None:
    """stop() reports failure, and closes nothing, while a startup connect thread is still running."""
    config: Path = _write_sections(tmp_path, "concurrent", {"slow": {"endpoint": "bus", "read_interval": "1"}})
    gate: threading.Event = threading.Event()
    stub_environment.gates["transport.slow"] = gate
    manager: GatewayManager = GatewayManager(str(config), config)
    gateway: Protocol_Gateway = manager.start()
    assert stub_environment.started.setdefault("transport.slow", threading.Event()).wait(timeout=WAIT_SECONDS)

    assert gateway.stop(timeout=0.3) is False
    gate.set()

    assert gateway.stop(timeout=WAIT_SECONDS) is True
