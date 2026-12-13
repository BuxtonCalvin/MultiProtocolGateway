# Description: Tests for the "an update replaced your protocol maps" notice, from the sync script through the API to the banner.
# File: test_protocol_replacement_notice.py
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

"""Tests for the notice that tells a Docker user an update replaced their protocol maps.

``tools/sync_protocols.sh`` saves each map it replaces and records it in ``PENDING_NOTICE.tsv``; the "Replaced protocol maps" section of ``classes/WebServer/services/protocol_service.py``
reads that file, works out which saved copies hold registers the new map lacks, and the banner and the startup notification use the
result.  The end-to-end tests here run the real script and then read what it left behind.
"""

# pyright: strict

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from http_support import HttpClient, make_http_client
from jinja2 import Environment, FileSystemLoader

from classes.WebServer.routers import protocols as protocols_router
from classes.WebServer.services.protocol_service import (
    REPLACEMENT_NOTICE_FILE_NAME,
    REPLACEMENT_NOTICE_TITLE,
    ReplacedFile,
    ReplacedSet,
    ReplacementNotice,
    acknowledge_replacement_notice,
    announce_replacement_on_startup,
    count_added_registers,
    describe_replacement_notice,
    load_replacement_notice,
    replacement_backup_root,
    replacement_notice_path,
)

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
SCRIPT: Path = PROJECT_ROOT / "tools" / "sync_protocols.sh"
TEMPLATES: Path = PROJECT_ROOT / "classes" / "WebServer" / "templates"
MAP: str = "eg4/eg4_18kpv.input_registry_map.csv"
HEADER: str = "register,variable_name,unit,data_type"
STAMP: str = "20261211-101500"


def csv_text(*rows: str) -> str:
    return "\n".join([HEADER, *rows]) + "\n"


class Layout:
    """A config folder, a protocols folder and an image folder under one temporary root."""

    def __init__(self, root: Path) -> None:
        self.config_dir: Path = root / "config"
        self.protocols: Path = root / "app" / "protocols"
        self.image: Path = root / "defaults" / "protocols"
        for folder in (self.config_dir, self.protocols, self.image):
            folder.mkdir(parents=True)

    @property
    def backups(self) -> Path:
        return replacement_backup_root(self.config_dir)

    def write(self, path: Path, content: str, mtime: int | None = None) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def save_copy(self, stamp: str, relative: str, content: str) -> Path:
        return self.write(self.backups / stamp / relative, content)

    def record(self, *entries: tuple[str, str]) -> None:
        self.backups.mkdir(parents=True, exist_ok=True)
        replacement_notice_path(self.config_dir).write_text("".join(f"{stamp}\t{relative}\n" for stamp, relative in entries), encoding="utf-8")

    def run_sync(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            ["bash", str(SCRIPT), str(self.image), str(self.protocols), str(self.backups)],  # noqa: S607
            capture_output=True, text=True, check=False,
        )


@pytest.fixture()
def layout(tmp_path: Path) -> Layout:
    return Layout(tmp_path)


# --------------------------------------------------------------------------------------------- counting registers the user added
def test_a_saved_copy_with_extra_registers_is_counted(layout: Layout) -> None:
    saved: Path = layout.write(layout.backups / STAMP / MAP, csv_text("0,vpv1,0.1V,USHORT", "1,vpv2,0.1V,USHORT", "500,my_extra_a,1,USHORT", "501,my_extra_b,1,USHORT"))
    current: Path = layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT", "1,vpv2,0.1V,USHORT", "2,vpv3,0.1V,USHORT"))
    assert count_added_registers(saved, current) == 2                              # only the two the new map does not have


def test_a_saved_copy_with_nothing_extra_counts_zero_even_if_other_cells_differ(layout: Layout) -> None:
    saved: Path = layout.write(layout.backups / STAMP / MAP, csv_text("0,vpv1,0.1V,USHORT", "1,vpv2,1kWh,UINT"))
    current: Path = layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT", "1,vpv2,0.1kWh,UINT"))
    assert count_added_registers(saved, current) == 0                              # an older shipped unit is not a user-added register


