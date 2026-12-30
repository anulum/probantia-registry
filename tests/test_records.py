# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of reading sound records
"""Read the records of a store now and at earlier commits, and refuse every store with a fault."""

from __future__ import annotations

from collections.abc import Callable
from operator import setitem
from pathlib import Path
from typing import Any, cast

import pytest
from probantia_admission.record import record_sha256

from git_repositories import Repository, git, outside
from probantia_registry.event_reference import event_reference_bytes
from probantia_registry.findings import HistoryUnavailableError, StoreTooLargeError
from probantia_registry.history import Change, state_at
from probantia_registry.records import UnsoundStoreError, read_records
from study_records import Study, digest, put, study


def refused(root: Path, commit: str | None = None) -> tuple[int, int]:
    """Return the numbers of findings and of changes with which a store is refused."""
    with pytest.raises(UnsoundStoreError) as unsound:
        read_records(root, commit)
    return unsound.value.findings, unsound.value.changes


@pytest.fixture
def repository(tmp_path: Path) -> Repository:
    """Return a repository with an empty first commit."""
    made = Repository(tmp_path / "repository")
    made.commit()
    return made


def held(made: Study) -> tuple[set[str], set[str]]:
    """Return the digests of the nodes and of the edges of a study."""
    return {made.sha(name) for name in made.nodes}, {record_sha256(edge) for edge in made.edges}


def test_a_sound_store_gives_every_node_and_every_edge(tmp_path: Path) -> None:
    """Return the records under their digests, and nothing that could be changed."""
    made = study()
    made.write(tmp_path)
    records = read_records(tmp_path)
    assert (set(records.nodes), set(records.edges)) == held(made)
    assert records.commit is None
    assert records.nodes[made.sha("idea")] == made.nodes["idea"]
    assert all(record_sha256(edge) == sha256 for sha256, edge in records.edges.items())
    with pytest.raises(TypeError, match="item assignment"):
        setitem(cast("Any", records.nodes), "0" * 64, made.nodes["idea"])


def test_events_and_archived_bytes_come_with_the_records(tmp_path: Path) -> None:
    """Return each reference and each original under its digest, and no other."""
    made = study()
    made.originals += [f"archived {number}".encode() for number in range(5)]
    made.write(tmp_path)
    records = read_records(tmp_path)
    assert {digest(event_reference_bytes(one)): one for one in made.events} == records.events
    assert {digest(data): data for data in made.originals} == records.originals
    assert (len(records.originals), list(records.originals)) == (
        len(made.originals),
        sorted(digest(data) for data in made.originals),
    )
    assert records.originals.get("0" * 64) is None
    with pytest.raises(TypeError, match="item assignment"):
        setitem(cast("Any", records.events), "0" * 64, made.events[0])


def test_archived_bytes_are_verified_when_they_are_asked_for(tmp_path: Path) -> None:
    """Refuse bytes that were changed after the check, and say when they are gone."""
    made = study()
    made.write(tmp_path)
    records = read_records(tmp_path)
    sha256 = digest(made.originals[0])
    (tmp_path / "original" / sha256).chmod(0o644)
    (tmp_path / "original" / sha256).write_bytes(b"other bytes")
    with pytest.raises(UnsoundStoreError) as unsound:
        records.originals[sha256]
    assert (unsound.value.findings, unsound.value.changes) == (1, 0)
    (tmp_path / "original" / sha256).unlink()
    with pytest.raises(FileNotFoundError):
        records.originals[sha256]


def test_a_commit_gives_the_events_and_bytes_that_it_held(repository: Repository) -> None:
    """Leave out what a later commit added."""
    made = study()
    made.lay(repository.store)
    first = repository.commit()
    later = b"archived later"
    put(repository.store, f"original/{digest(later)}", later)
    repository.commit()
    records = read_records(repository.store, first)
    assert set(records.originals) == {digest(data) for data in made.originals}
    assert set(records.events) == {digest(event_reference_bytes(one)) for one in made.events}
    assert read_records(repository.store, "HEAD").originals[digest(later)] == later


def test_a_fault_in_a_file_or_between_records_gives_none(tmp_path: Path) -> None:
    """Count the findings, whether the files or only the rules between the records are broken."""
    made = study()
    made.write(tmp_path)
    (tmp_path / "edge" / "stray").write_bytes(b"")
    assert refused(tmp_path) == (1, 0)
    (tmp_path / "edge" / "stray").unlink()
    verdict = tmp_path / "verdict_ref" / f"{made.sha('verdict')}.json"
    verdict.unlink()
    assert refused(tmp_path) == (2, 0)
    verdict.with_name(f"{verdict.name}.sha256").unlink()
    assert refused(tmp_path) == (1, 0)


def test_the_refusal_says_how_much_is_wrong() -> None:
    """Write both numbers in words, one and several."""
    several = "the store is not sound: 2 findings, 1 change in its history"
    assert str(UnsoundStoreError(2, 1)) == several
    one = "the store is not sound: 1 finding, 0 changes in its history"
    assert str(UnsoundStoreError(1, 0)) == one


def test_a_commit_gives_what_it_held(repository: Repository) -> None:
    """Return nothing, then the study, then more, by whatever name a commit is asked for."""
    empty = repository.head()
    made = study()
    made.lay(repository.store)
    first = repository.commit()
    git(repository.root, "tag", "first")
    repository.added("more")
    for name in (first, "first", "HEAD~1", first[:12]):
        records = read_records(repository.store, name)
        assert ((set(records.nodes), set(records.edges)), records.commit) == (held(made), first)
    records = read_records(repository.store, empty)
    assert (dict(records.nodes), dict(records.edges), records.commit) == ({}, {}, empty)
    newest = read_records(repository.store, "HEAD")
    assert newest.commit == repository.head()
    assert newest.nodes == read_records(repository.store).nodes


