# Description: Tests for tools/fix_commit_messages.py (the one-time helper that adds release keywords to commit subjects).
# File: test_fix_commit_messages.py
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

"""The subject table must be valid and the rewrite must keep a commit's body."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]


def _load_tool(name: str) -> ModuleType:
    """Import tools/<name>.py (tools/ is not a package), the same way test_release_notes.py does."""
    tools: str = str(PROJECT_ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)  # fix_commit_messages.py imports release_notes from its own folder
    spec = importlib.util.spec_from_file_location(name, PROJECT_ROOT / "tools" / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fcm: ModuleType = _load_tool("fix_commit_messages")


def test_every_new_subject_starts_with_a_release_keyword() -> None:
    problems: list[str] = fcm.validate_subjects(fcm.NEW_SUBJECTS)
    assert problems == []


def test_a_subject_without_a_keyword_is_reported() -> None:
    problems: list[str] = fcm.validate_subjects({"abc1234": "badge fix again"})
    assert len(problems) == 1
    assert "abc1234" in problems[0]


def test_replace_subject_keeps_the_body() -> None:
    with_body: str = fcm.replace_subject("badge fix\n\nDetails here\n", "chore: Badge fix")
    assert with_body == "chore: Badge fix\n\nDetails here\n"
    subject_only: str = fcm.replace_subject("badge fix", "chore: Badge fix")
    assert subject_only == "chore: Badge fix"
