# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — properties of the append-only check
"""Compare the findings in drawn histories, with merges of any form, with a plain statement of the rule."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir

from git_repositories import git
from probantia_registry.history import check_history

# Hypothesis keeps its character tables in a directory; the ignored tool cache holds it, not the public tree.
set_hypothesis_home_dir(Path(__file__).resolve().parents[1] / ".tool-cache/hypothesis")
#: No example database: a failure prints the example, and nothing depends on an earlier run.
PROFILE = settings(database=None, deadline=None, max_examples=40)

type File = tuple[str, str]
type Tree = dict[str, File]
type Finding = tuple[int, str, str, str | None]

PLAIN, PROGRAM, LINK = "100644", "100755", "120000"
NAMES = ["original/a", "original/a.sha256", "original/b", "original/b.sha256"]
FILES: st.SearchStrategy[File] = st.sampled_from(
    [(PLAIN, "one"), (PLAIN, "two"), (PLAIN, "one"), (PROGRAM, "one"), (LINK, "one")]
)
TREES: st.SearchStrategy[Tree] = st.dictionaries(st.sampled_from(NAMES), FILES)


@st.composite
def histories(draw: st.DrawFn) -> list[tuple[list[int], Tree]]:
    """Return commits, each with its parents among the earlier ones and with all its files."""
    commits: list[tuple[list[int], Tree]] = []
    for number in range(draw(st.integers(1, 6))):
        earlier = st.lists(st.sampled_from(range(number)), unique=True, max_size=3)
        parents = draw(earlier) if number else []
        # A tree is often that of an earlier commit, so that a change can be taken back.
        old = [tree for _, tree in commits]
        commits.append((parents, draw(st.sampled_from(old) | TREES if old else TREES)))
    return commits


def _between(before: Tree, after: Tree) -> set[tuple[str, str, str | None]]:
    """State what the check has to say about one parent and one commit."""
    found: set[tuple[str, str, str | None]] = set()
    new = {name: file for name, file in after.items() if name not in before}
    for name, (mode, _) in new.items():
        if mode != PLAIN:
            found.add((name, "wrong_mode", mode))
        record = name.removesuffix(".sha256")
        if record == name and f"{name}.sha256" not in after:
            found.add((record, "missing_sidecar", None))
        if record != name and record not in after:
            found.add((record, "sidecar_without_record", None))
    for name, (mode, content) in before.items():
        if name not in after:
            others = sorted(one for one, file in new.items() if file[1] == content)
            found.add((name, "renamed", others[0]) if others else (name, "deleted", None))
            continue
        now, changed = after[name]
        if (LINK in (mode, now)) and mode != now:
            found.add((name, "type_changed", now))
            continue
        if changed != content:
            found.add((name, "rewritten", None))
        if now != mode:
            found.add((name, "mode_changed", now))
    return found


def _known(commits: list[tuple[list[int], Tree]], newest: int) -> set[int]:
    """Return a commit and everything before it."""
    known, open_ones = set[int](), [newest]
    while open_ones:
        number = open_ones.pop()
        known.add(number)
        open_ones += commits[number][0]
    return known


def _written(commits: list[tuple[list[int], Tree]]) -> bytes:
    """Return the commits in the form that ``git fast-import`` reads, each on a branch of its own."""
    lines: list[str] = []
    for number, (parents, tree) in enumerate(commits):
        lines += [
            f"commit refs/heads/c{number}",
            f"mark :{number + 1}",
            f"committer A tester <tester@example.org> {1766822400 + number} +0000",
            "data 0",
        ]
        words = ["from", *["merge"] * len(parents)]
        lines += [f"{word} :{parent + 1}" for word, parent in zip(words, parents, strict=False)]
        lines.append("deleteall")
        for name, (mode, content) in tree.items():
            lines += [f"M {mode} inline {name}", f"data {len(content)}", content]
    return ("\n".join(lines) + "\n").encode()


@PROFILE
@given(histories(), st.data())
def test_a_drawn_history_is_judged_like_the_plain_rule(
    commits: list[tuple[list[int], Tree]], data: st.DataObject
) -> None:
    """Judge the whole history of the last commit, and the part after a drawn earlier one."""
    known = _known(commits, len(commits) - 1)
    _compare(commits, data.draw(st.none() | st.sampled_from(sorted(known))))


@pytest.mark.parametrize("base", [None, 1])
def test_every_kind_of_change_is_judged_like_the_plain_rule(base: int | None) -> None:
    """Judge a history that holds each kind of change at least once."""
    one, two = "one", "two"
    file, sidecar, other, beside = NAMES
    _compare(
        [
            ([], {file: (PLAIN, one), sidecar: (PLAIN, two), other: (PLAIN, two)}),
            ([0], {file: (PROGRAM, one), sidecar: (PLAIN, one)}),
            ([1], {file: (LINK, one), other: (PROGRAM, one)}),
            ([2], {beside: (PLAIN, one)}),
        ],
        base,
    )


def _compare(commits: list[tuple[list[int], Tree]], base: int | None) -> None:
    """Hold the check of a real repository to the plain rule."""
    newest = len(commits) - 1
    known = _known(commits, newest)
    judged = known if base is None else known - _known(commits, base)
    expected: set[Finding] = {
        (number, *one)
        for number in judged
        for before in ([commits[parent][1] for parent in commits[number][0]] or [{}])
        for one in _between(before, commits[number][1])
    }
    expected |= {
        (newest, name, "other_on_disk", None)
        for name, (mode, _) in commits[newest][1].items()
        if mode == LINK
    }
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        git(root, "init", "--quiet", "--template=")
        git(root, "fast-import", "--quiet", given=_written(commits))
        git(root, "checkout", "--quiet", f"c{newest}")
        branches = [f"c{number}" for number in range(len(commits))]
        numbers = {
            commit: number
            for number, commit in enumerate(git(root, "rev-parse", *branches).split())
        }
        report = check_history(root, "HEAD", None if base is None else f"c{base}")
        found = {
            (numbers[one.commit], str(one.path), one.reason, one.about)
            for one in report.changes
            if not str(one.path).startswith(".git/")
        }
    assert report.commits == len(judged)
    assert found == expected
