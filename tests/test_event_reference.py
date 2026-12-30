# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the event references
"""Accept one form of a reference to an event and refuse every other by name."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir
from probantia_admission.payload import ANCHOR_TIERS, Anchor, RecordError

from probantia_registry.event_reference import (
    EventReference,
    event_reference_bytes,
    parse_event_reference,
)
from study_records import digest

# Hypothesis keeps its character tables in a directory; the ignored tool cache holds it, not the public tree.
set_hypothesis_home_dir(Path(__file__).resolve().parents[1] / ".tool-cache/hypothesis")
#: The six kinds of event that the event package knows, stated here once more.
KINDS = (
    "admission_decided",
    "disposition_recorded",
    "first_opening_recorded",
    "forecast_registered",
    "model_decision_recorded",
    "protocol_frozen",
)
NODE, EVENT, HEAD = digest("node"), digest("event"), digest("head")


def document(**changes: object) -> dict[str, Any]:
    """Return the members of a reference, with some changed."""
    return {
        "node_sha256": NODE,
        "event_kind": "protocol_frozen",
        "event_sha256": EVENT,
        "anchor": {"tier": "external_independent", "reference_sha256": HEAD},
        **changes,
    }


def encode(value: object) -> bytes:
    """Return the canonical bytes of a document by the standard library alone."""
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def code(data: bytes) -> tuple[str, str]:
    """Return the code and the detail with which bytes are refused."""
    with pytest.raises(RecordError) as error:
        parse_event_reference(data)
    return error.value.code, error.value.detail


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("tier", ANCHOR_TIERS)
def test_each_kind_and_tier_has_one_form(kind: str, tier: str) -> None:
    """Read the bytes that the standard library writes, and write the same bytes again."""
    data = encode(document(event_kind=kind, anchor={"tier": tier, "reference_sha256": HEAD}))
    reference = parse_event_reference(data)
    assert (reference.node_sha256, reference.event_kind, reference.event_sha256) == (
        NODE,
        kind,
        EVENT,
    )
    assert (reference.anchor.tier, reference.anchor.reference_sha256) == (tier, HEAD)
    assert event_reference_bytes(reference) == data


def _without(value: dict[str, Any], name: str) -> dict[str, Any]:
    return {key: item for key, item in value.items() if key != name}


ANCHOR = document()["anchor"]
OTHERS: list[tuple[object, str, str]] = [
    ([], "wrong_type", "reference is no object"),
    (None, "wrong_type", "reference is no object"),
    (
        {},
        "missing_field",
        "reference needs the members: anchor, event_kind, event_sha256, node_sha256",
    ),
    (document(event={}), "unexpected_field", "reference has a member that it does not know"),
    (document(anchor=None), "wrong_type", "reference.anchor is no object"),
    (
        document(anchor={**ANCHOR, "utc": "2026-12-27T00:00:00Z"}),
        "unexpected_field",
        "reference.anchor has a member that it does not know",
    ),
    (
        document(anchor=_without(ANCHOR, "tier")),
        "missing_field",
        "reference.anchor needs the members: reference_sha256, tier",
    ),
    (
        document(anchor={**ANCHOR, "tier": "clock"}),
        "invalid_value",
        f"reference.anchor.tier is none of: {', '.join(ANCHOR_TIERS)}",
    ),
    (
        document(anchor={**ANCHOR, "reference_sha256": HEAD.upper()}),
        "invalid_value",
        "reference.anchor.reference_sha256 is no lowercase SHA-256",
    ),
    (
        document(event_kind="opened"),
        "invalid_value",
        f"reference.event_kind is none of: {', '.join(KINDS)}",
    ),
    (
        document(event_kind=["protocol_frozen"]),
        "invalid_value",
        f"reference.event_kind is none of: {', '.join(KINDS)}",
    ),
    (
        document(event_sha256=None),
        "invalid_value",
        "reference.event_sha256 is no lowercase SHA-256",
    ),
    (
        document(node_sha256=NODE + "\n"),
        "invalid_value",
        "reference.node_sha256 is no lowercase SHA-256",
    ),
    (
        document(node_sha256=NODE[1:]),
        "invalid_value",
        "reference.node_sha256 is no lowercase SHA-256",
    ),
]


@pytest.mark.parametrize(("value", "refused", "detail"), OTHERS)
def test_every_other_content_is_refused_by_name(value: object, refused: str, detail: str) -> None:
    """Name the member at fault, and never repeat what was received."""
    assert code(encode(value)) == (refused, detail)


@pytest.mark.parametrize("name", sorted(document()))
def test_no_member_may_be_missing(name: str) -> None:
    """Refuse a reference that leaves out any one member."""
    assert code(encode(_without(document(), name)))[0] == "missing_field"


@pytest.mark.parametrize(
    ("data", "refused"),
    [
        (json.dumps(document()).encode(), "record_not_canonical"),
        (encode(document()) + b"\n", "record_not_canonical"),
        (b"", "not_json"),
        (b"\xff", "not_utf8"),
        (b'{"anchor":1,"anchor":1}', "duplicate_key"),
        (b" " * 1025, "document_too_large"),
    ],
)
def test_other_bytes_are_refused(data: bytes, refused: str) -> None:
    """Refuse the same content in another form, and bytes that are no strict JSON."""
    assert code(data)[0] == refused


@pytest.mark.parametrize(
    "change",
    [
        lambda one: replace(one, node_sha256="node"),
        lambda one: replace(one, event_sha256=""),
        lambda one: replace(one, anchor=Anchor("author_clock", "clock")),
    ],
)
def test_a_reference_made_by_hand_is_held_to_the_same_rules(
    change: Callable[[EventReference], EventReference],
) -> None:
    """Write no bytes that would be refused when they are read."""
    sound = EventReference(NODE, "protocol_frozen", EVENT, Anchor("author_clock", HEAD))
    assert parse_event_reference(event_reference_bytes(sound)) == sound
    with pytest.raises(RecordError) as error:
        event_reference_bytes(change(sound))
    assert error.value.code == "invalid_value"


DIGESTS = st.text("0123456789abcdef", min_size=64, max_size=64)


@given(
    node=DIGESTS,
    kind=st.sampled_from(KINDS),
    event=DIGESTS,
    tier=st.sampled_from(ANCHOR_TIERS),
    head=DIGESTS,
    place=st.integers(min_value=0),
    byte=st.integers(0, 255),
)
@example(
    node="a" * 64,
    kind=KINDS[0],
    event="b" * 64,
    tier=ANCHOR_TIERS[0],
    head="c" * 64,
    place=0,
    byte=ord("{"),
)
@settings(database=None, deadline=None, max_examples=300)
def test_other_bytes_are_never_the_same_reference(
    node: str, kind: str, event: str, tier: str, head: str, place: int, byte: int
) -> None:
    """Read each drawn reference back, and after a change of one byte refuse it or read another one."""
    anchor = {"tier": tier, "reference_sha256": head}
    data = encode(
        {"node_sha256": node, "event_kind": kind, "event_sha256": event, "anchor": anchor}
    )
    reference = parse_event_reference(data)
    assert event_reference_bytes(reference) == data
    changed = bytearray(data)
    changed[place % len(data)] = byte
    try:
        other = parse_event_reference(bytes(changed))
    except RecordError:
        assert bytes(changed) != data
    else:
        assert (other == reference) == (bytes(changed) == data)
        assert event_reference_bytes(other) == bytes(changed)
