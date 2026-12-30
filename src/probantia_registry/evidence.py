# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — evidence of the place of an event in time
r"""Say where an event stands in time, in one of four small documents.

An anchor names its evidence by digest, and the evidence is archived in the store like any other
bytes. A clock reading places an event within one start of one computer, a journal position within
one start of one journal, and an inclusion places it under the head of a log. Alone, none of them
is a time of day.

Examples
--------
>>> reading = ClockReading("a" * 64, "b" * 64, 1_500_000)
>>> data = evidence_bytes(reading)
>>> parse_evidence(data) == reading
True
>>> parse_evidence(data.replace(b"1500000", b"-1"))
Traceback (most recent call last):
...
probantia_admission.payload.RecordError: invalid_value: evidence.microseconds is no whole number from 0
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import ClassVar

from probantia_admission.payload import RecordError

from probantia_registry._closed_form import digest, listed, members, one_of, read_one_form, whole
from probantia_registry._strict_json import JsonValue, canonical_bytes

__all__ = [
    "ClockReading",
    "Evidence",
    "JournalPosition",
    "LogHead",
    "LogInclusion",
    "evidence_bytes",
    "parse_evidence",
]

# An inclusion in the largest log has 53 digests on its path, about 3,600 bytes.
MAX_EVIDENCE_BYTES = 8192


@dataclass(frozen=True, slots=True)
class ClockReading:
    """What the steady clock of a computer showed at an event.

    Attributes
    ----------
    kind : ClassVar[str]
        The word for this evidence in its document.
    event_sha256 : str
        The digest of the event.
    boot_sha256 : str
        The digest of the text by which the computer names its present start. The clock begins
        anew with every start, so readings of two starts say nothing about each other.
    microseconds : int
        The reading, from zero.
    """

    kind: ClassVar[str] = "clock_reading"
    event_sha256: str
    boot_sha256: str
    microseconds: int


@dataclass(frozen=True, slots=True)
class JournalPosition:
    """Which number a journal gave to an event.

    Attributes
    ----------
    kind : ClassVar[str]
        The word for this evidence in its document.
    event_sha256 : str
        The digest of the event.
    journal_sha256 : str
        The digest of the text by which the journal is named.
    start_sha256 : str
        The digest of what names the present start of the journal. A journal that begins anew
        counts anew.
    sequence : int
        The number of the event, from zero.
    """

    kind: ClassVar[str] = "journal_position"
    event_sha256: str
    journal_sha256: str
    start_sha256: str
    sequence: int


@dataclass(frozen=True, slots=True)
class LogHead:
    """The head of a log: how many entries it had, and the root of the tree over them.

    Attributes
    ----------
    kind : ClassVar[str]
        The word for this evidence in its document.
    tree_size : int
        The number of entries, from one.
    root_sha256 : str
        The root of the tree of RFC 6962 over the entries.
    """

    kind: ClassVar[str] = "log_head"
    tree_size: int
    root_sha256: str


@dataclass(frozen=True, slots=True)
class LogInclusion:
    """The proof that an event is an entry of a log under one head.

    Attributes
    ----------
    kind : ClassVar[str]
        The word for this evidence in its document.
    event_sha256 : str
        The digest of the event. The entry of the log is the event's bytes.
    index : int
        The place of the entry, from zero.
    tree_size : int
        The number of entries under the head.
    root_sha256 : str
        The root of the head.
    path : tuple[str, ...]
        The digests beside the way from the entry up to the root, the lowest first.
    """

    kind: ClassVar[str] = "log_inclusion"
    event_sha256: str
    index: int
    tree_size: int
    root_sha256: str
    path: tuple[str, ...]


type Evidence = ClockReading | JournalPosition | LogHead | LogInclusion


def _clock_reading(value: JsonValue) -> ClockReading:
    boot, event, _, microseconds = members(
        value, ("boot_sha256", "event_sha256", "kind", "microseconds"), "evidence"
    )
    return ClockReading(
        digest(event, "evidence.event_sha256"),
        digest(boot, "evidence.boot_sha256"),
        whole(microseconds, 0, "evidence.microseconds"),
    )


def _journal_position(value: JsonValue) -> JournalPosition:
    names = ("event_sha256", "journal_sha256", "kind", "sequence", "start_sha256")
    event, journal, _, sequence, start = members(value, names, "evidence")
    return JournalPosition(
        digest(event, "evidence.event_sha256"),
        digest(journal, "evidence.journal_sha256"),
        digest(start, "evidence.start_sha256"),
        whole(sequence, 0, "evidence.sequence"),
    )


def _log_head(value: JsonValue) -> LogHead:
    _, root, size = members(value, ("kind", "root_sha256", "tree_size"), "evidence")
    return LogHead(
        whole(size, 1, "evidence.tree_size"),
        digest(root, "evidence.root_sha256"),
    )


def _log_inclusion(value: JsonValue) -> LogInclusion:
    names = ("event_sha256", "index", "kind", "path", "root_sha256", "tree_size")
    event, index, _, path, root, size = members(value, names, "evidence")
    place = whole(index, 0, "evidence.index")
    return LogInclusion(
        digest(event, "evidence.event_sha256"),
        place,
        whole(size, place + 1, "evidence.tree_size"),
        digest(root, "evidence.root_sha256"),
        tuple(digest(one, "evidence.path") for one in listed(path, "evidence.path")),
    )


_READERS: dict[str, Callable[[JsonValue], Evidence]] = {
    ClockReading.kind: _clock_reading,
    JournalPosition.kind: _journal_position,
    LogHead.kind: _log_head,
    LogInclusion.kind: _log_inclusion,
}


def _evidence(value: JsonValue) -> Evidence:
    if not isinstance(value, dict) or "kind" not in value:
        raise RecordError("missing_field", "evidence needs the member kind")
    return _READERS[one_of(value["kind"], tuple(_READERS), "evidence.kind")](value)


def evidence_bytes(evidence: Evidence) -> bytes:
    """Return the one form of a piece of evidence, after checking it like a received one.

    Parameters
    ----------
    evidence : Evidence
        Evidence that was read or made by hand. Its fields have the types that its class states.

    Returns
    -------
    bytes
        The RFC 8785 bytes. Their SHA-256 is what an anchor names.

    Notes
    -----
    A member that no received evidence could have is refused with ``RecordError``.
    """
    value: dict[str, JsonValue] = {"kind": evidence.kind, **asdict(evidence)}
    if isinstance(evidence, LogInclusion):
        value["path"] = list(evidence.path)
    _evidence(value)
    return canonical_bytes(value)


def parse_evidence(data: bytes) -> Evidence:
    """Verify the bytes of a piece of evidence and return it.

    Parameters
    ----------
    data : bytes
        The exact stored bytes.

    Returns
    -------
    Evidence
        The clock reading, the journal position, the head or the inclusion.

    Notes
    -----
    Everything else is refused with ``RecordError``: ``unexpected_field``, ``missing_field``,
    ``wrong_type`` or ``invalid_value`` for another content, ``record_not_canonical`` for the same
    content in another form, and the code of the strict JSON reader for bytes that are no strict
    JSON. Whether an inclusion is true is not looked at here.
    """
    return read_one_form(data, MAX_EVIDENCE_BYTES, _evidence, "a piece of evidence")
