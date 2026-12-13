#!/bin/bash
# Description: Refreshes the protocol maps in the volume from the image without silently destroying a user's edited map.
# File: sync_protocols.sh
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
#
# Usage: sync_protocols.sh <image-protocols-dir> <volume-protocols-dir> <backup-root>
#
# Called by entrypoint.sh in place of `cp -ru /defaults/protocols/. /app/protocols/`.  The rules for WHEN a file is replaced are the
# same as `cp -u` (only when the image's copy is newer), so a user's edit survives until the project modifies that same file later.
# What is new is that nothing the user changed is lost when that happens:
#
#   * a file missing from the volume is copied;
#   * an identical file is left alone;
#   * a different file is replaced only when the image's copy is newer than the volume's;
#   * BEFORE such a file is replaced, the volume's copy is saved to <backup-root>/<timestamp>/<same relative path> unless it is exactly
#     what this script installed last time (then it is an untouched shipped file and there is nothing of the user's to save);
#   * a volume file that is newer than the image's is the user's and is never touched, and files that exist only in the volume
#     (a custom map) are never touched.
#
# <backup-root>/PENDING_NOTICE.tsv is how the web UI learns that files were replaced: one "<timestamp><TAB><relative path>" line per saved
# file, appended on every update and removed by MPG when the user dismisses the notice (the saved copies themselves are not removed).
#
# <backup-root>/.installed.sha256 remembers what was installed, so only genuinely changed files are saved.  The first time this
# script runs there is no record yet, so every different file it replaces is saved (that is the safe direction to be wrong in).
# The newest MPG_PROTOCOL_BACKUPS_KEEP backup sets (default 10) are kept.

set -u

SRC="${1:?image protocols directory}"
DST="${2:?volume protocols directory}"
BACKUP_ROOT="${3:?backup root directory}"
KEEP="${MPG_PROTOCOL_BACKUPS_KEEP:-10}"
RECORD="$BACKUP_ROOT/.installed.sha256"

if [ ! -d "$SRC" ]; then
    echo "Protocol sync: no image protocols found at $SRC, nothing to do."
    exit 0
fi
mkdir -p "$DST" "$BACKUP_ROOT"

hash_of() {
    sha256sum "$1" | cut -d' ' -f1
}

# relative path -> sha256 of what this script last installed
declare -A installed=()
if [ -f "$RECORD" ]; then
    while IFS= read -r line; do
        recorded_hash="${line%%  *}"
        recorded_rel="${line#*  }"
        if [ -n "$recorded_hash" ] && [ -n "$recorded_rel" ] && [ "$recorded_hash" != "$line" ]; then
            installed["$recorded_rel"]="$recorded_hash"
        fi
    done < "$RECORD"
fi

stamp="$(date +%Y%m%d-%H%M%S)"
backup_dir="$BACKUP_ROOT/$stamp"
copied=0
updated=0
saved=()

while IFS= read -r -d '' file; do
    rel="${file#"$SRC"/}"
    target="$DST/$rel"

    if [ ! -e "$target" ]; then
        mkdir -p "$(dirname "$target")"
        cp "$file" "$target"
        installed["$rel"]="$(hash_of "$file")"
        copied=$((copied + 1))
        continue
    fi

    if cmp -s "$file" "$target"; then
        installed["$rel"]="$(hash_of "$file")"
        continue
    fi

    # The files differ.  Only the image's copy being newer replaces the volume's; otherwise the volume's copy is the user's.
    if [ "$file" -nt "$target" ]; then
        current_hash="$(hash_of "$target")"
        if [ "${installed[$rel]:-}" != "$current_hash" ]; then
            mkdir -p "$backup_dir/$(dirname "$rel")"
            cp -p "$target" "$backup_dir/$rel"
            saved+=("$rel")
        fi
        cp "$file" "$target"
        installed["$rel"]="$(hash_of "$file")"
        updated=$((updated + 1))
    fi
done < <(find "$SRC" -type f -print0)

# Remember what is installed now, for the next update.
record_tmp="$RECORD.tmp"
for rel in "${!installed[@]}"; do
    printf '%s  %s\n' "${installed[$rel]}" "$rel"
done | sort -k2 > "$record_tmp" && mv "$record_tmp" "$RECORD"

echo "Protocol sync: $copied new, $updated updated from the image."

if [ "${#saved[@]}" -gt 0 ]; then
    {
        echo "These protocol files in your volume differed from what this image last installed (you may have edited them,"
        echo "for example by adding registers with the analysis function) and were replaced by the newer version in the image."
        echo "Your previous copies are in this folder under the same relative paths."
        echo
        printf '%s\n' "${saved[@]}"
    } > "$backup_dir/REPLACED.txt"
    for rel in "${saved[@]}"; do
        printf '%s\t%s\n' "$stamp" "$rel" >> "$BACKUP_ROOT/PENDING_NOTICE.tsv"
    done
    echo "================================================================================"
    echo "WARNING: ${#saved[@]} protocol file(s) that differed from what this image last installed were replaced."
    echo "If you edited any of them (for example by adding registers), your previous copies are saved in:"
    echo "  $backup_dir"
    printf '  - %s\n' "${saved[@]}"
    echo "Re-apply your registers to the new version of the map, or copy your saved map to a NEW name and use that."
    echo "(The first run after this safeguard was added lists every replaced file, edited or not.)"
    echo "================================================================================"
fi

# Keep only the newest $KEEP backup sets.
if [ "$KEEP" -gt 0 ] 2>/dev/null; then
    mapfile -t backup_sets < <(find "$BACKUP_ROOT" -mindepth 1 -maxdepth 1 -type d -name '[0-9]*' | sort)
    excess=$(( ${#backup_sets[@]} - KEEP ))
    for ((i = 0; i < excess; i++)); do
        rm -rf "${backup_sets[i]}"
    done
fi

exit 0
