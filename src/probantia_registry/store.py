# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — writing and reading a store
"""Keep records in a folder: each one once, under its digest, beside a sidecar with that digest.

A store holds the nodes and edges of the record graph, references to the events that announced
them, and archived bytes as they were received. A file is written under the SHA-256 of its bytes
and never replaced. What the records say together is not judged here;
:func:`probantia_registry.validation.validate_store` does that for the whole store.

Examples
--------
>>> import tempfile
>>> from pathlib import Path
>>> from probantia_admission.payload import Hypothesis
>>> from probantia_admission.record import ArtifactIdentity, Node
>>> identity = ArtifactIdentity("example-producer", "1.0.0", "0" * 40, "role-a1")
>>> node = Node(identity, Hypothesis("The mode is damped.", "One model.", "A review."))
>>> with tempfile.TemporaryDirectory() as folder:
...     store = Store(Path(folder))
...     first = store.write_record(node)
...     again = store.write_record(node)
...     read = store.read("hypothesis", first.sha256)
>>> first.state, again.state, read == node
('stored', 'found', True)
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from probantia_admission.record import Edge, Node, record_bytes

from probantia_registry._entries import (
    EDGES,
    EVENTS,
    FOLDERS,
    ORIGINALS,
    SIDECAR,
    examine,
    file_name,
    named_digest,
    sidecar_bytes,
)
from probantia_registry._store_files import MAX_FILE_BYTES, Folder, open_store, shown
from probantia_registry.event_reference import EventReference, event_reference_bytes
from probantia_registry.findings import Reason, StoreError, in_order

__all__ = ["Store", "Stored"]


@dataclass(frozen=True, slots=True)
class Stored:
    """What a writing left in the store.

    ``state`` is ``stored`` for a new file, ``completed`` when the file was there and its sidecar
    was not, and ``found`` when both were there.
    """

    path: str
    sha256: str
    state: Literal["stored", "completed", "found"]


def _require(folder: Folder, expected: dict[str, tuple[bytes, Reason]]) -> None:
    """Refuse a file that is there and holds other bytes than the expected ones."""
    for name, (data, reason) in expected.items():
        try:
            present = folder.read(name)
        except FileNotFoundError:
            continue
        if present != data:
            raise StoreError(reason, folder.place(name.removesuffix(SIDECAR)))


class Store:
    """A store in one existing folder.

    The folder must lie on a Linux file system that can hold a file without a name, as ext4, XFS,
    Btrfs and tmpfs can. Nothing is kept open between two calls, and several programs may write to
    one store at the same time.

    Parameters
    ----------
    root : Path
        The folder of the store. A path that is itself a symbolic link is not opened.
    """

    def __init__(self, root: Path) -> None:
        self.root = root

    def write_record(self, record: Node | Edge) -> Stored:
        """Store a node or an edge under its identity.

        Parameters
        ----------
        record : Node | Edge
            The record; the record package checks it like a received one.

        Returns
        -------
        Stored
            Where the record lies, and whether it is new there.

        Notes
        -----
        A record that no received one could be is refused with ``RecordError``. A file or folder
        that is in the way is refused with :class:`~probantia_registry.findings.StoreError`:
        ``name_is_not_digest`` and ``wrong_sidecar`` for other bytes under the name, and
        ``not_a_folder``, ``not_regular_file``, ``not_single_link`` and ``file_too_large`` for what
        cannot be a stored file. Such a refusal writes nothing. When the folder cannot take a file,
        ``OSError`` is raised.

        An edge is stored without a look at the nodes that it joins.
        """
        kind = EDGES if isinstance(record, Edge) else record.payload.kind
        return self._write(kind, record_bytes(record))

    def write_event_reference(self, reference: EventReference) -> Stored:
        """Store the reference to the event that announced a node.

        Parameters
        ----------
        reference : EventReference
            The reference; it is checked like a stored one.

        Returns
        -------
        Stored
            Where the reference lies, and whether it is new there.

        Notes
        -----
        The refusals are those of :meth:`write_record`.
        """
        return self._write(EVENTS, event_reference_bytes(reference))

    def write_original(self, data: bytes, sha256: str) -> Stored:
        """Archive bytes as they were received, under the digest by which a record names them.

        Parameters
        ----------
        data : bytes
            The exact bytes, at most 16 MiB.
        sha256 : str
            The SHA-256 that the bytes must have.

        Returns
        -------
        Stored
            Where the bytes lie, and whether they are new there.

        Raises
        ------
        StoreError
            ``name_is_not_digest`` when the bytes have another digest, ``file_too_large``, and the
            refusals of :meth:`write_record`.
        """
        path = f"{ORIGINALS}/{shown(sha256)}"
        if hashlib.sha256(data).hexdigest() != sha256:
            raise StoreError("name_is_not_digest", path)
        if len(data) > MAX_FILE_BYTES:
            raise StoreError("file_too_large", path)
        return self._write(ORIGINALS, data)

    def read(self, folder: str, sha256: str) -> Node | Edge | EventReference | bytes:
        """Read one file and verify it, its place and its sidecar.

        Parameters
        ----------
        folder : str
            The folder: a kind of node, ``edge``, ``event_reference`` or ``original``.
        sha256 : str
            The digest under which the file lies.

        Returns
        -------
        Node | Edge | EventReference | bytes
            The record, the reference or the archived bytes.

        Raises
        ------
        StoreError
            The first of the reasons that a check of the whole store lists for this file, and
            ``unexpected_entry`` for a folder or a digest that no store can have.

        Notes
        -----
        A file that is not there, or that cannot be read, raises ``OSError``.
        """
        if folder not in FOLDERS or named_digest(folder, file_name(folder, sha256)) is None:
            raise StoreError("unexpected_entry", f"{shown(folder)}/{shown(sha256)}")
        with open_store(self.root) as root, root.folder(folder) as opened:
            examined = examine(opened, sha256)
        content = examined.content
        if content is None or examined.findings:
            first = in_order(examined.findings)[0]
            raise StoreError(first.reason, first.path, first.about)
        return content

    def _write(self, kind: str, data: bytes) -> Stored:
        """Write the file, then the sidecar, where the name is free, and read both back."""
        sha256 = hashlib.sha256(data).hexdigest()
        name, sidecar = file_name(kind, sha256), sidecar_bytes(kind, sha256)
        expected: dict[str, tuple[bytes, Reason]] = {
            name: (data, "name_is_not_digest"),
            name + SIDECAR: (sidecar, "wrong_sidecar"),
        }
        with open_store(self.root) as root, root.folder(kind, make=True) as folder:
            _require(folder, expected)
            new = [file for file, (content, _) in expected.items() if folder.put(file, content)]
            folder.synchronise()
            _require(folder, expected)
        state: Literal["completed", "found"] = "completed" if new else "found"
        return Stored(f"{kind}/{name}", sha256, "stored" if name in new else state)
