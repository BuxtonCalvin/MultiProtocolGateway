# Description: Tests that the Protocol Metrics row-color legend renders and stays in sync with the row highlight classes.
# File: test_webui_register_color_legend.py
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

"""Guards the color key shown beside the Protocol Metrics header.

The swatches use the same Tailwind classes that ``populateValues()`` and
``protocol_table.html`` apply to rows.  If someone changes a row color without
changing the legend, the key silently lies, so these tests compare the sources.
"""

from __future__ import annotations

import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

PARTIALS: Path = Path(__file__).resolve().parent.parent / "classes" / "WebServer" / "templates" / "partials"
MPG_CSS: Path = Path(__file__).resolve().parent.parent / "classes" / "WebServer" / "static" / "css" / "mpg.css"
LEGEND_INCLUDE: str = '{% include "partials/register_color_legend.html" %}'


def _read(name: str) -> str:
    return (PARTIALS / name).read_text(encoding="utf-8")


def _render_legend() -> str:
    env: Environment = Environment(loader=FileSystemLoader(str(PARTIALS.parent)))  # noqa: S701
    return env.get_template("partials/register_color_legend.html").render()


def test_legend_included_on_both_header_templates() -> None:
    """The legend sits beside the hint text on the scraper page and in the swapped-in section."""
    for name in ("scraper_panes.html", "protocol_section.html"):
        text: str = _read(name)
        hint_at: int = text.index("Add and subtract metrics to mask, screen, and custom write files.")
        assert LEGEND_INCLUDE in text, name
        assert text.index(LEGEND_INCLUDE) > hint_at, name


def test_legend_renders_all_row_states() -> None:
    html: str = _render_legend()
    for label in ("Disabled", "Failing", "Unsaved change", "Marked for deletion"):
        assert label in html


def test_legend_classes_match_row_highlight_classes() -> None:
    """Disabled/failing swatches must use the exact classes populateValues() applies."""
    scraper: str = _read("scraper_panes.html")
    fail: list[str] = re.findall(r"FAIL_ROW_CLASSES = \['([^']+)'\]", scraper)
    failing: list[str] = re.findall(r"FAILING_ROW_CLASSES = \['([^']+)'\]", scraper)
    assert fail == ["mpg-row-disabled"]
    assert failing == ["mpg-row-failing"]
    html: str = _render_legend()
    assert f'{fail[0]}"' in html
    assert f'{failing[0]}"' in html


def test_legend_classes_match_protocol_table_row_classes() -> None:
    table: str = _read("protocol_table.html")
    html: str = _render_legend()
    assert "{% if row.is_dirty %}mpg-row-dirty{% endif %}" in table
    assert "{% if row.pending_delete %}mpg-row-deleting opacity-60{% endif %}" in table
    assert "classList.add('mpg-row-dirty')" in table
    assert 'mpg-row-dirty"' in html
    assert 'mpg-row-deleting opacity-60"' in html


def test_every_row_state_has_a_real_color_rule() -> None:
    """Each state class needs a light-theme and a dark-theme rule in mpg.css (not an inline <style>)."""
    css: str = MPG_CSS.read_text(encoding="utf-8")
    for cls in ("mpg-row-disabled", "mpg-row-failing", "mpg-row-dirty", "mpg-row-deleting"):
        assert re.search(rf"^\.{cls}:not\(:hover\)\s*\{{\s*background-color:\s*#[0-9a-f]{{6}};", css, re.M), cls
        assert re.search(rf"^\.dark \.{cls}:not\(:hover\)\s*\{{\s*background-color:\s*rgba\(", css, re.M), cls
    assert "<style" not in _render_legend()


def test_old_translucent_row_classes_are_gone() -> None:
    for name in ("scraper_panes.html", "protocol_table.html", "register_color_legend.html"):
        text: str = _read(name)
        assert "bg-red-900/30" not in text, name
        assert "bg-amber-900/20" not in text, name
