# Description: Scenario run in a fresh process by test_protocol_replacement_notice_app.py: boots the real web app with a pending notice.
# File: notice_app_scenario.py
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

"""Not a test module (it is not collected).  Usage: ``python pytests/notice_app_scenario.py <work folder>``.

The full web app can only be started once per process: its logging listener is shared, so a second start-up in the same process makes the
first test's tear-down fail.  Two test modules boot the app, so this one runs its scenario in a subprocess of its own.  It starts the app on
a config folder holding a pending "protocol maps replaced" notice, walks through what a user would see, and prints the observations as one
JSON object on the last line of standard output.
"""

# pyright: strict

from __future__ import annotations

import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

REPO: Path = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from classes.WebServer import main as web_main  # noqa: E402
from classes.WebServer import transport_registry as tr  # noqa: E402
from classes.WebServer.services.protocol_service import (  # noqa: E402
    announce_replacement_on_startup,
    replacement_backup_root,
    replacement_notice_path,
)

WEBSERVER_DIR: Path = REPO / "classes" / "WebServer"
MAP: str = "eg4/eg4_18kpv.input_registry_map.csv"
STAMP: str = "20261211-101500"

CONFIG: str = """[general]
read_mode = interleaved

[transport.pylon_battery_1]
transport = serial_pylon
port = /dev/ttyUSB0
baudrate = 9600
address = 2
protocol_version = pylon_rs485_v3.3
"""


@dataclass
class ReloadStatus:
    """What GatewayManager.reload() returns."""

    ok: bool
    message: str
    using_fallback: bool = False


class Manager:
    """A GatewayManagerLike test double that never reloads anything."""

    def __init__(self, gateway: object) -> None:
        self._gateway: object = gateway

    @property
    def current(self) -> object | None:
        return self._gateway

    def reload(self, trigger: str) -> ReloadStatus:
        return ReloadStatus(ok=True, message="ok")


def saved_copy_with_one_added_register() -> str:
    """The shipped map's own text plus one register the new map has never heard of: what a user's edited copy looks like."""
    shipped: str = (REPO / "protocols" / MAP).read_text(encoding="utf-8")
    return shipped.rstrip("\n") + "\n9999,my_added_register,my added register,1,USHORT,0-65535,,,R,added with the analysis function,,\n"


def main(work: Path) -> dict[str, Any]:
    registry: Path = work / "registry"
    registry.mkdir()
    for name in ("transport_defaults.json", "setting_descriptions.json"):
        shutil.copy(WEBSERVER_DIR / name, registry / name)
    tr.configure(registry)                                          # never touch the repository's own registry files

    config_dir: Path = work / "config"
    config_dir.mkdir()
    config_path: Path = config_dir / "config.cfg"
    config_path.write_text(CONFIG, encoding="utf-8")
    saved: Path = replacement_backup_root(config_dir) / STAMP / MAP
    saved.parent.mkdir(parents=True)
    saved.write_text(saved_copy_with_one_added_register(), encoding="utf-8")
    replacement_notice_path(config_dir).write_text(f"{STAMP}\t{MAP}\n", encoding="utf-8")

    sent: list[list[Any]] = []

    def record(message: str, title: str, priority: int) -> None:
        sent.append([message, title, priority])

    def announce_into_the_list(config: Path, protocols: Path) -> bool:
        return announce_replacement_on_startup(config, protocols, record)

    web_main.announce_replacement_on_startup = announce_into_the_list          # type: ignore[assignment]

    gateway: SimpleNamespace = SimpleNamespace(web_server=None)
    app: FastAPI = web_main.create_app(
        config_dir=config_dir, config_path=config_path, db_dir=work, gateway_instance=gateway,
        gateway_manager=Manager(gateway), log_path=work / "mpg.log", project_root=REPO, protocols_dir=REPO / "protocols",
    )
    observed: dict[str, Any] = {}
    with TestClient(app) as client:
        observed["sent_at_startup"] = list(sent)
        page: str = client.get("/").text
        observed["banner_text"] = "An update replaced 1 protocol map file" in page
        observed["dismiss_button"] = "mpg-replaced-dismiss" in page
        observed["leads_with_added_registers"] = "1 of them had registers that are not in the new version" in page and "(1 register)" in page
        observed["api_before"] = client.get("/api/protocols/replacement-notice").json()
        for _ in range(3):
            client.get("/")
        observed["sent_after_page_loads"] = len(sent)
        observed["acknowledge"] = client.post("/api/protocols/replacement-notice/acknowledge").json()
        observed["banner_after"] = "An update replaced" in client.get("/").text
        observed["notice_file_exists_after"] = replacement_notice_path(config_dir).exists()
        observed["saved_copy_exists_after"] = saved.is_file()
        observed["api_after"] = client.get("/api/protocols/replacement-notice").json()
        observed["acknowledge_again"] = client.post("/api/protocols/replacement-notice/acknowledge").json()
    return observed


if __name__ == "__main__":
    result: dict[str, Any] = main(Path(sys.argv[1]))
    sys.stdout.write("\n" + json.dumps(result) + "\n")
