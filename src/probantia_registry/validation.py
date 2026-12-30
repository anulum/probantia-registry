# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — checking a whole store
"""Check a whole store: every file, every sidecar, every edge, and what the records say together.

The check lists everything that it finds, in one fixed order. It reads the store as it stands and
has no list of what must be there. A record that was deleted is noticed when another one names it;
a deleted record that nothing names can be seen only in the history of the store
(:mod:`probantia_registry.history`).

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
...     before = validate_store(Path(folder))
...     (Path(folder) / f"{stored.path}.sha256").unlink()
...     after = validate_store(Path(folder))
>>> before.nodes, before.sound
(1, True)
>>> [finding.reason for finding in after.findings]
['missing_sidecar']
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

from probantia_admission.record import Edge, Node

from probantia_registry._entries import FOLDERS, SIDECAR, Content, examine, named_digest
from probantia_registry._graph_rules import Graph, graph_findings, received_forms
from probantia_registry._store_files import Folder, open_store
from probantia_registry.event_reference import EventReference
from probantia_registry.findings import Finding, StoreError, StoreTooLargeError, in_order

__all__ = ["StoreReport", "validate_store"]

MAX_ENTRIES = 1_000_000


@dataclass(frozen=True, slots=True)
class StoreReport:
    """What a store holds and everything that is wrong with it.

    The counts are of the records that could be used. ``unarchived`` counts the domain records that
    a node names and whose received bytes the store does not hold; that is no fault, because the
    records of a domain stay with it.
    """

    nodes: int
    edges: int
    event_references: int
    originals: int
    unarchived: int
    findings: tuple[Finding, ...]

    @property
    def sound(self) -> bool:
        """Whether nothing was found."""
        return not self.findings


class _Reading:
    """One pass over the files of a store."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.left = limit
        self.graph = Graph()
        self.found: list[Finding] = []

    def names(self, folder: Folder) -> list[str]:
        """Return the entries of a folder in the order of their names, and count them."""
        with os.scandir(folder.descriptor) as entries:
            names = [entry.name for entry in islice(entries, self.left + 1)]
        self.left -= len(names)
        if self.left < 0:
            raise StoreTooLargeError(self.limit)
        return sorted(names)

    def keep(self, sha256: str, content: Content | None) -> None:
        """Take a record into the graph."""
        if isinstance(content, Node):
            self.graph.nodes[sha256] = content
        elif isinstance(content, Edge):
            self.graph.edges[sha256] = content
        elif isinstance(content, EventReference):
            self.graph.events[sha256] = content
        elif content is not None:
            self.graph.originals.add(sha256)

    def read_folder(self, folder: Folder) -> None:
        """Examine every file of one kind, and name every entry that is none."""
        names = self.names(folder)
        digests = {name: named_digest(folder.path, name) for name in names}
        for name, sha256 in digests.items():
            if sha256 is not None:
                examined = examine(folder, sha256)
                self.found += examined.findings
                self.keep(sha256, examined.content)
            elif named_digest(folder.path, name.removesuffix(SIDECAR)) is None:
                self.found.append(Finding(folder.place(name), "unexpected_entry"))
            elif name.removesuffix(SIDECAR) not in digests:
                record = folder.place(name.removesuffix(SIDECAR))
                self.found.append(Finding(record, "sidecar_without_record"))

    def read(self, store: Folder) -> None:
        """Examine every folder of the store."""
        for name in self.names(store):
            if name not in FOLDERS:
                self.found.append(Finding(store.place(name), "unexpected_entry"))
                continue
            try:
                with store.folder(name) as folder:
                    self.read_folder(folder)
            except StoreError as refusal:
                self.found.append(refusal.finding)


def validate_store(root: Path, *, max_entries: int = MAX_ENTRIES) -> StoreReport:
    """Check every file of a store and everything that its records say about each other.

    A record takes part in the checks between records only when its bytes are sound and lie at
    their place; a fault of its sidecar alone does not keep it out. The records are held in memory
    together, the archived bytes are not.

    Parameters
    ----------
    root : Path
        The folder of the store. A path that is itself a symbolic link is not opened.
    max_entries : int
        The number of files and folders that the check looks at before it gives up.

    Returns
    -------
    StoreReport
        The counts and every finding, by path, then by the order of the reasons. An empty store is
        sound.

    Notes
    -----
    A store with more entries than allowed raises
    :class:`~probantia_registry.findings.StoreTooLargeError`, and a file or folder that cannot be
    read raises ``OSError``. Nothing is then known of the store.
    """
    reading = _Reading(max_entries)
    with open_store(root) as store:
        reading.read(store)
    graph = reading.graph
    return StoreReport(
        nodes=len(graph.nodes),
        edges=len(graph.edges),
        event_references=len(graph.events),
        originals=len(graph.originals),
        unarchived=len(received_forms(graph) - graph.originals),
        findings=in_order([*reading.found, *graph_findings(graph)]),
    )