def test_columns_are_found_by_name_not_position(layout: Layout) -> None:
    saved: Path = layout.write(layout.backups / STAMP / MAP, "Unit,Variable_Name,Register\n1,extra,500\n1,vpv1,0\n")
    current: Path = layout.write(layout.protocols / MAP, "register,variable_name\n0,vpv1\n")
    assert count_added_registers(saved, current) == 1


@pytest.mark.parametrize("saved_text", ["", "just,some,text\n1,2,3\n", "register,unit\n0,V\n"])
def test_files_that_are_not_register_maps_are_not_compared(layout: Layout, saved_text: str) -> None:
    saved: Path = layout.write(layout.backups / STAMP / MAP, saved_text)
    current: Path = layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT"))
    assert count_added_registers(saved, current) is None


def test_a_missing_file_is_not_compared(layout: Layout) -> None:
    current: Path = layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT"))
    assert count_added_registers(layout.backups / STAMP / MAP, current) is None
    assert count_added_registers(current, layout.protocols / "nope.csv") is None


# --------------------------------------------------------------------------------------------- reading the notice
def test_no_notice_file_means_nothing_to_say(layout: Layout) -> None:
    assert load_replacement_notice(layout.config_dir, layout.protocols) is None
    layout.backups.mkdir(parents=True)
    replacement_notice_path(layout.config_dir).write_text("\n  \nnot a tab separated line\n\t\n", encoding="utf-8")
    assert load_replacement_notice(layout.config_dir, layout.protocols) is None                # only malformed lines


def test_the_notice_groups_files_by_update_and_flags_added_registers(layout: Layout) -> None:
    layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT"))
    layout.save_copy(STAMP, MAP, csv_text("0,vpv1,0.1V,USHORT", "500,mine,1,USHORT"))
    layout.write(layout.protocols / "eg4/eg4_v58.input_registry_map.csv", csv_text("0,vpv1,0.1V,USHORT"))
    layout.save_copy(STAMP, "eg4/eg4_v58.input_registry_map.csv", csv_text("0,vpv1,0.1V,USHORT"))
    layout.write(layout.protocols / "eg4/eg4_18kpv.json", "{}")
    layout.save_copy("20261001-080000", "eg4/eg4_18kpv.json", "{ }")
    layout.record(("20261001-080000", "eg4/eg4_18kpv.json"), (STAMP, MAP), (STAMP, "eg4/eg4_v58.input_registry_map.csv"),
                  (STAMP, MAP), ("", "ignored"))                                  # a duplicate and a blank stamp are ignored
    notice: ReplacementNotice | None = load_replacement_notice(layout.config_dir, layout.protocols)
    assert notice is not None
    assert [replaced_set.stamp for replaced_set in notice.sets] == ["20261001-080000", STAMP]      # oldest first
    assert len(notice.files) == 3 and notice.latest_folder == layout.backups / STAMP
    assert [file.relative_path for file in notice.likely_edited] == [MAP]
    assert {file.relative_path for file in notice.other} == {"eg4/eg4_18kpv.json", "eg4/eg4_v58.input_registry_map.csv"}
    edited: ReplacedFile = notice.likely_edited[0]
    assert edited.added_registers == 1 and edited.saved_copy_exists and edited.likely_edited
    other_json: ReplacedFile = next(file for file in notice.files if file.relative_path.endswith(".json"))
    assert other_json.added_registers is None and not other_json.likely_edited      # not a register map: cannot be compared


def test_a_saved_copy_that_was_cleaned_up_is_still_listed(layout: Layout) -> None:
    layout.record((STAMP, MAP))
    notice: ReplacementNotice | None = load_replacement_notice(layout.config_dir, layout.protocols)
    assert notice is not None and notice.files[0].saved_copy_exists is False and notice.files[0].added_registers is None


