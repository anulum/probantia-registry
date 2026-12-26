# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — changelog fragments
"""Exercise the changelog fragments: their names, their admission, their compilation and the release that needs them gone."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from check_documentation import changelog_admitted
from check_source_provenance import validate_source_provenance
from project_environment import environment_executable
from repository_policy import CHANGELOG_FRAGMENT, changelog_fragments
from repository_tree import inspect_repository_tree

ROOT = Path(__file__).resolve().parents[1]
#: The source header a fragment starts with, taken from the page that describes the fragments.
HEADER = (ROOT / "changelog.d/README.md").read_text(encoding="utf-8").partition("# ")[0]


@pytest.fixture
def candidate(tmp_path: Path) -> Path:
    """Supply the files towncrier and the checks read: the configuration, the changelog and the fragment directory."""
    root = tmp_path / "checkout"
    (root / "changelog.d").mkdir(parents=True)
    for name in ("pyproject.toml", "CHANGELOG.md", "changelog.d/README.md"):
        shutil.copyfile(ROOT / name, root / name)
    return root


@pytest.mark.parametrize(
    ("name", "admitted"),
    [
        ("changelog.d/semgrep.added.md", True),
        ("changelog.d/test-limits-2.fixed.md", True),
        ("changelog.d/Semgrep.added.md", False),
        ("changelog.d/semgrep.feature.md", False),
        ("changelog.d/semgrep.md", False),
        ("changelog.d/-semgrep.added.md", False),
        ("changelog.d/sub/semgrep.added.md", False),
        ("docs/semgrep.added.md", False),
    ],
)
def test_only_named_topics_of_a_known_type_are_fragments(name: str, admitted: bool) -> None:
    """Admit a lower-case topic with one of the five types, directly in the fragment directory."""
    assert (CHANGELOG_FRAGMENT.fullmatch(name) is not None) is admitted


def test_fragments_are_listed_and_a_missing_directory_lists_none(candidate: Path) -> None:
    """List the fragments by their repository names, without the directory's own page or other files."""
    assert changelog_fragments(candidate) == frozenset()
    (candidate / "changelog.d/one.added.md").write_text("One.\n", encoding="utf-8")
    (candidate / "changelog.d/notes.txt").write_text("x\n", encoding="utf-8")
    assert changelog_fragments(candidate) == {"changelog.d/one.added.md"}
    assert changelog_fragments(candidate / "absent") == frozenset()


def test_an_unreadable_fragment_directory_is_named_itself(candidate: Path) -> None:
    """Name the directory, which every reader of the fragments refuses, instead of listing none."""
    directory = candidate / "changelog.d"
    directory.chmod(0)
    try:
        assert changelog_fragments(candidate) == {"changelog.d"}
    finally:
        directory.chmod(0o755)


def test_the_tree_check_admits_a_fragment_and_refuses_another_file_beside_it(
    candidate: Path,
) -> None:
    """Account for a fragment in the public tree and refuse an unnamed file in the same directory."""
    (candidate / "changelog.d/one.added.md").write_text("One.\n", encoding="utf-8")
    (candidate / "changelog.d/two.other.md").write_text("Two.\n", encoding="utf-8")
    unaccounted = {
        reason.path
        for reason in inspect_repository_tree(candidate)
        if reason.code == "unaccounted_public_file"
    }
    assert unaccounted == {"changelog.d/two.other.md"}


@pytest.mark.parametrize(
    ("content", "codes"),
    [
        (HEADER + "An entry.\n", set()),
        (HEADER + "  \n", {"changelog_fragment_empty"}),
        (HEADER.replace("ORCID", "Author") + "An entry.\n", {"native_header_invalid"}),
        (
            "A plain entry.\n",
            {"native_header_invalid", "licence_declaration_conflict", "changelog_fragment_empty"},
        ),
    ],
)
def test_a_fragment_has_its_header_and_the_text_of_its_entry(
    candidate: Path, content: str, codes: set[str]
) -> None:
    """Refuse a fragment without a valid source header and one with nothing after it."""
    name = "changelog.d/one.added.md"
    (candidate / name).write_text(content, encoding="utf-8")
    reasons = {(x.path, x.code) for x in validate_source_provenance(candidate).reasons}
    assert {code for path, code in reasons if path == name} == codes


def test_a_release_compiles_the_fragments_into_an_admitted_changelog(candidate: Path) -> None:
    """Run the real target: the entries go under the new release, above the older ones, and the fragments are gone."""
    shutil.copyfile(ROOT / "Makefile", candidate / "Makefile")
    (candidate / "changelog.d/one.added.md").write_text(
        HEADER + "The first entry, wrapped by\nits author.\n", encoding="utf-8"
    )
    for name, entry in (("second", "The second entry."), ("third", "The third entry.")):
        (candidate / f"changelog.d/{name}.fixed.md").write_text(
            f"{HEADER}{entry}\n", encoding="utf-8"
        )
    before = (candidate / "CHANGELOG.md").read_text(encoding="utf-8")
    environment = environment_executable("towncrier").parents[1]
    command = ["make", "changelog", f"PROJECT_ENVIRONMENT={ROOT / environment}"]
    unnamed = subprocess.run(command, cwd=candidate, capture_output=True, timeout=300, check=False)
    assert unnamed.returncode != 0 and len(changelog_fragments(candidate)) == 3
    result = subprocess.run(
        [*command, "VERSION=99.0.0"],
        cwd=candidate,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    after = (candidate / "CHANGELOG.md").read_text(encoding="utf-8")
    added = re.search(r"(?ms)^## \[99\.0\.0\] - (\S+)\n.*?(?=^## )", after)
    assert added is not None
    assert added[0] == (
        f"## [99.0.0] - {added[1]}\n\n### Added\n\n- The first entry, wrapped by\n  its author.\n\n"
        "### Fixed\n\n- The second entry.\n- The third entry.\n\n"
    )
    assert after.replace(added[0], "") == before
    assert re.findall(r"(?m)^## \[([^\]]+)\]", after)[:2] == ["Unreleased", "99.0.0"]
    assert changelog_admitted(after, "99.0.0", "release_or_deployment")
    assert changelog_fragments(candidate) == frozenset()
