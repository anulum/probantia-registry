# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — properties of the order of a registration and an opening
"""Hold the order to what may never happen: less evidence that gives more."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from itertools import product
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir
from probantia_admission.ceiling import CUSTODIANS, EVALUATORS, OPENINGS, Procedure, claim_ceiling
from probantia_admission.payload import STRENGTHS, Anchor
from probantia_admission.record import record_sha256

from kept_log import head, inclusion
from order_records import (
    NOBODY,
    announce,
    document,
    opened,
    opening,
    plan,
    position,
    reading,
    registration,
    trusting,
)
from probantia_registry.chronology import Chronology, Trust, chronology
from probantia_registry.records import Records
from study_records import Study, digest

set_hypothesis_home_dir(Path(__file__).resolve().parents[1] / ".tool-cache/hypothesis")
PROFILE = settings(database=None, deadline=None, max_examples=150)


def held(made: Study) -> Records:
    """Return the records of a study without writing them to a disk."""
    nodes = {record_sha256(node): node for node in made.nodes.values()}
    events = {str(number): one for number, one in enumerate(made.events)}
    return Records(nodes, {}, None, events, {digest(data): data for data in made.originals})


@st.composite
def cases(draw: st.DrawFn) -> tuple[Study, Trust]:
    """Draw a forecast with up to three openings and evidence of any kind, and a trust."""
    made = Study()
    plan(made)
    registered = registration(made)
    entries = [registered, *(f"entry {at}".encode() for at in range(draw(st.integers(0, 6))))]
    covering, external = head(entries), draw(st.booleans())
    kind = draw(st.sampled_from(["clock", "journal", "log"]))
    places: dict[str, Callable[[bytes, int], bytes]] = {
        "clock": reading,
        "journal": position,
        "log": lambda event, _: document(inclusion([event, *entries[1:]], 0)),
    }
    place = places[kind]
    announce(made, "forecast", registered, place(registered, draw(st.integers(0, 5))))
    said = document(covering)
    made.originals.append(said)
    for at in range(draw(st.integers(0, 3))):
        outcomes = (digest("shared"), digest(f"own {at}"))
        name = f"opening {at}"
        opened(made, name, outcomes=outcomes, anchor=Anchor("external_independent", digest(said)))
        event = opening(made, registered, name)
        announce(made, name, event, place(event, draw(st.integers(0, 5))))
    return made, trusting(covering, external=external) if draw(st.booleans()) else NOBODY


def strengths(found: Chronology) -> list[int]:
    """Return the strongest claim for every evaluator and custodian, whatever is not known."""
    sides = OPENINGS if found.opening is None else (found.opening,)
    result: list[int] = []
    for evaluator, custodian in product(EVALUATORS, CUSTODIANS):
        possible = {
            claim_ceiling(
                Procedure(
                    reference="physical",
                    openings=(side,),
                    anchor_tier=found.anchor_tier,
                    chronology_order=found.chronology_order,
                    evaluator=evaluator,
                    custodian=custodian,
                    envelope_issued=True,
                    scores_attested_by_author_only=False,
                    reanalysis_with_changed_scorer=False,
                )
            ).ceiling.strength
            for side in sides
        }
        # What is not known of the opening makes no difference to the claim.
        assert len(possible) == 1
        result.append(STRENGTHS.index(possible.pop()))
    return result


@PROFILE
@given(case=cases(), data=st.data())
def test_less_evidence_never_gives_a_stronger_claim(
    case: tuple[Study, Trust], data: st.DataObject
) -> None:
    """Take any documents and references away, or the trust, and compare every ceiling."""
    made, trust = case
    records = held(made)
    before = strengths(chronology(records, made.sha("forecast"), trust))
    kept = data.draw(st.sets(st.sampled_from(sorted(records.originals))))
    events = data.draw(st.sets(st.sampled_from(sorted(records.events))))
    fewer = replace(
        records,
        events={one: said for one, said in records.events.items() if one in events},
        originals={one: said for one, said in records.originals.items() if one in kept},
    )
    for less, given_trust in ((fewer, trust), (records, NOBODY), (fewer, NOBODY)):
        after = strengths(chronology(less, made.sha("forecast"), given_trust))
        assert all(low <= high for low, high in zip(after, before, strict=True))


@PROFILE
@given(case=cases())
def test_the_whole_is_never_better_than_a_part(case: tuple[Study, Trust]) -> None:
    """Ask about the store with one opening alone, and never get less than for all together."""
    made, trust = case
    together = strengths(chronology(held(made), made.sha("forecast"), trust))
    names = [name for name in made.nodes if name.startswith("opening")]
    for name in names:
        alone = held(made)
        absent = {made.sha(one) for one in names if one != name}
        nodes = {one: node for one, node in alone.nodes.items() if one not in absent}
        single = strengths(chronology(replace(alone, nodes=nodes), made.sha("forecast"), trust))
        assert all(low <= high for low, high in zip(together, single, strict=True))
