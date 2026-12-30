# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — names and content of store files
"""Say where each thing lies in a store, and examine one file with its sidecar.

A store has one folder for each kind: the 21 kinds of node, ``edge``, ``event_reference`` and
``original`` for archived bytes. A file is named by the SHA-256 of its bytes, and a sidecar beside
it repeats the digest in the form that ``sha256sum --check`` reads.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import get_args

from probantia_admission.payload import NodePayload, RecordError
from probantia_admission.record import Edge, Node, parse_record

from probantia_registry._store_files import Folder
from probantia_registry.event_reference import EventReference, parse_event_reference
from probantia_registry.findings import Finding, StoreError

type Content = Node | Edge | EventReference | bytes

#: The 21 kinds of node, in the order of the alphabet.
NODE_KINDS: tuple[str, ...] = tuple(
    sorted(payload.kind for payload in get_args(NodePayload.__value__))
)
EDGES, EVENTS, ORIGINALS = "edge", "event_reference", "original"
#: Every folder that a store may have, in the order of the alphabet.
FOLDERS: tuple[str, ...] = tuple(sorted((*NODE_KINDS, EDGES, EVENTS, ORIGINALS)))
SIDECAR = ".sha256"
_RECORD_NAME = re.compile(r"([0-9a-f]{64})\.json")
_ORIGINAL_NAME = re.compile(r"([0-9a-f]{64})")


@dataclass(frozen=True, slots=True)
class Examined:
    """What one file holds, or ``None`` when it cannot be used, and everything wrong with it."""

    content: Content | None
    findings: tuple[Finding, ...]


def file_name(folder: str, sha256: str) -> str:
    """Return the name of the file with the digest in one folder."""
    return sha256 if folder == ORIGINALS else f"{sha256}.json"


def named_digest(folder: str, name: str) -> str | None:
    """Return the digest that a file name of the folder states, or ``None`` for another name."""
    form = _ORIGINAL_NAME if folder == ORIGINALS else _RECORD_NAME
    found = form.fullmatch(name)
    return None if found is None else found[1]


def sidecar_bytes(folder: str, sha256: str) -> bytes:
    """Return the content of the sidecar: the line that ``sha256sum`` writes for the file."""
    return f"{sha256}  {file_name(folder, sha256)}\n".encode("ascii")


def _content(folder: str, data: bytes) -> Content:
    """Read bytes as what the folder holds; :class:`RecordError` refuses everything else."""
    if folder == ORIGINALS:
        return data
    return parse_event_reference(data) if folder == EVENTS else parse_record(data)


def _folder_of(content: Content) -> str:
    """Return the folder to which a record belongs."""
    if isinstance(content, Node):
        return content.payload.kind
    if isinstance(content, Edge):
        return EDGES
    return EVENTS if isinstance(content, EventReference) else ORIGINALS


def _examined_file(folder: Folder, sha256: str) -> Examined:
    """Read one file and hold its bytes against its name and its folder."""
    name = file_name(folder.path, sha256)
    try:
        data = folder.read(name)
    except StoreError as refusal:
        return Examined(None, (refusal.finding,))
    path = folder.place(name)
    found = [] if hashlib.sha256(data).hexdigest() == sha256 else [_wrong_name(path)]
    try:
        content = _content(folder.path, data)
    except RecordError as error:
        return Examined(None, (*found, Finding(path, "refused_record", error.code)))
    if _folder_of(content) != folder.path:
        found.append(Finding(path, "wrong_folder", _folder_of(content)))
    return Examined(None if found else content, tuple(found))


def _wrong_name(path: str) -> Finding:
    return Finding(path, "name_is_not_digest")


def _sidecar_findings(folder: Folder, sha256: str) -> tuple[Finding, ...]:
    """Hold the sidecar of a file against the file's name."""
    name = file_name(folder.path, sha256)
    try:
        data = folder.read(name + SIDECAR)
    except FileNotFoundError:
        return (Finding(folder.place(name), "missing_sidecar"),)
    except StoreError as refusal:
        return (refusal.finding,)
    if data != sidecar_bytes(folder.path, sha256):
        return (Finding(folder.place(name), "wrong_sidecar"),)
    return ()


def examine(folder: Folder, sha256: str) -> Examined:
    """Examine the file with the digest in an open folder, and its sidecar.

    A fault of the sidecar alone leaves the content usable. A file that is not there or cannot be
    read raises ``OSError``.
    """
    found = _examined_file(folder, sha256)
    return Examined(found.content, (*found.findings, *_sidecar_findings(folder, sha256)))
