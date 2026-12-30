# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — references to announced events
r"""Refer to the lifecycle event that announced a node, without holding or replacing the event.

A node is a record of its own. The event that announced it stands elsewhere, so the store keeps
beside the node only which event it was: the digest of the event, its kind, and the anchor that
gives it a place in time. The event itself is not read here.

Examples
--------
>>> from probantia_admission.payload import Anchor
>>> anchor = Anchor("external_independent", "c" * 64)
>>> reference = EventReference("a" * 64, "protocol_frozen", "b" * 64, anchor)
>>> data = event_reference_bytes(reference)
>>> parse_event_reference(data) == reference
True
>>> parse_event_reference(data + b"\n")
Traceback (most recent call last):
...
probantia_admission.payload.RecordError: record_not_canonical: the bytes are not the one form of an event reference
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, get_args

from probantia_admission.payload import ANCHOR_TIERS, Anchor, RecordError

from probantia_registry._strict_json import (
    JsonValue,
    StrictJsonError,
    canonical_bytes,
    parse_strict,
)

__all__ = ["EventReference", "event_reference_bytes", "parse_event_reference"]

type EventKind = Literal[
    "admission_decided",
    "disposition_recorded",
    "first_opening_recorded",
    "forecast_registered",
    "model_decision_recorded",
    "protocol_frozen",
]

#: Every kind of event that announces a node, in the order of the alphabet.
EVENT_KINDS: tuple[EventKind, ...] = get_args(EventKind.__value__)
# A reference has four short members; the bound leaves room for none that it does not know.
MAX_REFERENCE_BYTES = 1024
_DIGEST = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class EventReference:
    """Which event announced a node, and the anchor of that event.

    ``node_sha256`` is the identity of the node, and ``event_sha256`` the SHA-256 of the event's
    RFC 8785 bytes.
    """

    node_sha256: str
    event_kind: EventKind
    event_sha256: str
    anchor: Anchor


def _members(value: JsonValue, names: tuple[str, ...], where: str) -> list[JsonValue]:
    """Return the values of an object that has exactly the named members."""
    if not isinstance(value, dict):
        raise RecordError("wrong_type", f"{where} is no object")
    if value.keys() - set(names):
        raise RecordError("unexpected_field", f"{where} has a member that it does not know")
    if set(names) - value.keys():
        raise RecordError("missing_field", f"{where} needs the members: {', '.join(names)}")
    return [value[name] for name in names]


def _digest(value: JsonValue, where: str) -> str:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise RecordError("invalid_value", f"{where} is no lowercase SHA-256")
    return value


def _one_of[Word: str](value: JsonValue, words: tuple[Word, ...], where: str) -> Word:
    for word in words:
        if value == word:
            return word
    raise RecordError("invalid_value", f"{where} is none of: {', '.join(words)}")


def _reference(value: JsonValue) -> EventReference:
    anchor, kind, event, node = _members(
        value, ("anchor", "event_kind", "event_sha256", "node_sha256"), "reference"
    )
    reference, tier = _members(anchor, ("reference_sha256", "tier"), "reference.anchor")
    return EventReference(
        node_sha256=_digest(node, "reference.node_sha256"),
        event_kind=_one_of(kind, EVENT_KINDS, "reference.event_kind"),
        event_sha256=_digest(event, "reference.event_sha256"),
        anchor=Anchor(
            tier=_one_of(tier, ANCHOR_TIERS, "reference.anchor.tier"),
            reference_sha256=_digest(reference, "reference.anchor.reference_sha256"),
        ),
    )


def event_reference_bytes(reference: EventReference) -> bytes:
    """Return the one form of a reference, after checking it like a received one.

    Parameters
    ----------
    reference : EventReference
        A reference that was read or made by hand. Its fields have the types that the class states.

    Returns
    -------
    bytes
        The RFC 8785 bytes.

    Notes
    -----
    A member that no received reference could have is refused with ``RecordError``.
    """
    value: JsonValue = {
        "anchor": {
            "reference_sha256": reference.anchor.reference_sha256,
            "tier": reference.anchor.tier,
        },
        "event_kind": reference.event_kind,
        "event_sha256": reference.event_sha256,
        "node_sha256": reference.node_sha256,
    }
    _reference(value)
    return canonical_bytes(value)


def parse_event_reference(data: bytes) -> EventReference:
    """Verify the bytes of a reference and return it.

    Parameters
    ----------
    data : bytes
        The exact stored bytes.

    Returns
    -------
    EventReference
        The reference, whose identity is the SHA-256 of ``data``.

    Raises
    ------
    RecordError
        ``unexpected_field``, ``missing_field``, ``wrong_type`` or ``invalid_value`` for another
        content, ``record_not_canonical`` for the same content in another form, and the code of the
        strict JSON reader for bytes that are no strict JSON.
    """
    try:
        value = parse_strict(data, max_bytes=MAX_REFERENCE_BYTES)
    except StrictJsonError as error:
        raise RecordError(error.code, error.detail) from None
    reference = _reference(value)
    if canonical_bytes(value) != data:
        raise RecordError(
            "record_not_canonical", "the bytes are not the one form of an event reference"
        )
    return reference
