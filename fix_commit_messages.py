# Description: One-time helper that rewrites the subjects of commits that have no release keyword (so they leave "Other Changes").
# File: fix_commit_messages.py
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

"""Give the commits listed under *Other Changes* a release keyword by rewriting their subjects.

The release notes and the version bump are read from the first word of each commit message (see
``tools/release_notes.py``). Commits such as ``badge fix`` or ``Monthly Docker Pulls`` have no keyword, so they are
listed under *Other Changes* and ask for a minor bump. This script rewrites those subjects with ``git filter-branch``
(the commit BODY, author, date and content are untouched). The table ``NEW_SUBJECTS`` below is the only thing to edit:
it maps the short hash shown on the Changelog page to the new subject.

Rewriting history changes the hash of the rewritten commits AND of every commit after them, so use it only on a branch
nobody else has cloned, and push with ``--force-with-lease`` afterwards. Every other local branch that contains
one of the commits (``master`` after a merge) is rewritten too, so no branch keeps the old copies, and each one must
be pushed. Commit your other changes first: the script refuses to run with uncommitted changes to tracked files. The
default run changes nothing.

Usage (from the repository root, on the branch to fix, with a clean working tree)::

    python tools/fix_commit_messages.py            # dry run: show what would change and what is still un-keyworded
    python tools/fix_commit_messages.py --apply    # make a backup branch, then rewrite the subjects
    git push --force-with-lease origin TSDB_dev    # publish the rewritten branch (the script prints one line per branch, master included)

To undo before pushing, point each branch back at its ``backup/before-subject-fix-<time>/<branch>`` copy.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_notes as rn  # noqa: E402  (needs the tools folder on sys.path when run as a script)

_log: logging.Logger = logging.getLogger("fix_commit_messages")

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
MAP_ENV: str = "MPG_COMMIT_SUBJECT_MAP"

# short hash (as shown on the Changelog page) -> new subject. Edit freely; every new subject must start with a keyword.
NEW_SUBJECTS: dict[str, str] = {
    "a3ee98f": "feat: Add Afore holding map",
    "9ad7f75": "feat: Add Algodue map and docs",
    "e4440b8": "chore: Badge fix",
    "9da92f5": "chore: Badge fix",
    "5ec5b21": "chore: Badge fix",
    "57fecbf": "chore: Badge fix",
    "321bf81": "chore: Badge fixes",
    "d5aa71e": "chore: Git update",
    "220c9ef": "ci: Monthly Docker pulls",
    "bec7ab6": "ci: Release drafter",
    "423f1e8": "ci: Release fixes",
    "2db3e41":  "feat: Add Bluetooth, wireless and ethernet support.",
    "320c3b5": "patch: changelog ignore",
    "4193e7d": "feat: add bluetooth transports",
    "95a02dd": "chore: pull count badge",
}



def git(args: Sequence[str], *, check: bool = True, env: dict[str, str] | None = None) -> str:
    """Run ``git`` in the project root and return its stripped standard output (raises on failure when ``check``)."""
    executable: str | None = shutil.which("git")
    if executable is None:
        raise RuntimeError("git executable was not found on PATH")
    result: subprocess.CompletedProcess[str] = subprocess.run(  # noqa: S603
        [executable, *args], cwd=PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", check=False, env=env,
    )
    if check and result.returncode != 0:
        msg: str = result.stderr.strip() or f"git {' '.join(args)} failed with exit code {result.returncode}"
        raise RuntimeError( msg)
    return result.stdout.strip()


def resolve_full_hashes(short_hashes: Sequence[str], rev_range: str) -> tuple[dict[str, str], list[str]]:
    """
    Map each short hash to its full hash, but only for commits inside ``rev_range``.

    Returns ``(found, missing)``: ``found`` is ``{short hash: full hash}``; ``missing`` lists the short hashes that do
    not exist, are ambiguous, or are not part of the range (for example older than the last release).
    """
    in_range: list[str] = git(["rev-list", rev_range]).split()
    found: dict[str, str] = {}
    missing: list[str] = []
    for short in short_hashes:
        matches: list[str] = [full for full in in_range if full.startswith(short.lower())]
        if len(matches) == 1:
            found[short] = matches[0]
        else:
            missing.append(short)
    return found, missing


def replace_subject(message: str, new_subject: str) -> str:
    """Return ``message`` with its first line replaced by ``new_subject``; the rest (the body) is kept as is."""
    _, separator, rest = message.partition("\n")
    return new_subject + separator + rest


def run_filter() -> int:
    """Message filter for ``git filter-branch --msg-filter``: rewrite the subject of the commit named by GIT_COMMIT."""
    message: str = sys.stdin.read()
    mapping: dict[str, str] = json.loads(os.environ.get(MAP_ENV, "{}"))
    new_subject: str | None = mapping.get(os.environ.get("GIT_COMMIT", ""))
    sys.stdout.write(message if new_subject is None else replace_subject(message, new_subject))
    return 0


def validate_subjects(subjects: dict[str, str]) -> list[str]:
    """Problems with the table: any new subject that the release tooling would still not recognize as keyworded."""
    problems: list[str] = []
    for short, subject in subjects.items():
        change: rn.Change | None = rn.parse_commit(short, subject, "", "")
        if change is None or not change.keyword:
            problems.append(f"{short}: \"{subject}\" does not start with a release keyword")
    return problems


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Command line options."""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="rewrite the history (the default only shows what would change)")
    parser.add_argument("--filter", action="store_true", help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Show or apply the subject rewrites; returns a process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args: argparse.Namespace = parse_args(argv)
    if args.filter:
        return run_filter()

    problems: list[str] = validate_subjects(NEW_SUBJECTS)
    if problems:
        for problem in problems:
            _log.error(problem)
        return 2

    previous_tag: str | None = rn.latest_release_tag(PROJECT_ROOT)
    rev_range: str = f"{previous_tag}..HEAD" if previous_tag else "HEAD"
    found, missing = resolve_full_hashes(list(NEW_SUBJECTS), rev_range)

    _log.info("Commits since %s that will be reworded:", previous_tag or "the start")
    for short, full in found.items():
        old_subject: str = git(["log", "-1", "--format=%s", full])
        _log.info("  %s  %r  ->  %r", short, old_subject, NEW_SUBJECTS[short])
    for short in missing:
        _log.warning("  %s  not found in %s (wrong hash, ambiguous, or older than the last release) - skipped", short, rev_range)

    leftovers: list[rn.Change] = [change for change in rn.collect_changes(PROJECT_ROOT, rev_range) if not change.keyword]
    still_other: list[rn.Change] = [change for change in leftovers if change.sha not in found.values()]
    if still_other:
        _log.info("Still without a keyword after this run (add them to NEW_SUBJECTS):")
        for change in still_other:
            _log.info("  %s  %s", change.sha[:7], change.title)

    if not args.apply:
        _log.info("Dry run: nothing was changed. Run again with --apply to rewrite the history.")
        return 0
    if not found:
        _log.info("Nothing to rewrite.")
        return 0
    if git(["status", "--porcelain", "--untracked-files=no"]):
        _log.error("The working tree has uncommitted changes. Commit or stash them first.")
        return 2

    # Every local branch that contains a commit to be reworded must be rewritten, not only the checked-out one: a branch
    # left on the old commits (master, behind the development branch) would later bring every change back a second time.
    branches: list[str] = []
    for full in found.values():
        for name in git(["for-each-ref", "--contains", full, "--format=%(refname:short)", "refs/heads"]).split():
            if name not in branches and not name.startswith("backup/"):
                branches.append(name)
    stamp: str = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    for name in branches:
        git(["branch", f"backup/before-subject-fix-{stamp}/{name}", name])
    _log.info("Backup branches created: backup/before-subject-fix-%s/<branch> for %s", stamp, ", ".join(branches))
    _log.info("Undo before pushing with: git branch -f <branch> backup/before-subject-fix-%s/<branch>  (then git checkout <branch>)", stamp)

    mapping: dict[str, str] = {full: NEW_SUBJECTS[short] for short, full in found.items()}
    command: str = f"{shlex.quote(Path(sys.executable).as_posix())} {shlex.quote(Path(__file__).resolve().as_posix())} --filter"
    env: dict[str, str] = {**os.environ, MAP_ENV: json.dumps(mapping), "FILTER_BRANCH_SQUELCH_WARNING": "1"}
    refs: list[str] = [f"^{previous_tag}"] if previous_tag else []
    git(["filter-branch", "-f", "--msg-filter", command, "--", *refs, *branches], env=env)
    _log.info("Rewrote %d commit message(s) on: %s. Check with: git log --oneline %s", len(mapping), ", ".join(branches), rev_range)
    for name in branches:
        _log.info("Publish with: git push --force-with-lease origin %s", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
