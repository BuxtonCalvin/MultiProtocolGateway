# Description: abb_fimer_sunspec keeps a fixed SunSpec chain; these tests pin down why it does not need discovery and where that stops being true.
# File: test_abb_fimer_sunspec_chain.py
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
abb_fimer_sunspec is built from ABB's 2013 SunSpec workbook for the legacy ABB / Power-One inverters with native
SunSpec (PVI 10/12K, TRIO, Central, Ultra).  ABB fixes the layout and the scale factors there, so the map holds absolute
addresses instead of using SunSpec discovery.

That is only sound while four things hold, and these tests check each one:

  1. the covered chain adds up: 1 (66) at 2, 103 (50) at 70, 160 (48) at 122 and ABB's 64061 (124) at 172;
  2. no row reaches the blocks after 298, whose position depends on the product (TRIO's 64062, 403 and 64063);
  3. the model 160 length matches the two MPPT inputs the map assumes;
  4. a different number of MPPT modules would move 64061, so the fixed rows would be wrong.  That last case is the
     point at which this protocol would have to move to discovery.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

PROTOCOL: Path = (
    Path(__file__).resolve().parent.parent
    / "protocols"
    / "abb_fimer"
    / "abb_fimer_sunspec.holding_registry_map.csv"
)

# (model id, length) in the order of the chain, from the workbook and the map's own "Fixed" rows
CHAIN: list[tuple[str, int, int]] = [
    ("common", 1, 66),
    ("inverter", 103, 50),
    ("mppt", 160, 48),
    ("vendor", 64061, 124),
]


def rows() -> dict[str, tuple[int, str]]:
    found: dict[str, tuple[int, str]] = {}
    with PROTOCOL.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            if row["register"].startswith("#"):
                continue
            match: re.Match[str] | None = re.match(
                r"0x[0-9a-fA-F]+|\d+", row["register"]
            )
            assert match is not None
            found[row["variable_name"]] = (int(match.group(0), 0), row["note"])
    return found


def test_the_covered_chain_adds_up() -> None:
    address: int = 2
    headers: list[int] = []
    for _, _, length in CHAIN:
        headers.append(address)
        address += 2 + length
    assert headers == [2, 70, 122, 172]
    assert address == 298, "the first block that depends on the product starts here"


def test_the_map_has_a_header_row_at_each_of_those_addresses() -> None:
    table: dict[str, tuple[int, str]] = rows()
    assert table["sunspec_id"][0] == 0
    assert table["sunspec_did"][0] == 2 and table["common_length"][0] == 3
    assert table["inverter_did"][0] == 70 and table["inverter_length"][0] == 71
    assert table["mppt_did"][0] == 122 and table["mppt_length"][0] == 123
    assert table["vendor_did"][0] == 172 and table["vendor_length"][0] == 173
    for name, value in (
        ("sunspec_did", "Fixed 1"),
        ("inverter_did", "Fixed 103"),
        ("inverter_length", "Fixed 50"),
        ("mppt_did", "Fixed 160"),
        ("mppt_length", "Fixed 48"),
        ("vendor_did", "Fixed 64061"),
        ("vendor_length", "Fixed 124"),
    ):
        assert table[name][1].startswith(value), name


def test_no_row_reaches_the_blocks_whose_position_depends_on_the_product() -> None:
    highest: int = max(address for address, _ in rows().values())
    assert highest < 298, (
        "a row at or after 298 would sit in TRIO's 64062 block or beyond, whose position varies by product"
    )


def test_the_model_160_length_matches_the_two_mppt_inputs_the_map_assumes() -> None:
    table: dict[str, tuple[int, str]] = rows()
    inputs: int = 2
    assert table["mppt_input_count"][0] == 122 + 8 and table["mppt_input_count"][
        1
    ].startswith("Fixed 2")
    assert 8 + 20 * inputs == 48, "model 160: 8 registers of header and 20 per module"


def test_another_mppt_count_would_move_the_vendor_block_which_is_when_discovery_would_be_needed() -> (
    None
):
    def vendor_header(modules: int) -> int:
        return 2 + (2 + 66) + (2 + 50) + (2 + 8 + 20 * modules)

    assert vendor_header(2) == 172, "the position the map's fixed vendor rows assume"
    assert vendor_header(3) == 192 and vendor_header(1) == 152, (
        "with any other module count every fixed vendor row would read the wrong register"
    )
