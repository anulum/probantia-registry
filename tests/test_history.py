# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2027 Miroslav Šotek. All rights reserved.
# © Code 2020–2027 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the append-only check
"""Rewrite, delete, rename and exchange records in real histories, and find each commit that did it."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import pytest

from git_repositories import Repository, git, outside
from probantia_registry.findings import HistoryUnavailableError
from probantia_registry.history import HistoryReport, check_history
from study_records import digest, study

type Expected = list[tuple[str, str | None, str, str | None]]


def changes(report: HistoryReport) -> Expected:
    """Return the findings of a report as tuples."""
    return [(one.commit, one.path, one.reason, one.about) for one in report.changes]


def check(repository: Repository, base: str | None = None) -> Expected:
    """Return what is wrong with the history up to the present commit."""
    report = check_history(repository.store, "HEAD", base)
    assert report.head == repository.head()
    assert report.sound == (not report.changes)
    return changes(report)


def code(action: Callable[[], object]) -> str:
    """Return the code with which a history is not read."""
    with pytest.raises(HistoryUnavailableError) as error:
        action()
    return error.value.code


@pytest.fixture
def repository(tmp_path: Path) -> Repository:
    """Return a repository whose first commit has a file and no store, and whose second has one."""
    made = Repository(tmp_path / "repository")
    (made.root / "README.md").write_text("Some records.\n")
    made.commit("Begin")
    made.added("first")
    return made


FIRST = f"original/{digest('first')}"


def test_a_history_that_only_adds_is_sound(repository: Repository) -> None:
    """Accept additions on two branches, their merge, and any change outside the store."""
    git(repository.root, "checkout", "--quiet", "-b", "side")
    repository.added("on the side")
    git(repository.root, "checkout", "--quiet", "main")
    study().lay(repository.store)
    repository.commit("Add a study")
    (repository.root / "README.md").unlink()
    repository.commit("Remove the text")
    merged = repository.merge("side")
    assert check_history(repository.store, "HEAD") == HistoryReport(merged, None, 6, ())


def _delete_both(repository: Repository) -> None:
    for ending in ("", ".sha256"):
        (repository.store / (FIRST + ending)).unlink()


def _delete_sidecar(repository: Repository) -> None:
    (repository.store / f"{FIRST}.sha256").unlink()


def _delete_record(repository: Repository) -> None:
    (repository.store / FIRST).unlink()


def _rename(repository: Repository) -> None:
    for ending in ("", ".sha256"):
        file = repository.store / (FIRST + ending)
        file.rename(file.with_name(f"{digest('other')}{ending}"))


def _rewrite(repository: Repository) -> None:
    (repository.store / FIRST).write_bytes(b"second")


def _rewrite_sidecar(repository: Repository) -> None:
    (repository.store / f"{FIRST}.sha256").write_bytes(b"")


def _make_executable(repository: Repository) -> None:
    (repository.store / FIRST).chmod(0o755)


def _rewrite_and_make_executable(repository: Repository) -> None:
    _rewrite(repository)
    _make_executable(repository)


def _exchange_for_link(repository: Repository) -> None:
    file = repository.store / FIRST
    file.rename(repository.root / "aside")
    file.symlink_to("../../aside")


def _exchange_for_repository(repository: Repository) -> None:
    (repository.store / FIRST).unlink()
    nested = Repository(repository.store / FIRST, ".")
    (nested.root / "file").write_bytes(b"")
    nested.commit()


def _replace_folder(repository: Repository) -> None:
    (repository.store / "original").rename(repository.root / "elsewhere")
    (repository.store / "original").symlink_to("../elsewhere")


SIDECAR = f"{FIRST}.sha256"
OTHER = f"original/{digest('other')}"
CHANGES: list[tuple[Callable[[Repository], None], list[tuple[str, str, str | None]]]] = [
    (_delete_both, [(FIRST, "deleted", None), (SIDECAR, "deleted", None)]),
    (_delete_sidecar, [(SIDECAR, "deleted", None)]),
    (_delete_record, [(FIRST, "deleted", None)]),
    (_rename, [(FIRST, "renamed", OTHER), (SIDECAR, "renamed", f"{OTHER}.sha256")]),
    (_rewrite, [(FIRST, "rewritten", None)]),
    (_rewrite_sidecar, [(SIDECAR, "rewritten", None)]),
    (_make_executable, [(FIRST, "mode_changed", "100755")]),
    (
        _rewrite_and_make_executable,
        [(FIRST, "rewritten", None), (FIRST, "mode_changed", "100755")],
    ),
    (_exchange_for_link, [(FIRST, "type_changed", "120000")]),
    (_exchange_for_repository, [(FIRST, "type_changed", "160000")]),
    (
        _replace_folder,
        [
            ("original", "wrong_mode", "120000"),
            ("original", "missing_sidecar", None),
            (FIRST, "deleted", None),
            (SIDECAR, "deleted", None),
        ],
    ),
]


@pytest.mark.parametrize(("change", "expected"), CHANGES)
def test_every_other_change_is_found_in_the_commit_that_made_it(
    repository: Repository,
    change: Callable[[Repository], None],
    expected: list[tuple[str, str, str | None]],
) -> None:
    """Find the change after later commits, and also when nothing of it is left at the end."""
    sound = repository.head()
    git(repository.root, "checkout", "--quiet", "-b", "side")
    change(repository)
    changed = repository.commit("Change a record")
    wanted: Expected = [(changed, *one) for one in expected]
    assert [one for one in check(repository) if one[0] == changed][: len(wanted)] == wanted
    # On main nothing happened, and the merge keeps the store of main.
    git(repository.root, "checkout", "--quiet", "--force", "main")
    git(repository.root, "clean", "--quiet", "-ffdx")
    repository.added("later")
    git(repository.root, "merge", "--quiet", "--strategy=ours", "--message=Merge", "side")
    assert check(repository)[: len(wanted)] == wanted
    assert {one[0] for one in check(repository, sound)} >= {changed}
    assert (repository.store / FIRST).read_bytes() == b"first"


def test_a_merge_that_drops_or_changes_a_record_is_found(repository: Repository) -> None:
    """Compare a merge with each of its parents, not only with the first."""
    before = repository.head()
    git(repository.root, "checkout", "--quiet", "-b", "side")
    dropped = repository.added("on the side")
    git(repository.root, "checkout", "--quiet", "main")
    kept = repository.added("on main")

    def drop() -> None:
        for ending in ("", ".sha256"):
            (repository.store / (dropped + ending)).unlink()
        (repository.store / kept).write_bytes(b"changed in the merge")

    merged = repository.merge("side", change=drop)
    expected: Expected = [
        (merged, kept, "rewritten", None),
        (merged, dropped, "deleted", None),
        (merged, f"{dropped}.sha256", "deleted", None),
    ]
    expected.sort(key=lambda one: str(one[1]))
    assert check(repository) == expected
    assert check(repository, before) == expected


def test_a_deleted_record_is_not_renamed_by_a_changed_one(repository: Repository) -> None:
    """Look for the new name of a deleted record among the new files only."""
    kept = repository.added("kept")
    _delete_both(repository)
    (repository.store / kept).write_bytes(b"first")
    changed = repository.commit("Delete a record and write its bytes into another")
    expected: Expected = [
        (changed, FIRST, "deleted", None),
        (changed, SIDECAR, "deleted", None),
        (changed, kept, "rewritten", None),
    ]
    assert check(repository) == sorted(expected, key=lambda one: str(one[1]))


def test_two_new_names_of_one_record_stand_in_the_order_of_the_names(
    repository: Repository,
) -> None:
    """Read a merge whose parents each lack another copy of the record that the merge drops."""
    # So many that an order left to a set is not right by chance.
    names = [f"original/copy-{number}" for number in range(8)]
    branches = [f"without-{number}" for number in range(8)]
    for left_out, branch in enumerate(branches):
        git(repository.root, "checkout", "--quiet", "-b", branch, "main")
        for name in names[:left_out] + names[left_out + 1 :]:
            (repository.store / name).write_bytes(b"first")
        repository.commit(branch)

    def drop() -> None:
        (repository.store / FIRST).unlink()
        for name in names:
            (repository.store / name).write_bytes(b"first")

    merged = repository.merge(*branches[:-1], change=drop)
    renamed = [one for one in check(repository) if one[2] == "renamed"]
    assert renamed == [(merged, FIRST, "renamed", name) for name in names]


def test_a_merge_that_brings_a_deleted_record_back_does_not_hide_it(
    repository: Repository,
) -> None:
    """Find the deletion on the way, although the merged store holds the record again."""
    git(repository.root, "checkout", "--quiet", "-b", "side")
    repository.added("on the side")
    git(repository.root, "checkout", "--quiet", "main")
    _delete_both(repository)
    deleted = repository.commit("Delete")
    repository.merge("side", change=lambda: repository.add("first"))
    assert (repository.store / FIRST).read_bytes() == b"first"
    assert check(repository) == [
        (deleted, FIRST, "deleted", None),
        (deleted, SIDECAR, "deleted", None),
    ]


def test_a_merge_of_many_branches_and_of_another_history_is_read(repository: Repository) -> None:
    """Follow a merge with three parents, and one with a history that has its own beginning."""
    for name in ("one", "two"):
        git(repository.root, "checkout", "--quiet", "-b", name, "main")
        repository.added(name)
    git(repository.root, "checkout", "--quiet", "main")
    repository.merge("one", "two")
    git(repository.root, "checkout", "--quiet", "--orphan", "alone")
    git(repository.root, "rm", "--quiet", "-r", "--force", ".")
    link = repository.store / "original" / "link"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to("nowhere")
    (link.parent / "link.sha256").write_bytes(b"")
    alone = repository.commit("Begin again")
    git(repository.root, "checkout", "--quiet", "main")
    merged = repository.merge("--allow-unrelated-histories", "alone")
    assert check(repository) == [
        (alone, "original/link", "wrong_mode", "120000"),
        (merged, "original/link", "wrong_mode", "120000"),
        (merged, "original/link", "other_on_disk", None),
    ]


def test_a_new_file_comes_with_its_sidecar_in_the_same_commit(repository: Repository) -> None:
    """Name the commit that adds one without the other, and accept the commit that completes it."""
    path = repository.add("second")
    (repository.store / f"{path}.sha256").unlink()
    bare = repository.commit("Add a record alone")
    repository.add("second")
    completed = repository.commit("Add its sidecar")
    path_of_third = repository.add("third")
    (repository.store / path_of_third).unlink()
    alone = repository.commit("Add a sidecar alone")
    assert check(repository) == [
        (bare, path, "missing_sidecar", None),
        (alone, path_of_third, "sidecar_without_record", None),
    ]
    assert check(repository, bare) == [(alone, path_of_third, "sidecar_without_record", None)]
    assert check(repository, completed) == [(alone, path_of_third, "sidecar_without_record", None)]
    assert check(repository, alone) == []


def test_only_plain_files_are_added(repository: Repository) -> None:
    """Refuse a program and a link that are new, although nothing older changed."""
    path = repository.add("second")
    (repository.store / path).chmod(0o755)
    (repository.store / f"{path}.sha256").unlink()
    (repository.store / f"{path}.sha256").symlink_to("nowhere")
    added = repository.commit()
    assert check(repository) == [
        (added, path, "wrong_mode", "100755"),
        (added, f"{path}.sha256", "wrong_mode", "120000"),
        (added, f"{path}.sha256", "other_on_disk", None),
    ]


def test_the_base_is_trusted_and_must_be_part_of_the_history(repository: Repository) -> None:
    """Look at nothing before the base, and refuse a history that replaced it."""
    _delete_both(repository)
    deleted = repository.commit("Delete")
    repository.added("second")
    assert len(check(repository)) == 2
    assert len(check(repository, f"{deleted}~1")) == 2
    assert check(repository, deleted) == []
    report = check_history(repository.store, "HEAD", "HEAD")
    assert (report.base, report.commits, report.sound) == (repository.head(), 0, True)
    old = repository.head()
    git(repository.root, "commit", "--quiet", "--amend", "--message=Another word")
    assert check(repository, old) == [(repository.head(), None, "base_not_in_history", old)]
    report = check_history(repository.store, "HEAD", old)
    assert (report.base, report.commits) == (old, 1)


def test_the_folder_must_be_what_the_commit_holds(repository: Repository) -> None:
    """Name files that are new, changed, missing or exchanged on the disk since the commit."""
    paths = [repository.added(text) for text in ("second", "third", "fourth")]
    new = repository.add("not committed")
    (repository.store / paths[0]).write_bytes(b"changed")
    (repository.store / paths[1]).unlink()
    (repository.store / f"{paths[2]}.sha256").unlink()
    (repository.store / f"{paths[2]}.sha256").symlink_to("nowhere")
    (repository.store / "stray").write_bytes(b"")
    head = repository.head()
    expected: Expected = [
        (head, new, "not_committed", None),
        (head, f"{new}.sha256", "not_committed", None),
        (head, paths[0], "other_on_disk", None),
        (head, paths[1], "not_on_disk", None),
        (head, f"{paths[2]}.sha256", "other_on_disk", None),
        (head, "stray", "not_committed", None),
    ]
    assert check(repository) == sorted(expected, key=lambda one: str(one[1]))


def test_an_older_commit_can_be_asked_for_by_any_name(repository: Repository) -> None:
    """Resolve a tag, a branch and a short name, and compare the disk with that commit."""
    first = repository.head()
    git(repository.root, "tag", "--annotate", "--message=A mark", "mark")
    path = repository.added("second")
    for name in ("mark", first[:10], "HEAD~1", "main~1"):
        report = check_history(repository.store, name)
        assert (report.head, report.commits) == (first, 2)
        assert changes(report) == [
            (first, path, "not_committed", None),
            (first, f"{path}.sha256", "not_committed", None),
        ]


@pytest.mark.parametrize(
    "name",
    [
        "",
        "nothing",
        "--all",
        "HEAD..HEAD",
        "^HEAD",
        "HEAD:records",
        "HEAD\nHEAD",
        "0" * 40,
        "\udcff",
        "\ud800",
    ],
)
def test_a_name_that_is_no_commit_is_not_used(repository: Repository, name: str) -> None:
    """Take no option, range, tree or second line for a commit, as head and as base."""
    assert code(lambda: check_history(repository.store, name)) == "unknown_commit"
    assert code(lambda: check_history(repository.store, "HEAD", name)) == "unknown_commit"


def test_what_cannot_be_read_is_never_sound(tmp_path: Path, repository: Repository) -> None:
    """Tell a folder outside a repository, an empty repository and a clone without its past."""
    alone = outside(tmp_path / "alone")
    assert code(lambda: check_history(alone, "HEAD")) == "git_failed"
    assert code(lambda: check_history(tmp_path / "missing", "HEAD")) == "git_failed"
    empty = Repository(tmp_path / "empty")
    assert code(lambda: check_history(empty.store, "HEAD")) == "unknown_commit"
    repository.added("second")
    git(tmp_path, "clone", "--quiet", "--depth=1", f"file://{repository.root}", "clone")
    clone = tmp_path / "clone" / "records"
    assert code(lambda: check_history(clone, "HEAD")) == "shallow_history"


def test_a_history_with_a_missing_object_is_not_sound(repository: Repository) -> None:
    """Fail when the tree of an older commit is gone, instead of reading around it."""
    old = git(repository.root, "rev-parse", "HEAD:records")
    repository.added("second")
    (repository.root / ".git" / "objects" / old[:2] / old[2:]).unlink()
    assert code(lambda: check_history(repository.store, "HEAD")) == "git_failed"


def test_a_long_answer_and_a_long_run_are_stopped(repository: Repository) -> None:
    """Give up on more bytes or more time than allowed."""
    assert check_history(repository.store, "HEAD", max_bytes=2000).sound
    assert (
        code(lambda: check_history(repository.store, "HEAD", max_bytes=200)) == "history_too_large"
    )
    assert code(lambda: check_history(repository.store, "HEAD", timeout=0)) == "git_failed"


def test_the_longest_allowed_answer_is_read(repository: Repository) -> None:
    """Read an answer of exactly the allowed length, and give up on one byte more."""
    longest = sum(len(f"100644 blob {'0' * 40}\t{path}\0") for path in (FIRST, SIDECAR))
    assert check_history(repository.store, "HEAD", "HEAD", max_bytes=longest).sound
    too_short = longest - 1
    assert (
        code(lambda: check_history(repository.store, "HEAD", "HEAD", max_bytes=too_short))
        == "history_too_large"
    )


def _check_beside(repository: Repository, variables: dict[str, str]) -> Expected:
    """Return what the installed command finds in a process that has these variables."""
    paths = os.pathsep.join(str(Path(path).resolve()) for path in sys.path if path)
    program = "import sys; from probantia_registry.command import run; sys.exit(run())"
    ended = subprocess.run(
        [sys.executable, "-c", program, "store", "check", str(repository.store), "HEAD"],
        env={**os.environ, "PYTHONPATH": paths, **variables},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert (ended.returncode, ended.stderr) == (2, "")
    found = json.loads(ended.stdout)["history"]["changes"]
    return [(one["commit"], one["path"], one["reason"], one["about"]) for one in found]


def test_nothing_that_a_repository_or_a_user_sets_hides_a_change(
    repository: Repository, tmp_path: Path
) -> None:
    """Find a deletion behind settings, replaced and grafted commits, and foreign variables."""
    before = repository.head()
    git(repository.root, "checkout", "--quiet", "-b", "side")
    _delete_both(repository)
    deleted = repository.commit("Delete")
    git(repository.root, "checkout", "--quiet", "main")
    repository.added("second")
    git(repository.root, "merge", "--quiet", "--strategy=ours", "--message=Merge", "side")
    for name, value in (
        ("log.diffMerges", "off"),
        ("log.showRoot", "false"),
        ("diff.relative", "false"),
        ("diff.renames", "copies"),
        ("diff.ignoreSubmodules", "all"),
        ("core.quotePath", "true"),
    ):
        git(repository.root, "config", name, value)
    git(repository.root, "replace", "--force", deleted, before)
    (repository.root / ".git" / "info" / "grafts").write_text(f"{deleted}\n")
    other = Repository(tmp_path / "other")
    other.commit()
    foreign = {
        "GIT_DIR": str(other.root / ".git"),
        "GIT_WORK_TREE": str(other.root),
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.bare",
        "GIT_CONFIG_VALUE_0": "true",
    }
    assert _check_beside(repository, foreign) == [
        (deleted, FIRST, "deleted", None),
        (deleted, SIDECAR, "deleted", None),
    ]


def test_a_nested_repository_is_not_hidden_by_a_setting(repository: Repository) -> None:
    """Find a new repository inside the store although submodules are to be ignored."""
    nested = Repository(repository.store / "original" / "nested", ".")
    nested.commit()
    git(repository.root, "config", "diff.ignoreSubmodules", "all")
    added = repository.commit()
    assert (added, "original/nested", "wrong_mode", "160000") in check(repository)


@pytest.mark.parametrize("place", [".", "Záznamy – 2026", "deep/line\nbreak"])
def test_the_store_may_lie_anywhere_in_the_repository(tmp_path: Path, place: str) -> None:
    """Read a store with a strange name, and one that is the whole repository."""
    root = tmp_path / "repository"
    root.mkdir()
    (root / "deep").mkdir()
    made = Repository(root, place)
    made.added("first")
    made.added("second")
    _delete_both(made)
    deleted = made.commit("Delete")
    # The repository's own folder is no part of a store, which the comparison with the disk says.
    found = [one for one in check(made) if not str(one[1]).startswith(".git/")]
    assert found == [
        (deleted, FIRST, "deleted", None),
        (deleted, SIDECAR, "deleted", None),
    ]


def test_a_repository_with_longer_object_names_is_read(tmp_path: Path) -> None:
    """Compute the names of the files on the disk with the function of the repository."""
    made = Repository(tmp_path / "repository", "records", "--object-format=sha256")
    made.added("first")
    path = made.added("second")
    assert len(made.head()) == 64
    assert check(made) == []
    (made.store / path).write_bytes(b"other")
    assert check(made) == [(made.head(), path, "other_on_disk", None)]


def test_a_strange_name_is_shown_and_not_followed(repository: Repository) -> None:
    """Escape a name that is no text, and keep a line break inside one finding."""
    name = os.fsencode(repository.store) + b"/original/a\nb\xff"
    os.close(os.open(name, os.O_CREAT | os.O_WRONLY, 0o644))
    added = repository.commit()
    assert check(repository) == [(added, "original/a\nb\\udcff", "missing_sidecar", None)]


def test_a_missing_store_raises_the_error_of_the_system(repository: Repository) -> None:
    """Follow no link that stands for the folder of the store."""
    moved = repository.root / "moved"
    shutil.move(repository.store, moved)
    repository.store.symlink_to(moved)
    with pytest.raises(NotADirectoryError):
        check_history(repository.store, "HEAD")


def test_the_reason_crosses_a_process_boundary(repository: Repository) -> None:
    """Keep the code when another process cannot read the history."""
    repository.commit()
    with ProcessPoolExecutor(1, get_context("spawn")) as pool:
        there = pool.submit(check_history, repository.store, "elsewhere").exception(timeout=300)
    assert isinstance(there, HistoryUnavailableError)
    assert (there.code, str(there)) == ("unknown_commit", "unknown_commit")
