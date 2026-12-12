# Description: Tests for tools/sync_protocols.sh, which refreshes the protocol maps in the Docker volume without destroying edited maps.
# File: test_sync_protocols.py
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

"""Tests for the Docker volume's protocol sync.

The old entrypoint ran ``cp -ru /defaults/protocols/. /app/protocols/``: a map the image changed later than the user's edit was
overwritten, and the user's registers (added with the analysis function, for example) were gone.  ``tools/sync_protocols.sh`` keeps the
same rule for WHEN a file is replaced but saves the volume's copy first.  These tests run the real script on temporary folders.
"""

# pyright: strict

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
SCRIPT: Path = PROJECT_ROOT / "tools" / "sync_protocols.sh"
ENTRYPOINT: Path = PROJECT_ROOT / "entrypoint.sh"

OLD: int = 1_700_000_000          # a time in the past: when the user last touched a file
IMAGE_BUILT: int = OLD + 10_000   # the image's files are newer than that
LATER: int = IMAGE_BUILT + 10_000  # an edit made after the image was built



def future(seconds: int) -> int:
    """A time after "now".  A file the script copies gets the copy time as its modification time (as ``cp -ru`` always did), so a
    later image build, in a test, has to be dated after the moment the test ran its first sync."""
    return int(time.time()) + seconds


pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash is not available")


class Sync:
    """One image folder, one volume folder and one backup folder, plus a way to run the script on them."""

    def __init__(self, root: Path) -> None:
        self.image: Path = root / "defaults" / "protocols"
        self.volume: Path = root / "app" / "protocols"
        self.backups: Path = root / "app" / "config" / "backups" / "protocols"
        self.image.mkdir(parents=True)
        self.volume.mkdir(parents=True)

    def put(self, folder: Path, relative: str, content: str, mtime: int) -> Path:
        path: Path = folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        os.utime(path, (mtime, mtime))
        return path

    def run(self, keep: int | None = None) -> subprocess.CompletedProcess[str]:
        environment: dict[str, str] = dict(os.environ)
        if keep is not None:
            environment["MPG_PROTOCOL_BACKUPS_KEEP"] = str(keep)
        return subprocess.run(  # noqa: S603
            ["bash", str(SCRIPT), str(self.image), str(self.volume), str(self.backups)],  # noqa: S607
            capture_output=True, text=True, check=False, env=environment,
        )

    def backup_sets(self) -> list[Path]:
        if not self.backups.is_dir():
            return []
        return sorted(path for path in self.backups.iterdir() if path.is_dir())

    def saved_copy(self, relative: str) -> str | None:
        for backup_set in self.backup_sets():
            candidate: Path = backup_set / relative
            if candidate.is_file():
                return candidate.read_text(encoding="utf-8")
        return None


@pytest.fixture()
def sync(tmp_path: Path) -> Sync:
    return Sync(tmp_path)


MAP: str = "eg4/eg4_18kpv.input_registry_map.csv"


def test_a_file_missing_from_the_volume_is_copied(sync: Sync) -> None:
    sync.put(sync.image, MAP, "shipped", IMAGE_BUILT)
    result: subprocess.CompletedProcess[str] = sync.run()
    assert result.returncode == 0
    assert (sync.volume / MAP).read_text(encoding="utf-8") == "shipped"
    assert sync.backup_sets() == []
    assert "1 new, 0 updated" in result.stdout


def test_an_identical_file_is_left_alone(sync: Sync) -> None:
    sync.put(sync.image, MAP, "same", IMAGE_BUILT)
    volume_file: Path = sync.put(sync.volume, MAP, "same", OLD)
    sync.run()
    assert volume_file.read_text(encoding="utf-8") == "same"
    assert int(volume_file.stat().st_mtime) == OLD
    assert sync.backup_sets() == []


def test_the_first_run_saves_a_different_file_before_replacing_it(sync: Sync) -> None:
    """No record of what was installed yet, so a different file the image replaces could be the user's: save it."""
    sync.put(sync.image, MAP, "new shipped map", IMAGE_BUILT)
    sync.put(sync.volume, MAP, "my map with extra registers", OLD)
    result: subprocess.CompletedProcess[str] = sync.run()
    assert (sync.volume / MAP).read_text(encoding="utf-8") == "new shipped map"
    assert sync.saved_copy(MAP) == "my map with extra registers"
    assert "WARNING" in result.stdout and MAP in result.stdout
    replaced: list[Path] = [backup_set / "REPLACED.txt" for backup_set in sync.backup_sets()]
    assert len(replaced) == 1 and MAP in replaced[0].read_text(encoding="utf-8")


