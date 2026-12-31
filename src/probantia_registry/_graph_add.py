# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — taking a draft into a store
"""Hold the records of a draft together with those of a store, and write them when all is sound.

A draft may complete what a store lacks, such as the decision to a request. So the store is judged
as it would be afterwards, and nothing is written unless that is sound.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from probantia_admission.record import Edge, Node, record_sha256

from probantia_registry._command_report import unavailable
from probantia_registry._entries import EDGES, ORIGINALS, file_name
from probantia_registry._graph_rules import Graph, graph_findings
from probantia_registry._reading import MAX_ENTRIES, Reading, read_store
from probantia_registry._store_files import read_below
from probantia_registry._strict_json import JsonValue
from probantia_registry.findings import Finding, StoreError, StoreTooLargeError, in_order
from probantia_registry.graph_draft import (
    DraftError,
    DraftFileError,
    GraphDraft,
    read_draft,
)
from probantia_registry.store import Store, Stored

type _Report = tuple[dict[str, JsonValue], int]


@dataclass(frozen=True, slots=True)
class _Entry:
    """One record, or the path of one file, with its name in the draft and its place in a store."""

    where: str
    folder: str
    sha256: str
    content: Node | Edge | str

    @property
    def path(self) -> str:
        """The path inside the store."""
        return f"{self.folder}/{file_name(self.folder, self.sha256)}"

    def as_dict(self, state: str) -> dict[str, JsonValue]:
        """Return what a report says about the entry."""
        return {"where": self.where, "path": self.path, "sha256": self.sha256, "state": state}


def _entries(draft: GraphDraft) -> list[_Entry]:
    """Return everything that a draft puts into a store, in the order of writing."""
    return [
        *(
            _Entry(f"originals.{at}", ORIGINALS, sha256, path)
            for at, (path, sha256) in enumerate(draft.originals.items())
        ),
        *(
            _Entry(f"nodes.{name}", node.payload.kind, record_sha256(node), node)
            for name, node in draft.nodes.items()
        ),
        *(
            _Entry(f"edges.{at}", EDGES, record_sha256(edge), edge)
            for at, edge in enumerate(draft.edges)
        ),
    ]


def _findings(reading: Reading, entries: list[_Entry]) -> list[JsonValue]:
    """Return what would be wrong with the store after adding the entries, by the draft's names."""
    graph = reading.graph
    joined = Graph(dict(graph.nodes), dict(graph.edges), graph.events, set(graph.originals))
    for one in entries:
        if isinstance(one.content, Node):
            joined.nodes[one.sha256] = one.content
        elif isinstance(one.content, Edge):
            joined.edges[one.sha256] = one.content
        else:
            joined.originals.add(one.sha256)
    places = {one.path: one.where for one in entries}
    names = {one.sha256: one.where for one in entries}

    def told(found: Finding) -> JsonValue:
        about = None if found.about is None else names.get(found.about, found.about)
        return {
            "where": places.get(found.path, found.path),
            "reason": found.reason,
            "about": about,
        }

    return [told(found) for found in in_order([*reading.found, *graph_findings(joined)])]


def _write(store: Store, folder: Path, entry: _Entry) -> Stored:
    """Write one entry; a file is read again and must still have its digest."""
    if isinstance(entry.content, str):
        return store.write_original(read_below(folder, entry.content), entry.sha256)
    return store.write_record(entry.content)


def _written(store: Store, folder: Path, entries: list[_Entry]) -> _Report:
    """Write the entries one after the other and stop at the first that does not go in."""
    done: list[JsonValue] = []
    for one in entries:
        try:
            done.append(one.as_dict(_write(store, folder, one).state))
        except StoreError as error:
            refused: dict[str, JsonValue] = {"status": "refused", "code": error.reason}
            return {**refused, "where": one.where, "path": error.path, "entries": done}, 2
        except OSError:
            # The store does not take it, or a file beside the draft is no longer there.
            stopped: dict[str, JsonValue] = {"status": "unavailable", "code": "not_written"}
            return {**stopped, "where": one.where, "entries": done}, 3
    return {"status": "added", "entries": done}, 0


def take_draft(root: Path, path: Path, *, write: bool) -> _Report:
    """Return the report and the exit code of a command that checks or adds a draft."""
    try:
        entries = _entries(read_draft(path))
    except DraftFileError as error:
        return {"status": "unavailable", "code": error.code, "where": error.where}, 3
    except DraftError as error:
        said: dict[str, JsonValue] = {"where": error.where, "detail": error.detail}
        return {"status": "refused", "code": error.code, **said}, 2
    try:
        reading = read_store(root, max_entries=MAX_ENTRIES)
    except (OSError, StoreTooLargeError) as error:
        return {"status": "unavailable", "code": unavailable(error)}, 3
    findings = _findings(reading, entries)
    if findings:
        return {"status": "findings", "findings": findings}, 2
    if write:
        return _written(Store(root), path.parent, entries)
    graph = reading.graph
    held = graph.nodes.keys() | graph.edges.keys() | graph.originals
    return {
        "status": "sound",
        "entries": [one.as_dict("found" if one.sha256 in held else "new") for one in entries],
    }, 0
