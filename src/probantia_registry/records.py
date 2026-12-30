# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — the sound records of a store
"""Read the records of a store that is sound, as it lies on the disk or as it stood at a commit.

A question about a store with a fault could leave out the very record that has the fault, and that
record could be the failure. So a store with any finding gives no records at all.

Examples
--------
>>> import tempfile
>>> from probantia_admission.payload import Hypothesis
>>> from probantia_admission.record import ArtifactIdentity, Node
>>> from probantia_registry.store import Store
>>> identity = ArtifactIdentity("example-producer", "1.0.0", "0" * 40, "role-a1")
>>> node = Node(identity, Hypothesis("The mode is damped.", "One model.", "A review."))
>>> with tempfile.TemporaryDirectory() as folder:
...     stored = Store(Path(folder)).write_record(node)
...     records = read_records(Path(folder))
...     (Path(folder) / f"{stored.path}.sha256").unlink()
...     read_records(Path(folder))
Traceback (most recent call last):
...
probantia_registry.records.UnsoundStoreError: the store is not sound: 1 finding, 0 changes in its history
>>> list(records.nodes) == [stored.sha256]
True
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from probantia_admission.record import Edge, Node

from probantia_registry._graph_rules import graph_findings
from probantia_registry._reading import MAX_ENTRIES, read_store
from probantia_registry.findings import in_order
from probantia_registry.history import state_at

__all__ = ["Records", "UnsoundStoreError", "read_records"]


@dataclass(frozen=True, slots=True)
class Records:
    """The nodes and edges of a sound store.

    Attributes
    ----------
    nodes : Mapping[str, Node]
        Every node by its digest.
    edges : Mapping[str, Edge]
        Every edge by its digest.
    commit : str | None
        The commit at which the store held them, or ``None`` for the folder as it lies.
    """

    nodes: Mapping[str, Node]
    edges: Mapping[str, Edge]
    commit: str | None = None


class UnsoundStoreError(Exception):
    """The store or its history has a fault, so no question about it has an answer.

    Parameters
    ----------
    findings : int
        The number of findings in the files and between the records.
    changes : int
        The number of changes in the history that are no additions.
    """

    def __init__(self, findings: int, changes: int) -> None:
        super().__init__(findings, changes)
        self.findings = findings
        self.changes = changes

    def __str__(self) -> str:
        """Return both numbers in words."""
        findings = f"{self.findings} finding{'' if self.findings == 1 else 's'}"
        changes = f"{self.changes} change{'' if self.changes == 1 else 's'}"
        return f"the store is not sound: {findings}, {changes} in its history"


def read_records(
    root: Path, commit: str | None = None, *, max_entries: int = MAX_ENTRIES
) -> Records:
    """Read every record of a store, or every record that it held at a commit.

    Parameters
    ----------
    root : Path
        The folder of the store. With a commit it lies in a git repository with a checkout of the
        newest commit.
    commit : str | None
        The commit whose state is asked for, by any name that git knows; the folder as it lies when
        omitted. The folder alone cannot show that a record was taken away. A commit can, because
        the whole history is then checked, before the commit and after it.
    max_entries : int
        The number of files and folders that are looked at before the reading gives up.

    Returns
    -------
    Records
        The nodes and the edges.

    Raises
    ------
    UnsoundStoreError
        When the history or the asked state has a fault.

    Notes
    -----
    What stops a check of the store or of its history stops this reading with the same exception:
    :class:`~probantia_registry.findings.StoreTooLargeError`,
    :class:`~probantia_registry.findings.HistoryUnavailableError` or ``OSError``.
    """
    state = None if commit is None else state_at(root, commit)
    if state is not None and not state.history.sound:
        raise UnsoundStoreError(0, len(state.history.changes))
    reading = read_store(root, max_entries=max_entries, only=None if state is None else state.paths)
    findings = in_order([*reading.found, *graph_findings(reading.graph)])
    if findings:
        raise UnsoundStoreError(len(findings), 0)
    return Records(
        MappingProxyType(reading.graph.nodes),
        MappingProxyType(reading.graph.edges),
        None if state is None else state.commit,
    )