def test_an_untouched_shipped_file_is_updated_without_a_backup(sync: Sync) -> None:
    sync.put(sync.image, MAP, "version 1", OLD)
    sync.run()                                                        # installs it and records what was installed
    sync.put(sync.image, MAP, "version 2", future(1000))              # the next image changes the map
    result: subprocess.CompletedProcess[str] = sync.run()
    assert (sync.volume / MAP).read_text(encoding="utf-8") == "version 2"
    assert sync.backup_sets() == []                                   # nothing of the user's to save
    assert "WARNING" not in result.stdout and "0 new, 1 updated" in result.stdout


def test_a_file_edited_after_the_last_sync_is_saved_then_replaced(sync: Sync) -> None:
    sync.put(sync.image, MAP, "version 1", OLD)
    sync.run()
    sync.put(sync.volume, MAP, "version 1 plus my registers", future(100))   # the user's edit, made before the next image was built
    sync.put(sync.image, MAP, "version 2", future(1000))
    result: subprocess.CompletedProcess[str] = sync.run()
    assert (sync.volume / MAP).read_text(encoding="utf-8") == "version 2"
    assert sync.saved_copy(MAP) == "version 1 plus my registers"
    assert "WARNING" in result.stdout


def test_a_volume_file_newer_than_the_image_is_the_users_and_is_kept(sync: Sync) -> None:
    sync.put(sync.image, MAP, "shipped", IMAGE_BUILT)
    sync.put(sync.volume, MAP, "my edit made after the image was built", LATER)
    result: subprocess.CompletedProcess[str] = sync.run()
    assert (sync.volume / MAP).read_text(encoding="utf-8") == "my edit made after the image was built"
    assert sync.backup_sets() == [] and "WARNING" not in result.stdout


def test_files_that_exist_only_in_the_volume_are_never_touched(sync: Sync) -> None:
    sync.put(sync.image, MAP, "shipped", IMAGE_BUILT)
    custom: Path = sync.put(sync.volume, "mine/my_custom_map.input_registry_map.csv", "custom", OLD)
    sync.run()
    assert custom.read_text(encoding="utf-8") == "custom"
    assert sync.backup_sets() == []


def test_names_with_spaces_and_nested_folders_are_handled(sync: Sync) -> None:
    relative: str = "group one/sub folder/my map v2.csv"
    sync.put(sync.image, relative, "new", IMAGE_BUILT)
    sync.put(sync.volume, relative, "old, edited", OLD)
    sync.run()
    assert (sync.volume / relative).read_text(encoding="utf-8") == "new"
    assert sync.saved_copy(relative) == "old, edited"


def test_running_again_changes_nothing(sync: Sync) -> None:
    sync.put(sync.image, MAP, "shipped", IMAGE_BUILT)
    sync.put(sync.volume, MAP, "edited", OLD)
    sync.run()
    sets_after_first_run: list[Path] = sync.backup_sets()
    result: subprocess.CompletedProcess[str] = sync.run()
    assert sync.backup_sets() == sets_after_first_run
    assert "0 new, 0 updated" in result.stdout and "WARNING" not in result.stdout


def test_only_the_newest_backup_sets_are_kept(sync: Sync) -> None:
    for stamp in ("20200101-000000", "20200102-000000", "20200103-000000"):
        (sync.backups / stamp).mkdir(parents=True)
    sync.put(sync.image, MAP, "shipped", IMAGE_BUILT)
    sync.put(sync.volume, MAP, "edited", OLD)
    sync.run(keep=2)
    names: list[str] = [path.name for path in sync.backup_sets()]
    assert len(names) == 2 and "20200101-000000" not in names and "20200102-000000" not in names
    assert sync.saved_copy(MAP) == "edited"                          # the newest set, holding the user's file, survived


def test_a_missing_image_folder_is_harmless(tmp_path: Path) -> None:
    result: subprocess.CompletedProcess[str] = subprocess.run(  # noqa: S603
        ["bash", str(SCRIPT), str(tmp_path / "nope"), str(tmp_path / "volume"), str(tmp_path / "backups")],  # noqa: S607
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0 and "nothing to do" in result.stdout


def test_the_shipped_scripts_are_valid_shell_and_the_entrypoint_keeps_its_fallback() -> None:
    for script in (SCRIPT, ENTRYPOINT):
        checked: subprocess.CompletedProcess[str] = subprocess.run(  # noqa: S603
            ["bash", "-n", str(script)], capture_output=True, text=True, check=False,  # noqa: S607
        )
        assert checked.returncode == 0, checked.stderr
    entrypoint: str = ENTRYPOINT.read_text(encoding="utf-8")
    assert "/app/tools/sync_protocols.sh /defaults/protocols /app/protocols /app/config/backups/protocols" in entrypoint
    assert entrypoint.count("cp -ru /defaults/protocols/. /app/protocols/") == 2      # used if the script is missing or fails


def test_the_image_ships_the_script_where_the_entrypoint_expects_it() -> None:
    dockerfile: str = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY tools/ /app/tools/" in dockerfile                   # the entrypoint calls /app/tools/sync_protocols.sh
    assert SCRIPT.is_file() and os.access(SCRIPT, os.R_OK)