def _delete(repository: Repository) -> None:
    repository.added("one")
    path = repository.added("two")
    for name in (path, f"{path}.sha256"):
        (repository.store / name).unlink()
    repository.commit()


def test_a_deletion_before_or_after_the_commit_refuses_it(repository: Repository) -> None:
    """Find the two deleted files whatever state is asked for, since the state could lack them."""
    first = repository.head()
    _delete(repository)
    repository.added("three")
    for commit in (first, "HEAD~2", "HEAD~1", "HEAD"):
        assert refused(repository.store, commit) == (0, 2)
    assert dict(read_records(repository.store).nodes) == {}


def test_a_folder_that_is_not_the_newest_state_refuses_every_commit(
    repository: Repository,
) -> None:
    """Ask about no commit while the folder holds more or less than the newest one."""
    path = repository.added("one")
    repository.add("two")
    assert refused(repository.store, "HEAD~1") == (0, 2)
    repository.commit()
    (repository.store / path).unlink()
    assert refused(repository.store, "HEAD~1") == (0, 1)


def test_a_commit_of_another_history_is_refused(repository: Repository) -> None:
    """Name the commit that the history of the folder does not contain."""
    repository.added("zero")
    git(repository.root, "checkout", "--quiet", "-b", "aside")
    repository.added("aside")
    aside = repository.head()
    git(repository.root, "checkout", "--quiet", "main")
    repository.added("one")
    state = state_at(repository.store, "aside")
    newest = repository.head()
    assert state.history.changes == (Change(newest, None, "base_not_in_history", aside),)
    assert (state.commit, state.history.head, state.history.base) == (aside, newest, None)
    assert refused(repository.store, "aside") == (0, 1)
    path = repository.added("two")
    (repository.store / path).unlink()
    newest = repository.commit()
    assert state_at(repository.store, "aside").history.changes == (
        Change(newest, None, "base_not_in_history", aside),
        Change(newest, path, "deleted"),
    )
    assert refused(repository.store, "aside") == (0, 2)


def test_the_limit_of_an_answer_holds_for_the_asked_state_too(repository: Repository) -> None:
    """Give up on the long list of another branch when that of the newest commit is short."""
    repository.added("zero")
    git(repository.root, "checkout", "--quiet", "-b", "aside")
    for number in range(20):
        repository.add(f"record {number}")
    repository.commit()
    git(repository.root, "checkout", "--quiet", "main")
    repository.added("one")
    assert len(state_at(repository.store, "aside", max_bytes=10_000).paths) == 42
    with pytest.raises(HistoryUnavailableError, match="history_too_large"):
        state_at(repository.store, "aside", max_bytes=1_000)
    assert len(state_at(repository.store, "HEAD", max_bytes=1_000).paths) == 4


def test_a_state_holds_its_own_files_only(repository: Repository) -> None:
    """List the files of the commit alone."""
    path = repository.added("one")
    then = repository.head()
    repository.added("two")
    assert state_at(repository.store, then).paths == {path, f"{path}.sha256"}
    state = state_at(repository.store, "HEAD")
    assert (len(state.paths), state.history.sound, state.history.commits) == (4, True, 3)


def _stray_file(store: Path) -> None:
    (store / "stray").write_bytes(b"")


def _stray_in_folder(store: Path) -> None:
    (store / "original").mkdir(exist_ok=True)
    (store / "original" / "stray").write_bytes(b"")


@pytest.mark.parametrize(("spoil", "findings"), [(_stray_file, 1), (_stray_in_folder, 1)])
def test_an_entry_that_is_no_record_counts_where_it_was_committed(
    repository: Repository, spoil: Callable[[Path], None], findings: int
) -> None:
    """Refuse the state that holds the entry; the history already refuses what lacks a sidecar."""
    spoil(repository.store)
    repository.commit()
    assert refused(repository.store) == (findings, 0)
    assert refused(repository.store, "HEAD") == (0, 1)


@pytest.mark.parametrize("place", ["stray", "edge/stray"])
def test_what_came_later_spoils_no_earlier_state(repository: Repository, place: str) -> None:
    """Answer for the sound state before somebody added a file that is no record."""
    made = study()
    made.lay(repository.store)
    sound = repository.commit()
    for name in (place, f"{place}.sha256"):
        (repository.store / name).write_bytes(b"")
    repository.commit()
    assert refused(repository.store) == refused(repository.store, "HEAD") == (2, 0)
    records = read_records(repository.store, sound)
    assert (set(records.nodes), set(records.edges)) == held(made)


def test_what_came_later_counts_towards_the_limit(repository: Repository) -> None:
    """Look at one folder and four files, although the asked commit held two of them."""
    repository.added("one")
    then = repository.head()
    repository.added("two")
    assert read_records(repository.store, then, max_entries=5).commit == then
    with pytest.raises(StoreTooLargeError):
        read_records(repository.store, then, max_entries=4)


def test_what_cannot_be_read_is_told_apart(tmp_path: Path, repository: Repository) -> None:
    """Raise what stopped the reading, and never return a part of the records."""
    with pytest.raises(FileNotFoundError):
        read_records(tmp_path / "missing")
    repository.added("one")
    with pytest.raises(StoreTooLargeError):
        read_records(repository.store, max_entries=2)
    assert dict(read_records(repository.store, max_entries=3).nodes) == {}
    for store, commit in ((repository.store, "nothing"), (outside(tmp_path / "alone"), "HEAD")):
        with pytest.raises(HistoryUnavailableError):
            read_records(store, commit)
