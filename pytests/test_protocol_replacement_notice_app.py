# Description: Boots the real web app and checks the "protocol maps replaced" notice: startup notification, banner on a real page, dismiss.
# File: test_protocol_replacement_notice_app.py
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

"""The pieces of the notice are tested on their own in ``test_protocol_replacement_notice.py``.  This file proves they are wired together:
the real FastAPI app is started (lifespan, scanner, staging database) on a temporary config folder that holds a pending notice, and then

* exactly one push notification is sent at startup,
* the banner appears on a real page, and
* dismissing it removes the notice and the banner but keeps the saved copy of the map.

The app can only be started once per process (its logging listener is shared, so a second start-up in the same process breaks the first
test's tear-down), so the scenario runs in a fresh subprocess: ``pytests/notice_app_scenario.py``.
"""

# pyright: strict

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from classes.WebServer.services.protocol_service import REPLACEMENT_NOTICE_TITLE

PYTESTS: Path = Path(__file__).resolve().parent
REPO: Path = PYTESTS.parent
SCENARIO: Path = PYTESTS / "notice_app_scenario.py"
MAP: str = "eg4/eg4_18kpv.input_registry_map.csv"
STAMP: str = "20261211-101500"

pytestmark: pytest.MarkDecorator = pytest.mark.timeout(60)

@pytest.fixture(scope="module")
def observed(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    work: Path = tmp_path_factory.mktemp("mpg_notice")
    result: subprocess.CompletedProcess[str] = subprocess.run(  # noqa: S603
        [sys.executable, str(SCENARIO), str(work)], cwd=REPO, capture_output=True, text=True, check=False, timeout=240,
    )
    assert result.returncode == 0, result.stderr[-3000:]
    last_line: str = result.stdout.strip().splitlines()[-1]
    parsed: dict[str, Any] = json.loads(last_line)
    return parsed


def test_startup_sends_one_urgent_notification_naming_the_users_added_registers(observed: dict[str, Any]) -> None:
    assert len(observed["sent_at_startup"]) == 1
    message: str
    title: str
    priority: int
    message, title, priority = observed["sent_at_startup"][0]
    assert title == REPLACEMENT_NOTICE_TITLE and priority == 1                       # urgent: the saved copy holds a register the new map lacks
    assert "replaced 1 protocol map file " in message and MAP in message and f"backups/protocols/{STAMP}" in message


def test_the_banner_is_on_a_real_page_and_leads_with_the_added_registers(observed: dict[str, Any]) -> None:
    assert observed["banner_text"] is True and observed["dismiss_button"] is True
    assert observed["leads_with_added_registers"] is True
    assert observed["api_before"]["pending"] is True and observed["api_before"]["files"][0]["added_registers"] == 1


def test_loading_pages_never_sends_another_notification(observed: dict[str, Any]) -> None:
    assert observed["sent_after_page_loads"] == 1                        # once per start: never per page and never on a timer


def test_dismissing_removes_the_banner_but_keeps_the_saved_copy(observed: dict[str, Any]) -> None:
    assert observed["acknowledge"] == {"acknowledged": True}
    assert observed["banner_after"] is False and observed["notice_file_exists_after"] is False
    assert observed["saved_copy_exists_after"] is True                   # dismissing never removes the user's saved copy
    assert observed["api_after"] == {"pending": False, "files": []}
    assert observed["acknowledge_again"] == {"acknowledged": False}