def test_dismissing_removes_the_notice_but_not_the_saved_copies(layout: Layout) -> None:
    saved: Path = layout.save_copy(STAMP, MAP, csv_text("0,vpv1,0.1V,USHORT"))
    layout.record((STAMP, MAP))
    assert acknowledge_replacement_notice(layout.config_dir) is True
    assert not replacement_notice_path(layout.config_dir).exists() and saved.is_file()
    assert load_replacement_notice(layout.config_dir, layout.protocols) is None
    assert acknowledge_replacement_notice(layout.config_dir) is False                                  # dismissing twice is harmless


# --------------------------------------------------------------------------------------------- the startup notification
class Sent:
    """Records what would have been sent."""

    def __init__(self) -> None:
        self.messages: list[tuple[str, str, int]] = []

    def __call__(self, message: str, title: str, priority: int) -> None:
        self.messages.append((message, title, priority))


def test_nothing_is_sent_when_nothing_is_pending(layout: Layout) -> None:
    sent: Sent = Sent()
    assert announce_replacement_on_startup(layout.config_dir, layout.protocols, sent) is False and sent.messages == []


def test_one_notification_names_the_files_with_added_registers_and_is_urgent(layout: Layout) -> None:
    layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT"))
    layout.save_copy(STAMP, MAP, csv_text("0,vpv1,0.1V,USHORT", "500,mine,1,USHORT"))
    layout.record((STAMP, MAP))
    sent: Sent = Sent()
    assert announce_replacement_on_startup(layout.config_dir, layout.protocols, sent) is True
    assert len(sent.messages) == 1
    message: str
    title: str
    priority: int
    message, title, priority = sent.messages[0]
    assert title == REPLACEMENT_NOTICE_TITLE and priority == 1
    assert "replaced 1 protocol map file " in message and "1 of them had registers" in message and MAP in message
    assert f"backups/protocols/{STAMP}" in message and "copy your map to a new name" in message


def test_a_notice_without_added_registers_is_a_normal_priority_message(layout: Layout) -> None:
    layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT"))
    layout.save_copy(STAMP, MAP, csv_text("0,vpv1,0.1V,USHORT"))
    layout.record((STAMP, MAP))
    sent: Sent = Sent()
    assert announce_replacement_on_startup(layout.config_dir, layout.protocols, sent) is True
    assert sent.messages[0][2] == 0 and "had registers" not in sent.messages[0][0]


def test_a_failing_sender_never_stops_startup(layout: Layout) -> None:
    layout.record((STAMP, MAP))

    def failing(message: str, title: str, priority: int) -> None:
        text: str = "no messaging service"
        raise RuntimeError(text)

    assert announce_replacement_on_startup(layout.config_dir, layout.protocols, failing) is False


def test_describe_is_short_and_pluralizes(layout: Layout) -> None:
    saved_sets: tuple[ReplacedSet, ...] = (
        ReplacedSet(STAMP, layout.backups / STAMP, tuple(
            ReplacedFile(f"g/m{index}.csv", STAMP, layout.backups / STAMP / f"g/m{index}.csv", saved_copy_exists=True, added_registers=2)
            for index in range(5)
        )),
    )
    text: str = describe_replacement_notice(ReplacementNotice(saved_sets), layout.config_dir)
    assert "replaced 5 protocol map files" in text and "5 of them had registers" in text and "g/m0.csv, g/m1.csv, g/m2.csv …" in text


# --------------------------------------------------------------------------------------------- end to end: the real sync script
pytestmark_script: pytest.MarkDecorator = pytest.mark.skipif(shutil.which("bash") is None, reason="bash is not available")


@pytestmark_script
def test_the_sync_script_leaves_a_notice_the_web_ui_can_read(layout: Layout) -> None:
    new_map: str = csv_text("0,vpv1,0.1V,USHORT", "1,vpv2,0.1V,USHORT")
    layout.write(layout.image / MAP, new_map, int(time.time()) + 1000)                                # the image's map is newer
    layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT", "500,added_by_me,1,USHORT"), 1_700_000_000)   # the user's edit
    result: subprocess.CompletedProcess[str] = layout.run_sync()
    assert result.returncode == 0 and "WARNING" in result.stdout

    assert (layout.protocols / MAP).read_text(encoding="utf-8") == new_map                            # replaced, as before
    assert replacement_notice_path(layout.config_dir).is_file()
    notice: ReplacementNotice | None = load_replacement_notice(layout.config_dir, layout.protocols)
    assert notice is not None and len(notice.files) == 1
    only: ReplacedFile = notice.files[0]
    assert only.relative_path == MAP and only.likely_edited and only.added_registers == 1             # the user's added register is found
    assert "added_by_me" in only.saved_copy.read_text(encoding="utf-8")


