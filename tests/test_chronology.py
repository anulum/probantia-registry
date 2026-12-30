# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the order of a registration and an opening
"""Believe an order that the evidence shows, and no forged one."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Final, Literal

import pytest
from probantia_admission.payload import Anchor, AnchorTier, OpeningRecord, RecordError

from kept_log import head, inclusion
from order_records import (
    BOOT,
    EDITION,
    NOBODY,
    OUTCOMES,
    announce,
    document,
    encode,
    in_a_log,
    opened,
    opening,
    plan,
    position,
    read,
    reading,
    registration,
    told_twice,
    trusting,
)
from probantia_registry.chronology import (
    Chronology,
    OpeningOrder,
    Trust,
    TrustedHead,
    chronology,
    parse_trust,
)
from probantia_registry.evidence import LogHead
from probantia_registry.questions import QuestionError
from study_records import Study, digest

type Side = Literal["sealed_until_after_registration", "opened_before_registration"]

SEALED: Final = "sealed_until_after_registration"
EARLY: Final = "opened_before_registration"
LARGER = LogHead(9, digest("another root"))


def asked(made: Study, folder: Path, trust: Trust = NOBODY) -> Chronology:
    """Return the order of the forecast in a store on the disk."""
    return chronology(read(made, folder), made.sha("forecast"), trust)


def not_shown(found: Chronology) -> tuple[str | None, str | None]:
    """Return why the only opening has no order, after looking at the whole answer."""
    (only,) = found.openings
    assert (only.opening, only.anchor_tier) == (None, "author_clock")
    assert (found.opening, found.anchor_tier) == (None, "author_clock")
    assert found.chronology_order == "unresolved"
    return only.ground, only.about


@pytest.mark.parametrize(
    ("by_clock", "tier"), [(True, "author_clock"), (False, "same_host_hub_sequence")]
)
@pytest.mark.parametrize(
    ("first", "second", "side"), [(3, 4, SEALED), (0, 9, SEALED), (4, 3, EARLY)]
)
def test_two_numbers_of_one_count_show_the_order(
    tmp_path: Path, by_clock: bool, tier: AnchorTier, first: int, second: int, side: Side
) -> None:
    """Say which came first, and keep the tier of the clock or the journal."""
    made = told_twice(first, second, by_clock=by_clock)
    only = OpeningOrder(made.sha("opening"), side, tier, None, None)
    expected = Chronology(made.sha("forecast"), side, tier, "resolved", (only,))
    assert asked(made, tmp_path) == expected


@pytest.mark.parametrize("external", [True, False])
@pytest.mark.parametrize(("before", "after"), [(0, 0), (0, 1), (4, 0), (2, 5)])
def test_a_trusted_head_that_the_opening_names_shows_the_order(
    tmp_path: Path, external: bool, before: int, after: int
) -> None:
    """Give the tier that the reader grants the head, wherever the forecast lies in the log."""
    made, covering, _ = in_a_log(before, after)
    found = asked(made, tmp_path, trusting(LARGER, covering, external=external))
    tier: AnchorTier = "external_independent" if external else "isolated_internal_anchor"
    only = OpeningOrder(made.sha("opening"), SEALED, tier, None, None)
    assert found == Chronology(made.sha("forecast"), SEALED, tier, "resolved", (only,))


def test_the_tier_that_a_store_states_counts_for_nothing(tmp_path: Path) -> None:
    """Keep the tier of a journal, although the reference and the opening claim the highest."""
    made = told_twice(1, 2)
    highest: AnchorTier = "external_independent"
    made.events = [replace(one, anchor=replace(one.anchor, tier=highest)) for one in made.events]
    assert asked(made, tmp_path).anchor_tier == "same_host_hub_sequence"


def test_a_forecast_without_an_opening_is_told_as_such(tmp_path: Path) -> None:
    """Say that no opening is recorded, however well the registration is placed."""
    made = Study()
    plan(made)
    registered = registration(made)
    announce(made, "forecast", registered, position(registered, 1))
    expected = Chronology(made.sha("forecast"), "missing", "author_clock", "unresolved", ())
    assert asked(made, tmp_path) == expected


type Told = tuple[Study, str, str]


def _changed(made: Study, before: bytes, after: bytes) -> None:
    """Put other bytes in the place of an archived document, and keep the anchor that names it."""
    made.originals[made.originals.index(before)] = after
    made.events = [
        replace(one, anchor=Anchor(one.anchor.tier, digest(after)))
        if one.anchor.reference_sha256 == digest(before)
        else one
        for one in made.events
    ]


def _with_evidence(first: Callable[[bytes], bytes], second: Callable[[bytes], bytes]) -> Study:
    """Return a forecast and an opening, each with evidence that is made from its event."""
    made = Study()
    plan(made)
    opened(made)
    registered = registration(made)
    at_opening = opening(made, registered)
    announce(made, "forecast", registered, first(registered))
    announce(made, "opening", at_opening, second(at_opening))
    return made


def _another_boot() -> Told:
    made = _with_evidence(lambda one: reading(one, 5), lambda one: reading(one, 9, digest("next")))
    return made, "another_boot", made.events[1].anchor.reference_sha256


def _another_journal() -> Told:
    made = _with_evidence(lambda one: position(one, 5), lambda one: position(one, 9, digest("b")))
    return made, "another_journal", made.events[1].anchor.reference_sha256


def _journal_began_anew() -> Told:
    made = _with_evidence(
        lambda one: position(one, 5), lambda one: position(one, 9, start=digest("again"))
    )
    return made, "journal_began_anew", made.events[1].anchor.reference_sha256


def _one_number_twice() -> Told:
    made = told_twice(5, 5)
    return made, "same_moment", made.events[1].anchor.reference_sha256


def _clock_and_journal() -> Told:
    made = _with_evidence(lambda one: reading(one, 5), lambda one: position(one, 9))
    return made, "evidence_not_comparable", made.events[1].anchor.reference_sha256


def _journal_and_clock() -> Told:
    made = _with_evidence(lambda one: position(one, 5), lambda one: reading(one, 9))
    return made, "evidence_not_comparable", made.events[1].anchor.reference_sha256


def _journal_and_log() -> Told:
    made = _with_evidence(
        lambda one: position(one, 5), lambda one: document(inclusion([b"a", one], 1))
    )
    return made, "evidence_not_comparable", made.events[1].anchor.reference_sha256


def _head_in_place_of_a_proof() -> Told:
    made = _with_evidence(lambda one: document(head([one])), lambda one: position(one, 9))
    return made, "evidence_not_comparable", made.events[0].anchor.reference_sha256


def _evidence_of_something_else() -> Told:
    made = _with_evidence(lambda _: position(b"an older event", 1), lambda one: position(one, 9))
    return made, "evidence_of_another_event", made.events[0].anchor.reference_sha256


def _evidence_that_is_none() -> Told:
    made = _with_evidence(lambda _: b'{"utc":"2026-12-01T00:00:00Z"}', lambda one: position(one, 9))
    return made, "evidence_refused", made.events[0].anchor.reference_sha256


def _evidence_that_is_not_there() -> Told:
    made = told_twice(1, 2)
    del made.originals[1]
    return made, "evidence_absent", made.events[0].anchor.reference_sha256


def _event_that_is_not_there() -> Told:
    made = told_twice(1, 2)
    del made.originals[2]
    return made, "event_absent", made.events[1].event_sha256


def _forecast_without_an_event() -> Told:
    made = told_twice(1, 2)
    del made.events[0]
    return made, "no_event", made.sha("forecast")


def _opening_without_an_event() -> Told:
    made = told_twice(1, 2)
    del made.events[1]
    return made, "no_event", made.sha("opening")


@pytest.mark.parametrize(
    "forged",
    [
        _another_boot,
        _another_journal,
        _journal_began_anew,
        _one_number_twice,
        _clock_and_journal,
        _journal_and_clock,
        _journal_and_log,
        _head_in_place_of_a_proof,
        _evidence_of_something_else,
        _evidence_that_is_none,
        _evidence_that_is_not_there,
        _event_that_is_not_there,
        _forecast_without_an_event,
        _opening_without_an_event,
    ],
)
def test_numbers_that_cannot_be_compared_show_nothing(
    tmp_path: Path, forged: Callable[[], Told]
) -> None:
    """Name the ground and the record, event or evidence to which it belongs."""
    made, ground, about = forged()
    assert not_shown(asked(made, tmp_path)) == (ground, about)


REFUSED, DISAGREES = "event_refused", "event_disagrees"


@pytest.mark.parametrize(
    ("changes", "ground"),
    [
        ({"schema": "example.event.v2"}, REFUSED),
        ({"kind": "protocol_frozen"}, REFUSED),
        ({"node_kind": "opening_record"}, REFUSED),
        ({"actor_role": "custodian"}, REFUSED),
        ({"experiment_id": 7}, REFUSED),
        ({"forecast_count": 0}, REFUSED),
        ({"frame_sha256": "frame"}, REFUSED),
        ({"node_sha256": "node"}, REFUSED),
        ({"said_at": "2026-12-01T00:00:00Z"}, REFUSED),
        ({"node_sha256": digest("another forecast")}, DISAGREES),
        ({"frame_sha256": digest("another frame")}, DISAGREES),
        ({"forecast_count": 11}, DISAGREES),
    ],
)
def test_an_event_of_something_else_stands_for_no_registration(
    tmp_path: Path, changes: dict[str, object], ground: str
) -> None:
    """Refuse an event of another form, and one that says something else than the forecast."""
    made = Study()
    plan(made)
    opened(made)
    registered = registration(made, **changes)
    at_opening = opening(made, registered)
    announce(made, "forecast", registered, position(registered, 1))
    announce(made, "opening", at_opening, position(at_opening, 2))
    assert not_shown(asked(made, tmp_path)) == (ground, digest(registered))


@pytest.mark.parametrize(
    ("changes", "ground"),
    [
        ({"schema": "example.event.v2"}, REFUSED),
        ({"kind": "forecast_registered"}, REFUSED),
        ({"node_kind": "forecast"}, REFUSED),
        ({"actor_role": "author"}, REFUSED),
        ({"forecast_event_sha256": "event"}, REFUSED),
        ({"node_sha256": digest("another opening")}, DISAGREES),
        ({"forecast_event_sha256": digest("another registration")}, DISAGREES),
    ],
)
def test_an_event_of_something_else_stands_for_no_opening(
    tmp_path: Path, changes: dict[str, object], ground: str
) -> None:
    """Refuse an event of another form, and one that names another registration."""
    made = Study()
    plan(made)
    opened(made)
    registered = registration(made)
    at_opening = opening(made, registered, **changes)
    announce(made, "forecast", registered, position(registered, 1))
    announce(made, "opening", at_opening, position(at_opening, 2))
    assert not_shown(asked(made, tmp_path)) == (ground, digest(at_opening))


def test_an_event_in_another_form_is_none(tmp_path: Path) -> None:
    """Refuse the right members with a space between them."""
    made = Study()
    plan(made)
    opened(made)
    registered = registration(made).replace(b",", b", ", 1)
    announce(made, "forecast", registered, position(registered, 1))
    assert not_shown(asked(made, tmp_path)) == (REFUSED, digest(registered))


def _named_experiment(length: int, of: str) -> Told:
    """Return an order whose event about a node has a length, reached by a long experiment name."""
    made = Study()
    plan(made)
    opened(made)
    short = registration(made, experiment_id="")
    name = "x" * (length - len(short)) if of == "forecast" else "example-1"
    registered = registration(made, experiment_id=name)
    name = "x" * (length - len(opening(made, registered, experiment_id="")))
    changes = {"experiment_id": name} if of == "opening" else {}
    at_opening = opening(made, registered, **changes)
    announce(made, "forecast", registered, position(registered, 1))
    announce(made, "opening", at_opening, position(at_opening, 2))
    event = registered if of == "forecast" else at_opening
    assert len(event) == length
    return made, "event_refused", digest(event)


@pytest.mark.parametrize("of", ["forecast", "opening"])
def test_an_event_has_at_most_4096_bytes(tmp_path: Path, of: str) -> None:
    """Read an event of exactly that length, and refuse one that is a byte longer."""
    made, _, _ = _named_experiment(4096, of)
    assert asked(made, tmp_path / "longest").chronology_order == "resolved"
    made, ground, about = _named_experiment(4097, of)
    assert not_shown(asked(made, tmp_path / "longer")) == (ground, about)


def test_the_edition_of_the_events_is_the_one_that_the_reader_names(tmp_path: Path) -> None:
    """Read events of another edition for a reader who trusts that one, and for no other."""
    made = Study()
    plan(made)
    opened(made)
    registered = registration(made, schema="another.event.v2")
    at_opening = opening(made, registered, schema="another.event.v2")
    announce(made, "forecast", registered, position(registered, 1))
    announce(made, "opening", at_opening, position(at_opening, 2))
    records = read(made, tmp_path)
    found = chronology(records, made.sha("forecast"), Trust("another.event.v2", ()))
    assert (found.opening, found.chronology_order) == (SEALED, "resolved")
    refused = chronology(records, made.sha("forecast"), NOBODY)
    assert not_shown(refused) == ("event_refused", digest(registered))


def _nobody_trusts_it() -> tuple[Told, Trust]:
    made, _, _ = in_a_log()
    return (made, "head_not_trusted", _named(made)), trusting(LARGER)


def _another_size() -> tuple[Told, Trust]:
    made, covering, _ = in_a_log()
    wrong = replace(covering, tree_size=covering.tree_size + 1)
    return (made, "head_not_trusted", _named(made)), trusting(wrong)


def _named(made: Study) -> str:
    """Return the digest that the opening names."""
    payload = made.nodes["opening"].payload
    assert isinstance(payload, OpeningRecord)
    return payload.anchor.reference_sha256


def _opening_names_another_head() -> tuple[Told, Trust]:
    made, covering, _ = in_a_log(named=LARGER)
    return (made, "another_head", _named(made)), trusting(covering, LARGER)


def _opening_names_no_head() -> tuple[Told, Trust]:
    made, covering, _ = in_a_log()
    opened(made)
    return (made, "evidence_absent", digest("nothing")), trusting(covering)


def _opening_names_something_else() -> tuple[Told, Trust]:
    made, covering, proof = in_a_log()
    opened(made, anchor=Anchor("external_independent", digest(proof)))
    return (made, "another_head", digest(proof)), trusting(covering)


@pytest.mark.parametrize(
    "forged",
    [
        _nobody_trusts_it,
        _another_size,
        _opening_names_another_head,
        _opening_names_no_head,
        _opening_names_something_else,
    ],
)
def test_a_head_counts_only_when_it_is_named_and_trusted(
    tmp_path: Path, forged: Callable[[], tuple[Told, Trust]]
) -> None:
    """Leave the order open when the reader or the opening knows another head, or none."""
    (made, ground, about), trust = forged()
    assert not_shown(asked(made, tmp_path, trust)) == (ground, about)


def _path(data: bytes, change: Callable[[list[str]], list[str]]) -> bytes:
    """Return a proof with another path."""
    text = data.decode()
    start, end = text.index('"path":[') + 7, text.index("]") + 1
    old = [one.strip('"') for one in text[start + 1 : end - 1].split(",")]
    return (text[:start] + encode(change(old)).decode() + text[end:]).encode()


@pytest.mark.parametrize(
    "change",
    [
        lambda proof: _path(proof, lambda path: path[:-1]),
        lambda proof: _path(proof, lambda path: [*path, path[0]]),
        lambda proof: _path(proof, lambda path: [digest("another"), *path[1:]]),
        lambda proof: proof.replace(b'"index":2', b'"index":3'),
    ],
)
def test_a_changed_proof_fails(tmp_path: Path, change: Callable[[bytes], bytes]) -> None:
    """Refuse a shorter path, a longer one, one with another digest, and another place."""
    made, covering, proof = in_a_log()
    wrong = change(proof)
    assert wrong != proof
    _changed(made, proof, wrong)
    found = asked(made, tmp_path, trusting(covering))
    assert not_shown(found) == ("proof_fails", digest(wrong))


def test_a_log_whose_event_is_not_archived_shows_nothing(tmp_path: Path) -> None:
    """Need the bytes of the event, because the log holds them and not their digest."""
    made, covering, _ = in_a_log()
    event = made.originals.pop(0)
    found = asked(made, tmp_path, trusting(covering))
    assert not_shown(found) == ("event_absent", digest(event))


def test_one_early_opening_spoils_the_seal(tmp_path: Path) -> None:
    """Report every opening, and give the worst of them for the whole."""
    made = told_twice(5, 9)
    opened(made, "early", outcomes=OUTCOMES[:1])
    at_opening = opening(made, made.originals[0], "early")
    announce(made, "early", at_opening, position(at_opening, 4))
    found = asked(made, tmp_path)
    assert (found.opening, found.chronology_order) == (EARLY, "resolved")
    assert found.anchor_tier == "same_host_hub_sequence"
    said = {one.opening_sha256: one.opening for one in found.openings}
    assert said == {made.sha("opening"): SEALED, made.sha("early"): EARLY}
    assert [one.opening_sha256 for one in found.openings] == sorted(said)


def test_one_opening_without_an_order_leaves_the_whole_open(tmp_path: Path) -> None:
    """Lose the tier and the order for all, and keep an early opening that is known."""
    made = told_twice(5, 9)
    opened(made, "untold", outcomes=OUTCOMES[1:])
    found = asked(made, tmp_path / "unknown")
    assert (found.opening, found.chronology_order) == (None, "unresolved")
    assert (found.anchor_tier, len(found.openings)) == ("author_clock", 2)
    early = told_twice(5, 4)
    opened(early, "untold", outcomes=OUTCOMES[1:])
    found = asked(early, tmp_path / "early")
    assert (found.opening, found.chronology_order) == (EARLY, "unresolved")
    assert (found.anchor_tier, len(found.openings)) == ("author_clock", 2)


@pytest.mark.parametrize(("number", "side"), [(2, EARLY), (8, SEALED)])
def test_an_outcome_opened_for_another_forecast_is_open(
    tmp_path: Path, number: int, side: str
) -> None:
    """Count the opening of a shared outcome, and no opening of other outcomes."""
    made = told_twice(5, 9)
    for name, outcomes, sequence in (
        ("older", OUTCOMES[1:], number),
        ("unrelated", (digest("third outcome"),), 3),
    ):
        plan(made, name)
        registered = registration(made, name)
        announce(made, name, registered, position(registered, 1 if name == "older" else 0))
        opened(made, f"{name} opening", name, outcomes)
        at_opening = opening(made, registered, f"{name} opening")
        announce(made, f"{name} opening", at_opening, position(at_opening, sequence))
    found = asked(made, tmp_path)
    said = {one.opening_sha256: one.opening for one in found.openings}
    assert said == {made.sha("opening"): SEALED, made.sha("older opening"): side}
    assert (found.opening, found.chronology_order) == (side, "resolved")


def test_a_question_about_no_forecast_is_refused(tmp_path: Path) -> None:
    """Tell a digest of nothing from a node of another kind."""
    made = told_twice(1, 2)
    records = read(made, tmp_path)
    for about, code in (("9b", "unknown_record"), (made.sha("opening"), "other_node_kind")):
        with pytest.raises(QuestionError) as refused:
            chronology(records, about, NOBODY)
        assert refused.value.code == code


HEADS = [
    {"root_sha256": digest("one"), "tree_size": 1, "tier": "external_independent"},
    {"root_sha256": digest("two"), "tree_size": 2, "tier": "isolated_internal_anchor"},
]


def test_the_trust_of_a_reader_is_a_plain_file() -> None:
    """Read the edition and the heads, whatever the order and the space between the members."""
    expected = Trust(
        EDITION,
        (
            TrustedHead(LogHead(1, digest("one")), "external_independent"),
            TrustedHead(LogHead(2, digest("two")), "isolated_internal_anchor"),
        ),
    )
    data = encode({"event_edition": EDITION, "heads": HEADS})
    assert parse_trust(data) == expected
    assert parse_trust(b"\n " + data.replace(b",", b" ,\n") + b"\n") == expected
    assert parse_trust(encode({"event_edition": EDITION, "heads": []})) == NOBODY


@pytest.mark.parametrize(
    ("changes", "refusal"),
    [
        ({"event_edition": 1}, "wrong_type: trust.event_edition is no text"),
        ({"heads": {}}, "wrong_type: trust.heads is no array"),
        ({"heads": [1]}, "wrong_type: trust.heads is no object"),
        ({"clock": BOOT}, "unexpected_field: trust has a member that it does not know"),
        ({"heads": [HEADS[0], HEADS[0]]}, "duplicate_member: trust.heads names a head twice"),
        (
            {"heads": [HEADS[0], {**HEADS[0], "tier": "isolated_internal_anchor"}]},
            "duplicate_member: trust.heads names a head twice",
        ),
        (
            {"heads": [{**HEADS[0], "tree_size": 0}]},
            "invalid_value: trust.heads.tree_size is no whole number from 1",
        ),
        (
            {"heads": [{**HEADS[0], "root_sha256": "one"}]},
            "invalid_value: trust.heads.root_sha256 is no lowercase SHA-256",
        ),
        (
            {"heads": [{**HEADS[0], "tier": "same_host_hub_sequence"}]},
            "invalid_value: trust.heads.tier is none of: "
            "isolated_internal_anchor, external_independent",
        ),
    ],
)
def test_a_trust_that_is_not_plain_is_refused(changes: dict[str, object], refusal: str) -> None:
    """Refuse a wrong member, a tier that no head can have, and a head that stands twice."""
    with pytest.raises(RecordError) as refused:
        parse_trust(encode({"event_edition": EDITION, "heads": HEADS, **changes}))
    assert str(refused.value) == refusal


def test_a_trust_has_a_bound() -> None:
    """Read a file of one mebibyte and refuse one that is a byte longer."""
    data = encode({"event_edition": EDITION, "heads": []})
    assert parse_trust(data.ljust(2**20)) == NOBODY
    with pytest.raises(RecordError, match="^document_too_large: "):
        parse_trust(data.ljust(2**20 + 1))
