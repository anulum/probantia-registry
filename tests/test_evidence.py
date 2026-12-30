# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the evidence documents
"""Accept one form of each piece of evidence and refuse every other by name."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, replace
from typing import Any

import pytest
from probantia_admission.payload import RecordError

from order_records import encode
from probantia_registry.evidence import (
    ClockReading,
    Evidence,
    JournalPosition,
    LogHead,
    LogInclusion,
    evidence_bytes,
    parse_evidence,
)
from study_records import digest

EVENT, ROOT = digest("event"), digest("root")
CLOCK = ClockReading(EVENT, digest("boot"), 0)
JOURNAL = JournalPosition(EVENT, digest("journal"), digest("start"), 0)
HEAD = LogHead(1, ROOT)
INCLUSION = LogInclusion(EVENT, 1, 2, ROOT, (digest("beside"),))
KINDS: dict[str, Evidence] = {
    "clock_reading": CLOCK,
    "journal_position": JOURNAL,
    "log_head": HEAD,
    "log_inclusion": INCLUSION,
}


def members(kind: str, **changes: object) -> dict[str, Any]:
    """Return the members of one kind of evidence, with some changed."""
    return {"kind": kind, **asdict(KINDS[kind]), **changes}


def refusal(data: bytes) -> tuple[str, str]:
    """Return the code and the detail with which bytes are refused."""
    with pytest.raises(RecordError) as error:
        parse_evidence(data)
    return error.value.code, error.value.detail


@pytest.mark.parametrize("kind", KINDS)
def test_each_kind_has_one_form(kind: str) -> None:
    """Read what the standard library writes, and write the same bytes again."""
    data = encode(members(kind))
    assert parse_evidence(data) == KINDS[kind]
    assert evidence_bytes(KINDS[kind]) == data
    assert refusal(data + b" ") == (
        "record_not_canonical",
        "the bytes are not the one form of a piece of evidence",
    )


def _names() -> list[tuple[str, str]]:
    return [(kind, name) for kind in KINDS for name in members(kind) if name != "kind"]


@pytest.mark.parametrize(("kind", "name"), _names())
def test_every_member_is_needed_and_none_is_added(kind: str, name: str) -> None:
    """Refuse a document that lacks a member, and one that has a member more."""
    short = members(kind)
    del short[name]
    needed = ", ".join(sorted(members(kind)))
    assert refusal(encode(short)) == ("missing_field", f"evidence needs the members: {needed}")
    unknown = "evidence has a member that it does not know"
    assert refusal(encode(members(kind, more=1))) == ("unexpected_field", unknown)


def test_the_kind_comes_first() -> None:
    """Refuse a document without a kind, of another kind, and one that is no object."""
    needs = ("missing_field", "evidence needs the member kind")
    assert refusal(b"{}") == refusal(b"[]") == refusal(b'"kind"') == needs
    known = "evidence.kind is none of: clock_reading, journal_position, log_head, log_inclusion"
    assert refusal(b'{"kind":"day"}') == refusal(b'{"kind":1}') == ("invalid_value", known)


@pytest.mark.parametrize(("kind", "name"), [one for one in _names() if one[1].endswith("sha256")])
@pytest.mark.parametrize("wrong", ["", "A" * 64, "a" * 63, "a" * 65, "a" * 64 + "\n", 1, None])
def test_a_digest_is_a_lowercase_sha256(kind: str, name: str, wrong: object) -> None:
    """Refuse every other text and every other type."""
    expected = ("invalid_value", f"evidence.{name} is no lowercase SHA-256")
    assert refusal(encode(members(kind, **{name: wrong}))) == expected


@pytest.mark.parametrize(
    ("kind", "name", "least"),
    [
        ("clock_reading", "microseconds", 0),
        ("journal_position", "sequence", 0),
        ("log_head", "tree_size", 1),
        ("log_inclusion", "index", 0),
        ("log_inclusion", "tree_size", 2),
    ],
)
def test_a_number_is_whole_and_large_enough(kind: str, name: str, least: int) -> None:
    """Accept the least number and refuse one below it, a truth value and a text."""
    assert parse_evidence(encode(members(kind, **{name: least}))) is not None
    expected = ("invalid_value", f"evidence.{name} is no whole number from {least}")
    for wrong in (least - 1, True, "3", None):
        assert refusal(encode(members(kind, **{name: wrong}))) == expected


def test_a_path_is_an_array_of_digests() -> None:
    """Accept an empty path, and refuse a text and a path with something else in it."""
    empty = parse_evidence(encode(members("log_inclusion", path=[])))
    assert empty == replace(INCLUSION, path=())
    text = members("log_inclusion", path=ROOT)
    assert refusal(encode(text)) == ("wrong_type", "evidence.path is no array")
    mixed = members("log_inclusion", path=[ROOT, 1])
    assert refusal(encode(mixed)) == ("invalid_value", "evidence.path is no lowercase SHA-256")


@pytest.mark.parametrize(
    "spoil",
    [
        lambda: replace(CLOCK, microseconds=-1),
        lambda: replace(JOURNAL, start_sha256="start"),
        lambda: replace(HEAD, tree_size=0),
        lambda: replace(INCLUSION, index=2),
        lambda: replace(INCLUSION, path=("beside",)),
    ],
)
def test_what_could_not_be_read_is_not_written(spoil: Callable[[], Evidence]) -> None:
    """Refuse evidence that was made by hand with a wrong member."""
    with pytest.raises(RecordError, match="^invalid_value: "):
        evidence_bytes(spoil())


def test_the_longest_path_fits_and_a_larger_document_does_not() -> None:
    """Hold the path of the largest log that the numbers allow, and refuse more than the bound."""
    largest = LogInclusion(EVENT, 0, 2**53 - 1, ROOT, (ROOT,) * 53)
    assert parse_evidence(evidence_bytes(largest)) == largest
    assert refusal(encode(members("log_inclusion", path=[ROOT] * 130)))[0] == "document_too_large"


def test_the_bound_is_8192_bytes() -> None:
    """Read the longest allowed document, whose extra member is refused, and not one byte more."""
    padding = 8192 - len(encode(members("log_head", more="")))
    longest = encode(members("log_head", more="x" * padding))
    assert (len(longest), refusal(longest)[0]) == (8192, "unexpected_field")
    longer = encode(members("log_head", more="x" * (padding + 1)))
    assert (len(longer), refusal(longer)[0]) == (8193, "document_too_large")


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"", "not_json"),
        (b"{", "not_json"),
        (b"\xff", "not_utf8"),
        (b'{"kind":"log_head","kind":"log_head"}', "duplicate_key"),
    ],
)
def test_what_is_no_strict_json_keeps_its_own_code(data: bytes, code: str) -> None:
    """Refuse the bytes with the code of the strict reader."""
    assert refusal(data)[0] == code