@pytestmark_script
def test_the_sync_script_leaves_no_notice_when_nothing_was_saved(layout: Layout) -> None:
    layout.write(layout.image / MAP, csv_text("0,vpv1,0.1V,USHORT"), int(time.time()) + 1000)
    result: subprocess.CompletedProcess[str] = layout.run_sync()                                      # first install: a plain copy
    assert result.returncode == 0 and not replacement_notice_path(layout.config_dir).exists()
    assert load_replacement_notice(layout.config_dir, layout.protocols) is None


@pytestmark_script
def test_notices_from_several_updates_accumulate_until_dismissed(layout: Layout) -> None:
    layout.write(layout.image / MAP, csv_text("0,vpv1,0.1V,USHORT"), int(time.time()) + 1000)
    layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT", "500,mine,1,USHORT"), 1_700_000_000)
    layout.run_sync()
    layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT", "501,mine_too,1,USHORT"), int(time.time()) + 100)   # edited again
    layout.write(layout.image / MAP, csv_text("0,vpv1,0.1V,USHORT", "2,vpv3,0.1V,USHORT"), int(time.time()) + 2000)         # new image
    time.sleep(1.1)                                                                                   # a different timestamp for the second set
    layout.run_sync()
    lines: list[str] = replacement_notice_path(layout.config_dir).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and all(line.endswith(MAP) for line in lines)
    notice: ReplacementNotice | None = load_replacement_notice(layout.config_dir, layout.protocols)
    assert notice is not None and len(notice.sets) == 2
    assert acknowledge_replacement_notice(layout.config_dir) and load_replacement_notice(layout.config_dir, layout.protocols) is None


# --------------------------------------------------------------------------------------------- the API
@pytest.fixture()
def client(layout: Layout) -> HttpClient:
    app: FastAPI = FastAPI()
    app.include_router(protocols_router.router)
    app.state.config_dir = layout.config_dir
    app.state.protocols_dir = layout.protocols
    return make_http_client(app)


def test_the_api_reports_and_dismisses_the_notice(client: HttpClient, layout: Layout) -> None:
    assert client.get("/api/protocols/replacement-notice").json() == {"pending": False, "files": []}
    layout.write(layout.protocols / MAP, csv_text("0,vpv1,0.1V,USHORT"))
    layout.save_copy(STAMP, MAP, csv_text("0,vpv1,0.1V,USHORT", "500,mine,1,USHORT"))
    layout.record((STAMP, MAP))
    body: dict[str, Any] = client.get("/api/protocols/replacement-notice").json()
    assert body["pending"] is True and body["folder"].endswith(f"backups/protocols/{STAMP}")
    assert body["files"] == [{"path": MAP, "stamp": STAMP, "saved_copy_exists": True, "added_registers": 1, "likely_edited": True}]

    assert client.post("/api/protocols/replacement-notice/acknowledge").json() == {"acknowledged": True}
    assert client.get("/api/protocols/replacement-notice").json() == {"pending": False, "files": []}
    assert client.post("/api/protocols/replacement-notice/acknowledge").json() == {"acknowledged": False}


# --------------------------------------------------------------------------------------------- the banner
def render_banner(notice: ReplacementNotice | None) -> str:
    environment: Environment = Environment(loader=FileSystemLoader(str(TEMPLATES)), autoescape=True)

    def provide() -> ReplacementNotice | None:
        return notice

    template_globals: dict[str, object] = cast("dict[str, object]", getattr(environment, "globals"))
    template_globals["protocol_replacement_notice"] = provide
    return environment.get_template("partials/protocol_replacement_banner.html").render()


