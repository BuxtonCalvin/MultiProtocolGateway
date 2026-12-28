# Description: Preview attribution is present exactly where preview data is used, and can be removed.
# File: test_preview_attribution.py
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
A map carries the qbs-attribution tag if, and only if, it still holds preview rows.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.remove_preview_attribution import (
    ROOT,
    TAG,
    remove_attribution,
    uses_preview_rows,
)

PROTOCOLS: list[str] = sorted(
    {path.name.split(".")[0] for path in ROOT.glob("protocols/*/*_registry_map.csv")}
)


@pytest.mark.parametrize("protocol", PROTOCOLS)
def test_tag_matches_preview_rows(protocol: str) -> None:
    paths: list[Path] = sorted(ROOT.glob(f"protocols/*/{protocol}.*_registry_map.csv"))
    texts: list[str] = [path.read_bytes().decode("latin-1") for path in paths]
    preview: bool = any(
        uses_preview_rows(path)
        for path in paths
        if TAG in path.read_bytes().decode("latin-1")
    )
    if preview:
        assert all(
            TAG + protocol in text
            for text, path in zip(texts, paths)
            if uses_preview_rows(path)
        )
    else:
        assert not any(TAG in text or "CC BY" in text for text in texts)


def _fake_repo(root: Path, note: str) -> tuple[Path, Path]:
    table: Path = root / "protocols" / "acme" / "acme_one.holding_registry_map.csv"
    guide: Path = root / "documentation" / "devices" / "Acme.md"
    table.parent.mkdir(parents=True)
    guide.parent.mkdir(parents=True)
    table.write_text(
        f"register,note\n# {TAG}acme_one CC BY 4.0,\n1,{note}\n", encoding="utf-8"
    )
    guide.write_text(
        f"keep\n- credit <!-- {TAG}acme_one -->\n- other <!-- {TAG}acme_one_b -->\n",
        encoding="utf-8",
    )
    return table, guide


def test_removal_deletes_only_that_protocols_lines(tmp_path: Path) -> None:
    table: Path
    guide: Path
    table, guide = _fake_repo(tmp_path, "From the maker.")
    assert remove_attribution("acme_one", tmp_path) == [table, guide]
    assert table.read_text(encoding="utf-8") == "register,note\n1,From the maker.\n"
    assert (
        guide.read_text(encoding="utf-8") == f"keep\n- other <!-- {TAG}acme_one_b -->\n"
    )


def test_removal_is_refused_while_preview_rows_remain(tmp_path: Path) -> None:
    table: Path
    table, _ = _fake_repo(tmp_path, "Preview row.")
    before: str = table.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="preview rows"):
        remove_attribution("acme_one", tmp_path)
    assert table.read_text(encoding="utf-8") == before
