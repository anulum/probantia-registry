# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — reading the files of a store
"""Read every file of a store once, or only the named ones, and keep the records that can be used."""

from __future__ import annotations

import os
from collections.abc import Set
from itertools import islice
from pathlib import Path

from probantia_admission.record import Edge, Node

from probantia_registry._entries import FOLDERS, SIDECAR, Content, examine, named_digest
from probantia_registry._graph_rules import Graph
from probantia_registry._store_files import Folder, open_store
from probantia_registry.event_reference import EventReference
from probantia_registry.findings import Finding, StoreError, StoreTooLargeError

MAX_ENTRIES = 1_000_000


class Reading:
    """One pass over the files of a store.

    Parameters
    ----------
    limit : int
        The number of files and folders that the pass looks at before it gives up.
    only : Set[str] | None
        The files that belong to the asked state, by their paths inside the store; everything else
        is passed over as if it were not there. ``None`` stands for the store as it lies.
    """

    def __init__(self, limit: int, only: Set[str] | None = None) -> None:
        self.limit = limit
        self.left = limit
        self.only = None if only is None else only | {path.split("/", 1)[0] for path in only}
        self.graph = Graph()
        self.found: list[Finding] = []

    def names(self, folder: Folder) -> list[str]:
        """Return the entries of a folder that belong to the asked state, in the order of names.

        Every entry counts towards the limit, also one that is passed over.
        """
        with os.scandir(folder.descriptor) as entries:
            names = [entry.name for entry in islice(entries, self.left + 1)]
        self.left -= len(names)
        if self.left < 0:
            raise StoreTooLargeError(self.limit)
        only, inside = self.only, f"{folder.path}/" if folder.path else ""
        return sorted(name for name in names if only is None or inside + name in only)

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
        digests = {name: named_digest(folder.path, name) for name in self.names(folder)}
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


def read_store(root: Path, *, max_entries: int, only: Set[str] | None = None) -> Reading:
    """Read a store and return what was found in its files, before the rules between them."""
    reading = Reading(max_entries, only)
    with open_store(root) as store:
        reading.read(store)
    return reading