def strip_comments(html: str) -> str:
    return re.sub(r"<!--.*?-->", "", html, flags=re.S)


def make_notice(layout: Layout, counts: list[int | None], exists: bool = True) -> ReplacementNotice:
    files: tuple[ReplacedFile, ...] = tuple(
        ReplacedFile(f"g/m{index}.csv", STAMP, layout.backups / STAMP / f"g/m{index}.csv", saved_copy_exists=exists, added_registers=count)
        for index, count in enumerate(counts)
    )
    return ReplacementNotice((ReplacedSet(STAMP, layout.backups / STAMP, files),))


def test_no_notice_renders_nothing(layout: Layout) -> None:
    assert strip_comments(render_banner(None)).strip() == ""


def test_the_banner_leads_with_the_registers_the_user_added(layout: Layout) -> None:
    html: str = render_banner(make_notice(layout, [3, 0, None]))
    assert "replaced 3 protocol map files" in html
    assert "1 of them had registers that are not in the new version" in html and "<code>g/m0.csv</code> (3 registers)" in html
    assert f"config/backups/protocols/{STAMP}/" in html and "do not copy the old file back over it" in html
    assert 'id="mpg-replaced-dismiss"' in html and 'data-ack-url="/api/protocols/replacement-notice/acknowledge"' in html
    assert "<strong>3 registers not in the new map</strong>" in html                                 # the detail list repeats it per file


def test_a_banner_with_nothing_added_says_these_are_probably_older_shipped_versions(layout: Layout) -> None:
    html: str = render_banner(make_notice(layout, [0, 0]))
    assert "probably just older shipped versions" in html and "had registers that are not in the new version" not in html


def test_the_detail_list_describes_every_case(layout: Layout) -> None:
    html: str = render_banner(make_notice(layout, [1, 0, None]))
    assert "<strong>1 register not in the new map</strong>" in html
    assert "no registers missing from the new map (probably an older shipped version)" in html
    assert "differs from the new version (not compared)" in html
    gone: str = render_banner(make_notice(layout, [None], exists=False))
    assert "saved copy no longer available" in gone


def test_the_banner_is_escaped_and_has_no_template_syntax_in_scripts(layout: Layout) -> None:
    html: str = render_banner(make_notice(layout, [1]))
    assert "<script src=\"/static/js/protocol-replacement-notice.js\"></script>" in html
    for body in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, flags=re.S):
        assert "{{" not in body and "{%" not in body
    hostile: ReplacementNotice = ReplacementNotice((ReplacedSet(STAMP, layout.backups / STAMP, (
        ReplacedFile("<script>alert(1)</script>.csv", STAMP, layout.backups / STAMP / "x.csv", saved_copy_exists=True, added_registers=1),
    )),))
    assert "<script>alert(1)</script>" not in render_banner(hostile)                               # file names are escaped


def test_base_page_includes_the_banner_and_the_app_provides_the_global() -> None:
    base: str = (TEMPLATES / "base.html").read_text(encoding="utf-8")
    assert 'include "partials/protocol_replacement_banner.html"' in base
    main_source: str = (PROJECT_ROOT / "classes" / "WebServer" / "main.py").read_text(encoding="utf-8")
    assert 'templates.env.globals["protocol_replacement_notice"]' in main_source
    assert "announce_replacement_on_startup(app.state.config_dir, protocols_dir)" in main_source               # one notification per start
    assert "protocol_notice" not in main_source                                                    # folded into the protocols router


def test_the_dismiss_script_posts_to_the_api() -> None:
    script: str = (PROJECT_ROOT / "classes" / "WebServer" / "static" / "js" / "protocol-replacement-notice.js").read_text(encoding="utf-8")
    assert "method: 'POST'" in script and "data-ack-url" in script


def test_the_notice_file_name_matches_what_the_sync_script_writes() -> None:
    assert REPLACEMENT_NOTICE_FILE_NAME in SCRIPT.read_text(encoding="utf-8")
