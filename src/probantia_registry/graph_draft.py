# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — many records in one draft
"""Read many records from one draft, in which names stand where a record holds a digest.

A freeze names its frame by a digest, a request names the frame again, and an edge names both its
ends. Whoever writes such records by hand has to compute every digest in the right order. In a
draft each record has a name, and a payload may say ``{"$record": "frame"}`` instead of a digest.
``{"$file": "plan.md"}`` stands for the digest of a file beside the draft, and
``{"$canonical": "score.json"}`` for the digest of a JSON file in its RFC 8785 form. No record has
a member that begins with a dollar sign, so a reference is never mistaken for content.

Everything else in the draft is what the record will say. Nothing is added, guessed or repaired.

Examples
--------
>>> import json, tempfile
>>> from pathlib import Path
>>> draft = {
...     "schema_id": "probantia_registry.graph_draft.v1",
...     "artifact_identity": {
...         "producer_distribution": "example-producer",
...         "producer_version": "1.0.0",
...         "producer_commit_sha": "0" * 40,
...         "author_role_id": "role-a1",
...     },
...     "nodes": {
...         "request": {
...             "node_kind": "request",
...             "payload": {
...                 "frame_sha256": {"$record": "frame"},
...                 "question": "Is the mode damped?",
...                 "requested_adapter": "sweep",
...                 "expected_result_type": "a ratio",
...             },
...         },
...         "frame": {
...             "node_kind": "protocol_frame",
...             "payload": {
...                 "version": "0.1",
...                 "text_sha256": {"$file": "plan.md"},
...                 "domain_choices_sha256": "0" * 64,
...                 "verdict_sha256s": [],
...                 "replay_capsule": {
...                     "environment_kind": "wheelhouse",
...                     "environment_sha256": "0" * 64,
...                     "source_date_epoch": 315532800,
...                     "schema_version": "1.0.0",
...                 },
...             },
...         },
...     },
...     "edges": [
...         {"edge_kind": "requests", "from": "request", "to": "frame", "anchor_reference": None}
...     ],
...     "originals": ["plan.md"],
... }
>>> with tempfile.TemporaryDirectory() as folder:
...     written = Path(folder, "plan.md").write_text("Measure it ten times.")
...     written = Path(folder, "draft.json").write_text(json.dumps(draft))
...     graph = read_draft(Path(folder, "draft.json"))
>>> list(graph.nodes)
['frame', 'request']
>>> from probantia_admission.record import record_sha256
>>> graph.nodes["request"].payload.frame_sha256 == record_sha256(graph.nodes["frame"])
True
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from graphlib import CycleError, TopologicalSorter
from pathlib import Path, PurePosixPath
from typing import Literal, cast

from probantia_admission.payload import RecordError
from probantia_admission.record import Edge, Node, Projection, project_record

from probantia_registry._closed_form import listed, members, read_strictly
from probantia_registry._store_files import MAX_FILE_BYTES, read_below, read_outside
from probantia_registry._strict_json import JsonValue, canonical_bytes, canonical_sha256
from probantia_registry.findings import StoreError

__all__ = ["DraftError", "DraftFileError", "GraphDraft", "read_draft", "resolve_draft"]

SCHEMA_ID = "probantia_registry.graph_draft.v1"
_RECORD_SCHEMA_ID = "probantia_admission.record_identity.v1"
_MEMBERS = ("artifact_identity", "edges", "nodes", "originals", "schema_id")
_IDENTITY = (
    "author_role_id",
    "producer_commit_sha",
    "producer_distribution",
    "producer_version",
)
# A name is shorter than a digest, so one of the two never looks like the other.
_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,62}")
_DIGEST = re.compile(r"[0-9a-f]{64}")
#: What a reference can stand for: a node of the draft, the bytes of a file, or its JSON value.
_FORMS = ("$record", "$file", "$canonical")


#: The refusals that only a draft has; all others are those of the record package and of a file.
type DraftCode = Literal[
    "invalid_name",
    "invalid_reference",
    "names_in_a_circle",
    "path_outside",
    "repeated_record",
    "unknown_name",
]


class _RuleError(Exception):
    """A rule of the draft that does not hold, before its place is known."""

    def __init__(self, code: DraftCode, detail: str) -> None:
        super().__init__(code, detail)
        self.code = code
        self.detail = detail


class DraftError(ValueError):
    """What is wrong with a draft, and where in it.

    Parameters
    ----------
    code : str
        One of the codes of this module, of the record package or of a file that no store takes.
    where : str
        The place in the draft: ``draft``, ``nodes.NAME``, ``edges.NUMBER`` or
        ``originals.NUMBER``, counted from zero.
    detail : str
        The rule that failed. It names members, never their content.
    """

    def __init__(self, code: str, where: str, detail: str) -> None:
        super().__init__(code, where, detail)
        self.code = code
        self.where = where
        self.detail = detail

    def __str__(self) -> str:
        """Return the place, the code and the rule in one line."""
        return f"{self.where}: {self.code}: {self.detail}"


class DraftFileError(DraftError):
    """The draft, or a file that it names, is not there or cannot be read."""


@dataclass(frozen=True, slots=True)
class GraphDraft:
    """The records of a draft in their one form.

    Attributes
    ----------
    nodes : Mapping[str, Node]
        Every node by its name in the draft. A node stands after every node that it names.
    edges : tuple[Edge, ...]
        The edges in the order of the draft.
    originals : Mapping[str, str]
        The digest of every file whose bytes belong into the store, by its path beside the draft.
    """

    nodes: Mapping[str, Node]
    edges: tuple[Edge, ...]
    originals: Mapping[str, str]


def _at[Value](where: str, read: Callable[[], Value]) -> Value:
    """Return what a reader gives, and name the place in the draft when it fails."""
    try:
        return read()
    except (RecordError, _RuleError) as error:
        raise DraftError(error.code, where, error.detail) from None
    except StoreError as error:
        raise DraftError(error.reason, where, "a file must be one that a store takes") from None
    except OSError:
        raise DraftFileError("file_unavailable", where, "a file cannot be read") from None


def _below(path: str) -> str:
    """Return a path that is written in the one plain way and stays below its folder."""
    plain = PurePosixPath(path)
    parts = plain.parts
    if not parts or str(plain) != path or "\0" in path or parts[0] == "/" or ".." in parts:
        raise _RuleError("path_outside", "a path must lead to a file below the draft's folder")
    return path


def _reference(value: JsonValue) -> tuple[str, str] | None:
    """Return the form and the target of a reference, and nothing for any other value."""
    if not isinstance(value, dict) or not any(name.startswith("$") for name in value):
        return None
    (form, target), *others = value.items()
    if others or form not in _FORMS or not isinstance(target, str):
        raise _RuleError(
            "invalid_reference", f"a reference has one member, a text: {', '.join(_FORMS)}"
        )
    return form, target


def _resolved(value: JsonValue, digest: Callable[[str, str], str]) -> JsonValue:
    """Return a value in which a digest stands for every reference."""
    reference = _reference(value)
    if reference is not None:
        return digest(*reference)
    if isinstance(value, dict):
        return {name: _resolved(one, digest) for name, one in value.items()}
    if isinstance(value, list):
        return [_resolved(one, digest) for one in value]
    return value


def _needed(value: JsonValue) -> list[str]:
    """Return the names of the nodes to which a value refers, each once."""
    names: dict[str, None] = {}

    def note(form: str, target: str) -> str:
        if form == "$record":
            names[target] = None
        return target

    _resolved(value, note)
    return list(names)


def _in_order(needs: Mapping[str, Sequence[str]]) -> list[str]:
    """Return the names so that each stands after those that it needs."""
    try:
        return [name for name in TopologicalSorter(needs).static_order() if name in needs]
    except CycleError as error:
        circle: list[str] = error.args[1]
        where = f"nodes.{min(circle)}"
    raise DraftError("names_in_a_circle", where, "a node cannot name itself, also not by others")


class _Records:
    """The records of one draft, made one after the other, and the digests of those made so far."""

    def __init__(self, identity: JsonValue, folder: Path) -> None:
        given = members(identity, _IDENTITY, "artifact_identity")
        self._identity: dict[str, JsonValue] = {
            **dict(zip(_IDENTITY, given, strict=True)),
            "schema_id": _RECORD_SCHEMA_ID,
        }
        self._folder = folder
        self._digests: dict[str, str] = {}
        self._known: set[str] = set()

    def digest(self, form: str, target: str) -> str:
        """Return the digest for which a reference stands."""
        if form == "$record":
            if target not in self._digests:
                raise _RuleError("unknown_name", "a reference must name a node of the draft")
            return self._digests[target]
        data = read_below(self._folder, _below(target))
        if form == "$file":
            return hashlib.sha256(data).hexdigest()
        return canonical_sha256(read_strictly(data, MAX_FILE_BYTES))

    def _made(self, content: dict[str, JsonValue]) -> Projection:
        """Return a record in its one form, with a digest for every reference."""
        resolved = {name: _resolved(value, self.digest) for name, value in content.items()}
        made = project_record(canonical_bytes({"artifact_identity": self._identity, **resolved}))
        if made.record_sha256 in self._known:
            raise _RuleError("repeated_record", "another record of the draft says the same")
        self._known.add(made.record_sha256)
        return made

    def node(self, name: str, value: JsonValue) -> Node:
        """Return a node and keep its digest under its name."""
        kind, payload = members(value, ("node_kind", "payload"), "the node")
        made = self._made({"node_kind": kind, "payload": payload})
        self._digests[name] = made.record_sha256
        # A record without a member ``edge_kind`` is a node or is refused.
        return cast("Node", made.record)

    def _end(self, value: JsonValue) -> str:
        """Return the digest of one end of an edge, given as a name or as a digest."""
        if isinstance(value, str) and value in self._digests:
            return self._digests[value]
        if isinstance(value, str) and _DIGEST.fullmatch(value) is not None:
            return value
        raise _RuleError("unknown_name", "an end must be a node of the draft or a digest")

    def edge(self, value: JsonValue) -> Edge:
        """Return an edge between two nodes."""
        names = ("anchor_reference", "edge_kind", "from", "to")
        anchor, kind, source, target = members(value, names, "the edge")
        content: dict[str, JsonValue] = {
            "anchor_reference": anchor,
            "edge_kind": kind,
            "from_sha256": self._end(source),
            "to_sha256": self._end(target),
        }
        # A record with a member ``edge_kind`` is an edge or is refused.
        return cast("Edge", self._made(content).record)


def _named_nodes(value: JsonValue) -> dict[str, JsonValue]:
    """Return the nodes of a draft by their names."""
    if not isinstance(value, dict):
        raise RecordError("wrong_type", "nodes is no object")
    if not all(_NAME.fullmatch(name) for name in value):
        raise _RuleError(
            "invalid_name",
            "a name has at most 63 lowercase letters, digits, dots, dashes and underscores",
        )
    return value


def _paths(value: JsonValue) -> list[str]:
    """Return the paths of the files whose bytes belong into the store."""
    paths = [path for path in listed(value, "originals") if isinstance(path, str)]
    if len(paths) != len(listed(value, "originals")):
        raise RecordError("wrong_type", "originals holds something else than paths")
    if len(set(paths)) != len(paths):
        raise RecordError("duplicate_member", "originals names a file twice")
    return paths


def _opened(data: bytes) -> list[JsonValue]:
    """Return the members of a draft in the order of their names, after checking the schema."""
    given = members(read_strictly(data, MAX_FILE_BYTES), _MEMBERS, "the draft")
    if given[-1] != SCHEMA_ID:
        raise RecordError("wrong_schema", f"schema_id is not {SCHEMA_ID}")
    return given


def resolve_draft(data: bytes, folder: Path) -> GraphDraft:
    """Make the records of a draft whose bytes were received.

    Parameters
    ----------
    data : bytes
        The draft, strict JSON in any layout, at most 16 MiB.
    folder : Path
        The folder below which the files lie that the draft names.

    Returns
    -------
    GraphDraft
        The records, each held to the rules of the record package by itself. Whether they fit to
        each other and to a store is asked when they are added.

    Notes
    -----
    The first thing that is wrong raises :class:`DraftError` with its place in the draft, and a
    file that cannot be read :class:`DraftFileError`.
    """
    identity, edges, nodes, originals, _ = _at("draft", lambda: _opened(data))
    records = _at("draft", lambda: _Records(identity, folder))
    named = _at("draft", lambda: _named_nodes(nodes))
    needs = {name: _at(f"nodes.{name}", partial(_needed, value)) for name, value in named.items()}
    return GraphDraft(
        nodes={
            name: _at(f"nodes.{name}", partial(records.node, name, named[name]))
            for name in _in_order(needs)
        },
        edges=tuple(
            _at(f"edges.{at}", partial(records.edge, value))
            for at, value in enumerate(_at("draft", lambda: listed(edges, "edges")))
        ),
        originals={
            file: _at(f"originals.{at}", partial(records.digest, "$file", file))
            for at, file in enumerate(_at("draft", lambda: _paths(originals)))
        },
    )


def read_draft(path: Path) -> GraphDraft:
    """Read a draft and make its records.

    Parameters
    ----------
    path : Path
        The draft, a file under the rules of a store: regular, with one name, at most 16 MiB. The
        files that it names lie below the same folder.

    Returns
    -------
    GraphDraft
        As from :func:`resolve_draft`, whose refusals are those of this function too.

    Notes
    -----
    A draft that is not there raises :class:`DraftFileError`, and one that is no such file
    :class:`DraftError`.
    """
    return resolve_draft(_at("draft", lambda: read_outside(path)), path.parent)
