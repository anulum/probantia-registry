# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — append-only check over a history
"""Check in the git history of a store that records were only ever added.

A store itself cannot show that something was taken away. Its history can: every commit is compared
with each of its parents, so that a change is seen in the commit that made it, also when a later
merge hides it. Between a parent and a commit only one thing may happen inside the store: a new
regular file appears together with its sidecar.

The check reads commits only, and then compares the newest one with the folder on the disk. It uses
no list of what must be there. A file that was never committed and is deleted leaves no trace.

Examples
--------
>>> import tempfile
>>> with tempfile.TemporaryDirectory() as folder:
...     check_history(Path(folder) / "no-such-store", "HEAD")
Traceback (most recent call last):
...
probantia_registry.findings.HistoryUnavailableError: git_failed
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, get_args

from probantia_registry._entries import SIDECAR
from probantia_registry._git import Repository
from probantia_registry._store_files import Folder, open_store, shown
from probantia_registry.findings import HistoryUnavailableError, StoreError

__all__ = ["Change", "HistoryReport", "StoreState", "check_history", "state_at"]

type ChangeReason = Literal[
    "base_not_in_history",
    "deleted",
    "renamed",
    "rewritten",
    "mode_changed",
    "type_changed",
    "wrong_mode",
    "missing_sidecar",
    "sidecar_without_record",
    "not_on_disk",
    "other_on_disk",
    "not_committed",
]

#: Every reason, in the order of a report.
CHANGE_REASONS: tuple[ChangeReason, ...] = get_args(ChangeReason.__value__)
_RANK = {reason: rank for rank, reason in enumerate(CHANGE_REASONS)}
#: The mode of a regular file that is no program, the only one that a record has.
_REGULAR = "100644"
_ONE_COMMIT = re.compile(r"([0-9a-f]{40,64}) commit [0-9]+\n")
_COMPARE = (
    "diff-tree",
    "--stdin",
    "--root",
    "--diff-merges=separate",
    "-r",
    "--raw",
    "-z",
    "--no-abbrev",
    "--no-renames",
    "--ignore-submodules=none",
    "--relative",
    "--",
    ".",
)
# An hour stops only a run that hangs, and the answer holds some millions of files.
TIMEOUT_SECONDS = 3600.0
MAX_ANSWER_BYTES = 256 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Change:
    """One thing in the history that is no addition of a record.

    ``path`` is the file inside the store, or ``None`` when the finding is about the whole history.
    ``about`` holds the new path of a renamed file, the mode for a reason about modes, and the
    older commit that the history does not contain.
    """

    commit: str
    path: str | None
    reason: ChangeReason
    about: str | None = None


@dataclass(frozen=True, slots=True)
class HistoryReport:
    """Which commits were compared, and every change that is no addition, the oldest first."""

    head: str
    base: str | None
    commits: int
    changes: tuple[Change, ...]

    @property
    def sound(self) -> bool:
        """Whether nothing was found."""
        return not self.changes


@dataclass(frozen=True, slots=True)
class StoreState:
    """The files that a commit holds in the store, and what the check of the history found.

    Attributes
    ----------
    commit : str
        The commit of the state.
    paths : frozenset[str]
        The path inside the store of every file that the commit holds.
    history : HistoryReport
        The check of the whole history up to the newest commit. A commit that this history does
        not contain is a finding of it.
    """

    commit: str
    paths: frozenset[str]
    history: HistoryReport


@dataclass(frozen=True, slots=True)
class _Difference:
    """One file that differs between a parent and a commit, as git tells it."""

    path: str
    status: str
    modes: tuple[str, str]
    contents: tuple[str, str]


def _comparisons(answer: str) -> list[tuple[str, list[_Difference]]]:
    """Return each commit with what differs from one of its parents; a merge stands there often."""
    compared: list[tuple[str, list[_Difference]]] = []
    tokens = iter(answer.split("\0")[:-1])
    for token in tokens:
        if token.startswith(":"):
            before, after, old, new, status = token[1:].split(" ")
            compared[-1][1].append(_Difference(next(tokens), status, (before, after), (old, new)))
        else:
            compared.append((token, []))
    return compared


def _altered(difference: _Difference) -> Iterator[tuple[ChangeReason, str | None]]:
    """Tell what became of a file that is there before and after."""
    before, after = difference.modes
    if difference.status == "T":
        yield "type_changed", after
        return
    if difference.contents[0] != difference.contents[1]:
        yield "rewritten", None
    if before != after:
        yield "mode_changed", after


def _unpaired(repository: Repository, commit: str, added: set[str]) -> Iterator[Change]:
    """Name each new file whose record or sidecar the commit does not hold."""
    partners = {
        name: name.removesuffix(SIDECAR) if name.endswith(SIDECAR) else name + SIDECAR
        for name in added
    }
    lonely = [name for name, partner in partners.items() if partner not in added]
    if not lonely:
        return
    held = set(repository.ask("ls-tree", "-r", "-z", "--name-only", commit).split("\0"))
    for name in lonely:
        if partners[name] not in held:
            sidecar = name.endswith(SIDECAR)
            record = partners[name] if sidecar else name
            reason: ChangeReason = "sidecar_without_record" if sidecar else "missing_sidecar"
            yield Change(commit, shown(record), reason)


def _changes(
    repository: Repository, commit: str, differences: list[_Difference]
) -> Iterator[Change]:
    """Name everything between one parent and the commit that is no addition of a record."""
    added = [one for one in differences if one.status == "A"]
    named = {one.contents[1]: one.path for one in reversed(added)}
    for one in differences:
        path = shown(one.path)
        if one.status == "A":
            if one.modes[1] != _REGULAR:
                yield Change(commit, path, "wrong_mode", one.modes[1])
        elif one.status == "D":
            other = named.get(one.contents[0])
            if other is None:
                yield Change(commit, path, "deleted")
            else:
                yield Change(commit, path, "renamed", shown(other))
        else:
            yield from (Change(commit, path, *altered) for altered in _altered(one))
    yield from _unpaired(repository, commit, {one.path for one in added})


def _object_id(folder: Folder, name: str, object_format: str) -> str | None:
    """Return the name that git gives the bytes of a file, or ``None`` for what no store holds."""
    try:
        data = folder.read(name)
    except StoreError:
        return None
    digest = hashlib.new(object_format, usedforsecurity=False)
    digest.update(b"blob %d\0" % len(data))
    digest.update(data)
    return digest.hexdigest()


def _on_disk(root: Path, object_format: str) -> dict[str, str | None]:
    """Return what lies in the folder and in the folders below it, as git would name it."""
    found: dict[str, str | None] = {}
    with open_store(root) as store:
        for name in os.listdir(store.descriptor):
            try:
                with store.folder(name) as folder:
                    for one in os.listdir(folder.descriptor):
                        found[f"{name}/{one}"] = _object_id(folder, one, object_format)
            except StoreError:  # no folder
                found[name] = _object_id(store, name, object_format)
    return found


def _committed(repository: Repository, commit: str) -> dict[str, str]:
    """Return the name of the content of every file that a commit holds in the store."""
    files: dict[str, str] = {}
    for line in repository.ask("ls-tree", "-r", "-z", commit).split("\0")[:-1]:
        entry, path = line.split("\t", 1)
        files[path] = entry.split(" ")[2]
    return files


def _checkout(repository: Repository, commit: str, object_format: str) -> Iterator[Change]:
    """Hold the folder on the disk against the newest commit."""
    disk = _on_disk(repository.folder, object_format)
    committed = _committed(repository, commit)
    for path in disk.keys() | committed.keys():
        if path not in disk:
            yield Change(commit, shown(path), "not_on_disk")
        elif path not in committed:
            yield Change(commit, shown(path), "not_committed")
        elif disk[path] != committed[path]:
            yield Change(commit, shown(path), "other_on_disk")


def _in_order(changes: set[Change]) -> list[Change]:
    """Return the changes of one commit by path, then by the order of the reasons."""
    return sorted(changes, key=lambda one: (one.path or "", _RANK[one.reason], one.about or ""))


def _commit(repository: Repository, name: str) -> str:
    """Return the commit to which a name leads."""
    given = f"{shown(name)}^{{commit}}\n".encode()
    found = _ONE_COMMIT.fullmatch(repository.ask("cat-file", "--batch-check", given=given))
    if found is None:
        raise HistoryUnavailableError("unknown_commit")
    return found[1]


def check_history(
    store: Path,
    head: str,
    base: str | None = None,
    *,
    timeout: float = TIMEOUT_SECONDS,
    max_bytes: int = MAX_ANSWER_BYTES,
) -> HistoryReport:
    """Check that a history only ever added records, and that the folder is its newest state.

    Every commit that ``head`` contains and ``base`` does not is compared with each of its
    parents. A commit without a parent is compared with an empty store.

    Parameters
    ----------
    store : Path
        The folder of the store, inside a git repository with a checkout.
    head : str
        The newest commit, by any name that git knows, such as ``HEAD``.
    base : str | None
        The commit up to which the history was checked before. It is trusted: what happened before
        it is not looked at. Without it the whole history is checked.
    timeout : float
        Seconds after which one run of git is stopped; it is a guard against a run that hangs.
    max_bytes : int
        The longest answer of git that is read.

    Returns
    -------
    HistoryReport
        The two commits, the number of commits compared, and the findings: those of the older
        commits first, then by path and reason, and last those about the folder on the disk.

    Raises
    ------
    HistoryUnavailableError
        When the history cannot be read, or is known to be incomplete.

    Notes
    -----
    A base that ``head`` does not contain is a finding, because the history was then replaced. A
    folder that cannot be read raises ``OSError``.
    """
    repository = Repository(store, timeout=timeout, max_bytes=max_bytes)
    shallow, object_format = repository.ask(
        "rev-parse", "--is-shallow-repository", "--show-object-format"
    ).split()
    if shallow != "false":
        raise HistoryUnavailableError("shallow_history")
    newest = _commit(repository, head)
    oldest = None if base is None else _commit(repository, base)
    known = [] if oldest is None else [f"^{oldest}"]
    commits = repository.ask("rev-list", "--topo-order", "--reverse", newest, *known).split()
    found: dict[str, set[Change]] = {commit: set() for commit in commits}
    given = "".join(f"{commit}\n" for commit in commits).encode()
    for commit, differences in _comparisons(repository.ask(*_COMPARE, given=given)):
        found[commit].update(_changes(repository, commit, differences))
    changes = [change for commit in commits for change in _in_order(found[commit])]
    if oldest is not None and repository.ask("rev-list", "--max-count=1", oldest, f"^{newest}"):
        changes.insert(0, Change(newest, None, "base_not_in_history", oldest))
    changes += _in_order(set(_checkout(repository, newest, object_format)))
    return HistoryReport(newest, oldest, len(commits), tuple(changes))


def state_at(
    store: Path,
    commit: str,
    *,
    timeout: float = TIMEOUT_SECONDS,
    max_bytes: int = MAX_ANSWER_BYTES,
) -> StoreState:
    """Say which files a commit holds, and check the whole history that led from it to today.

    Records are only ever added, so the state at a commit is a part of the folder on the disk. That
    holds only when nothing was taken away, before the commit or after it, and when the folder is
    the newest state. Therefore everything up to ``HEAD`` is checked.

    Parameters
    ----------
    store : Path
        The folder of the store, inside a git repository with a checkout of ``HEAD``.
    commit : str
        The commit of the state, by any name that git knows.
    timeout : float
        Seconds after which one run of git is stopped; it is a guard against a run that hangs.
    max_bytes : int
        The longest answer of git that is read.

    Returns
    -------
    StoreState
        The commit, its files, and the report on the history, which must be sound before the files
        say anything.

    Notes
    -----
    A history that cannot be read raises
    :class:`~probantia_registry.findings.HistoryUnavailableError`, as in :func:`check_history`.
    """
    history = check_history(store, "HEAD", timeout=timeout, max_bytes=max_bytes)
    repository = Repository(store, timeout=timeout, max_bytes=max_bytes)
    asked = _commit(repository, commit)
    if repository.ask("rev-list", "--max-count=1", asked, f"^{history.head}"):
        absent = Change(history.head, None, "base_not_in_history", asked)
        history = replace(history, changes=(absent, *history.changes))
    return StoreState(asked, frozenset(_committed(repository, asked)), history)
