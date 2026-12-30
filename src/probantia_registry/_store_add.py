# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — taking files into a store
"""Take records, event references or archived bytes from files into a store.

Every file is read and checked before the first one is written, and read again when its turn comes,
so that many long files need the memory of one. Nodes go before edges: whatever stops the command
leaves no edge without a node that was handed over with it.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from pathlib import Path

from probantia_admission.payload import RecordError
from probantia_admission.record import Edge, Node, parse_record

from probantia_registry._store_files import read_outside
from probantia_registry._strict_json import JsonValue
from probantia_registry.event_reference import EventReference, parse_event_reference
from probantia_registry.findings import StoreError
from probantia_registry.store import Store, Stored

type _Content = Node | Edge | EventReference | bytes

#: What a file can hold, as the caller names it, with the reader that verifies it.
READERS: dict[str, Callable[[bytes], _Content]] = {
    "record": parse_record,
    "event_reference": parse_event_reference,
    "original": bytes,
}


class _StopError(Exception):
    """What ends the command at one file: the end of its report and the exit code."""

    def __init__(self, content: dict[str, JsonValue], code: int) -> None:
        super().__init__(code)
        self.content = content
        self.code = code


def _taken(kind: str, file: str, at: int) -> _Content:
    """Return what a file holds after verifying it."""
    try:
        return READERS[kind](read_outside(Path(file)))
    except OSError:
        content: dict[str, JsonValue] = {"status": "unavailable", "code": "file_unavailable"}
        raise _StopError({**content, "argument": at}, 3) from None
    except (RecordError, StoreError) as error:
        code = error.code if isinstance(error, RecordError) else error.reason
        raise _StopError({"status": "refused", "code": code, "argument": at}, 2) from None


def _write(store: Store, content: _Content) -> Stored:
    """Write one content into the folder where it belongs."""
    if isinstance(content, bytes):
        return store.write_original(content, hashlib.sha256(content).hexdigest())
    if isinstance(content, EventReference):
        return store.write_event_reference(content)
    return store.write_record(content)


def _kept(store: Store, content: _Content, at: int) -> dict[str, JsonValue]:
    """Return where a content lies in the store after writing it."""
    try:
        stored = _write(store, content)
    except StoreError as error:
        refused: dict[str, JsonValue] = {"status": "refused", "code": error.reason}
        raise _StopError({**refused, "argument": at, "path": error.path}, 2) from None
    except OSError:
        unavailable: dict[str, JsonValue] = {"status": "unavailable", "code": "store_unavailable"}
        raise _StopError({**unavailable, "argument": at}, 3) from None
    return {"argument": at, "path": stored.path, "sha256": stored.sha256, "state": stored.state}


def add_files(
    store: Store, kind: str, files: Sequence[str], first: int
) -> tuple[dict[str, JsonValue], int]:
    """Return the report and the exit code of a command that takes files into a store.

    ``first`` is the place of the first file among the arguments. The entries stand in the order in
    which they were written, also when the command ended before the last file.
    """
    entries: list[JsonValue] = []
    try:
        order = [
            (isinstance(_taken(kind, file, at), Edge), at, file)
            for at, file in enumerate(files, first)
        ]
        for _, at, file in sorted(order):
            entries.append(_kept(store, _taken(kind, file, at), at))
    except _StopError as stop:
        return {**stop.content, "entries": entries}, stop.code
    return {"status": "added", "entries": entries}, 0
