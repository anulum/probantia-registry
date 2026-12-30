# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the questions
"""Ask an invented campaign what became of it, and compare every answer with one written by hand."""

from __future__ import annotations

from dataclasses import asdict, replace
from typing import Any, cast

import pytest
from probantia_admission.payload import AdmissionReceipt, Attestation, DispositionKind, OutcomeRef

from campaign_records import (
    SAID,
    attempt,
    campaign,
    decide,
    derive,
    dispose,
    frame,
    freeze,
    idea,
    outcome,
    propose,
    request,
    score,
    verdict,
)
from probantia_registry.answers import Counts
from probantia_registry.questions import QuestionError, Questions
from probantia_registry.records import Records
from study_records import Study, domain_record

#: What the campaign tried, counted by hand from its description.
WHOLE = Counts(
    requests=4,
    accepted=1,
    declined=1,
    deferred=0,
    answered_differently=1,
    unanswered=1,
    attempts=5,
    ends={"aborted": 1, "completed": 4},
    with_verdict=3,
    without_verdict=2,
    submitted=3,
    never_submitted=2,
    outcomes=5,
    available=4,
    unavailable={"not_released": 1},
    scores=1,
    receipts=5,
    admitted=2,
    refused={"custody_digest_mismatch": 1},
    pending={"awaiting_review": 1},
    not_submitted=1,
    withdrawn=1,
)
#: What was tried under its first frame alone.
FIRST = Counts(
    requests=2,
    accepted=1,
    declined=1,
    deferred=0,
    answered_differently=0,
    unanswered=0,
    attempts=2,
    ends={"completed": 2},
    with_verdict=2,
    without_verdict=0,
    submitted=2,
    never_submitted=0,
    outcomes=3,
    available=3,
    unavailable={},
    scores=1,
    receipts=3,
    admitted=2,
    refused={"custody_digest_mismatch": 1},
    pending={},
    not_submitted=0,
    withdrawn=1,
)
#: What lies beside the campaign.
BESIDE = {
    "frames": ("foreign frame",),
    "attempts": ("loose attempt",),
    "verdicts": ("loose attempt verdict", "loose verdict"),
    "outcomes": ("loose attempt outcome", "loose mean"),
    "scores": ("loose score",),
    "receipts": ("loose receipt",),
    "costs": ("loose attempt hours", "loose hours"),
    "dispositions": ("loose attempt withdrawal", "loose withdrawal"),
}


def questions(made: Study) -> Questions:
    """Return the questions about the records of a study."""
    return Questions(
        Records(
            {made.sha(name): node for name, node in made.nodes.items()},
            {str(at): edge for at, edge in enumerate(made.edges)},
        )
    )


def named(made: Study, value: Any) -> Any:
    """Return an answer with the names of the records instead of their digests."""
    names = {made.sha(name): name for name in made.nodes}

    def read(one: Any) -> Any:
        if isinstance(one, dict):
            return {key: read(item) for key, item in one.items()}
        if isinstance(one, (list, tuple)):
            return tuple(read(item) for item in one)
        return names.get(one, one)

    return read(value if isinstance(value, tuple) else asdict(value))


def beside(made: Study, answer: Any) -> dict[str, tuple[str, ...]]:
    """Return the names of what an answer lists as unjoined."""
    return {kind: tuple(sorted(names)) for kind, names in named(made, answer.unjoined).items()}


def by_name(entries: Any) -> dict[str, Any]:
    """Return entries by the name of their record."""
    return {entry["sha256"]: entry for entry in entries}


@pytest.mark.parametrize("asked", ["first idea", "second idea"])
def test_every_attempt_of_a_hypothesis_is_in_its_answer(asked: str) -> None:
    """Find all five ends under both frames, whichever version of the hypothesis is asked about."""
    made = campaign()
    answer = questions(made).hypothesis(made.sha(asked))
    assert (answer.asked, answer.lineage.counts) == (made.sha(asked), WHOLE)
    said = named(made, answer)
    assert beside(made, answer) == BESIDE
    frames = by_name(said["lineage"]["frames"])
    under = {
        name: {
            one["sha256"]: {attempt["sha256"] for attempt in one["attempts"]}
            for one in frame["requests"]
        }
        for name, frame in frames.items()
    }
    assert under == {
        "first frame": {"sweep": {"supported", "refuted"}, "refused beam": set()},
        "second frame": {
            "late sweep": {"refuted", "undecided", "failed"},
            "silent sweep": {"unsubmitted"},
        },
    }


def withdrawal(name: str, hour: int) -> dict[str, str]:
    """Return the entry of a withdrawal at an hour of the day."""
    return {
        "sha256": name,
        "disposition": "withdrawn",
        "reason_code": name.replace(" ", "_"),
        "effective_utc": f"2026-12-27T{hour}:00:00Z",
    }


def attempts(made: Study) -> dict[str, Any]:
    """Return every attempt in the answer about the campaign, by its name."""
    lineage = questions(made).hypothesis(made.sha("first idea")).lineage
    requests = [one for frame in lineage.frames for one in frame.requests]
    return by_name(named(made, tuple(asdict(one) for each in requests for one in each.attempts)))


def test_the_words_of_a_domain_are_repeated_as_they_are() -> None:
    """Repeat each verdict, each end and the reason why an outcome is missing."""
    found = attempts(campaign())
    verdicts = {name: [one["verdict"] for one in each["verdicts"]] for name, each in found.items()}
    assert verdicts == {
        "supported": ["SUPPORTED"],
        "refuted": ["REFUTED"],
        "undecided": ["INCONCLUSIVE"],
        "failed": [],
        "unsubmitted": [],
    }
    assert found["failed"] == {
        "sha256": "failed",
        "attempt_id": "run failed",
        "owner": "alpha-domain",
        "terminal_state": "aborted",
        "verdicts": (),
        "outcomes": (),
        "receipts": (),
        "costs": (),
        "dispositions": (),
    }
    (missing,) = found["undecided"]["outcomes"]
    assert (missing["sha256"], missing["unavailable"]) == ("undecided outcome", "not_released")
    (given,) = found["supported"]["outcomes"]
    assert (given["sha256"], given["unavailable"]) == ("supported outcome", None)
    (against,) = found["refuted"]["verdicts"]
    assert (against["scope"], against["authority"]) == ("One day.", "the board")


def test_every_decision_stands_in_the_order_of_its_time() -> None:
    """Keep a refusal beside its repair, and a withdrawal beside the restoration."""
    found = attempts(campaign())
    outcomes = by_name(found["refuted"]["outcomes"])
    assert (
        outcomes["refuted outcome"]["scores"] == outcomes["refuted outcome"]["derived_from"] == ()
    )
    assert outcomes["refuted mean"]["derived_from"] == ("refuted outcome",)
    (score,) = outcomes["refuted mean"]["scores"]
    assert score["metric"] == "refuted score"
    refusal, repair = score["receipts"]
    assert (refusal["sha256"], refusal["ground"], refusal["repairs"]) == (
        "refusal",
        "custody_digest_mismatch",
        (),
    )
    assert (repair["sha256"], repair["ground"], repair["repairs"]) == ("repair", None, ("refusal",))
    assert repair["ceiling"] == {"reference": "simulator", "strength": "feasibility"}
    assert (refusal["decided_utc"], repair["decided_utc"]) == (
        "2026-12-27T10:00:00Z",
        "2026-12-27T11:00:00Z",
    )
    (waiting,) = found["undecided"]["receipts"]
    assert (waiting["pending_reason"], waiting["ceiling"]) == ("awaiting_review", None)
    (nothing,) = found["unsubmitted"]["receipts"]
    assert (nothing["sha256"], nothing["admission_status"]) == (
        "nothing submitted",
        "not_submitted",
    )
    (against,) = found["refuted"]["verdicts"]
    restoration = {**withdrawal("restoration", 15), "disposition": "restored"}
    assert against["dispositions"] == (withdrawal("withdrawal", 14), restoration)


def test_the_versions_name_each_other_and_what_froze_them() -> None:
    """Tell what replaced what, for hypotheses and frames, and what each version tests."""
    made = campaign()
    said = named(made, questions(made).hypothesis(made.sha("second idea")).lineage)
    ideas = by_name(said["hypotheses"])
    assert ideas["first idea"] == {
        "sha256": "first idea",
        "statement": "The mode is damped: first idea.",
        "scope": "One model.",
        "state": "tested",
        "replaces": (),
        "replaced_by": ("second idea",),
        "frames": ("first frame",),
        "dispositions": (),
    }
    second = ideas["second idea"]
    assert (second["state"], second["replaces"], second["frames"]) == ("open", ("first idea",), ())
    frames = by_name(said["frames"])
    first, second = frames["first frame"], frames["second frame"]
    assert first["version"] == "first frame"
    assert (first["replaces"], first["replaced_by"]) == ((), ("second frame",))
    assert (second["freezes"], second["replaces"]) == ((), ("first frame",))
    (declined,) = [one for one in first["requests"] if one["sha256"] == "refused beam"]
    assert declined == {
        "sha256": "refused beam",
        "question": "Is it damped: refused beam?",
        "requested_adapter": "sweep",
        "answers": (
            {
                "sha256": "refused beam declined",
                "decision": "declined",
                "reason": "It is declined.",
                "dispositions": (withdrawal("answer withdrawal", 19),),
            },
        ),
        "attempts": (),
        "costs": (),
        "dispositions": (),
    }


def test_what_was_planned_and_spent_stands_beside_what_was_done() -> None:
    """Repeat a review against the protocol, forecasts with their opening, a freeze and costs."""
    made = campaign()
    lineage = questions(made).hypothesis(made.sha("first idea")).lineage
    first = by_name(named(made, lineage)["frames"])["first frame"]
    assert first["freezes"] == (
        {"sha256": "first freeze", "dispositions": (withdrawal("freeze withdrawal", 18),)},
    )
    assert first["reviews"] == (
        {
            "sha256": "forecasts review",
            "verdict": "CHANGES_REQUESTED",
            "points": ("The interval is not named.",),
            "dispositions": (),
        },
    )
    assert first["forecasts"] == (
        {
            "sha256": "forecasts",
            "forecast_count": 12,
            "openings": ({"sha256": "forecasts opening", "dispositions": ()},),
            "dispositions": (),
        },
    )
    (sweep,) = [one for one in first["requests"] if one["sha256"] == "sweep"]
    assert sweep["costs"] == ({"sha256": "sweep hours", "dispositions": ()},)
    (refuted,) = [one for one in sweep["attempts"] if one["sha256"] == "refuted"]
    assert refuted["costs"] == ({"sha256": "refuted hours", "dispositions": ()},)


def test_an_edge_beside_a_named_record_changes_nothing() -> None:
    """Answer alike whether or not somebody wrote the edges that the records state themselves."""
    made = campaign()
    before = questions(made).hypothesis(made.sha("first idea"))
    for kind, source, target in (
        ("requests", "sweep", "first frame"),
        ("decides", "refused beam declined", "refused beam"),
        ("freezes", "first freeze", "first frame"),
        ("disposes", "restoration", "against it"),
    ):
        made.join(kind, source, target)
    assert questions(made).hypothesis(made.sha("first idea")) == before


@pytest.mark.parametrize("asked", ["first frame", "second frame"])
def test_the_counts_of_an_experiment_stand_by_frame_and_together(asked: str) -> None:
    """Count the attempt that two requests share once in the sum and under each of its frames."""
    made = campaign()
    answer = questions(made).experiment(made.sha(asked))
    assert (answer.asked, answer.counts) == (made.sha(asked), WHOLE)
    said = {one["frame"]["sha256"]: one for one in named(made, answer)["frames"]}
    lineage = questions(made).hypothesis(made.sha("first idea")).lineage
    assert tuple(one.frame for one in answer.frames) == lineage.frames
    first = said["first frame"]
    assert (first["hypotheses"], first["counts"]) == (("first idea",), asdict(FIRST))
    second = said["second frame"]["counts"]
    assert (second["requests"], second["attempts"], second["receipts"]) == (2, 4, 4)
    assert (second["with_verdict"], second["never_submitted"]) == (2, 2)
    assert beside(made, answer) == BESIDE


def test_a_frame_that_tests_no_hypothesis_has_counts_too() -> None:
    """Ask about the frame that the answers list as unjoined."""
    made = campaign()
    answer = questions(made).experiment(made.sha("foreign frame"))
    assert (answer.counts.requests, answer.counts.unanswered, answer.counts.attempts) == (1, 1, 1)
    (only,) = answer.frames
    assert only.hypotheses == ()
    assert [one.sha256 for one in only.frame.requests[0].attempts] == [made.sha("foreign attempt")]


@pytest.mark.parametrize("version", ["0.3.0", "0.3.1"])
def test_a_model_version_leads_back_to_every_failure(version: str) -> None:
    """Follow both ways from the evidence to the hypothesis, and return its whole lineage."""
    made = campaign()
    asked = questions(made)
    answer = asked.model("surrogate", version)
    assert (answer.model, answer.model_version) == ("surrogate", version)
    assert answer.lineages == (asked.hypothesis(made.sha("first idea")).lineage,)
    said = named(made, answer)
    assert beside(made, answer) == BESIDE
    proposals = by_name(said["proposals"])
    first, later = proposals["proposal"], proposals["later proposal"]
    evidence = {
        one["receipt"]["sha256"]: (one["attempts"], one["hypotheses"]) for one in first["evidence"]
    }
    assert evidence == {
        "admission": (("supported",), ("first idea",)),
        "repair": (("refuted",), ("first idea",)),
    }
    assert [one["receipt"]["repairs"] for one in later["evidence"]] == [("refusal",)]
    assert (first["model_version"], later["model_version"]) == ("0.3.0", "0.3.1")
    assert (first["replaced_by"], later["replaces"]) == (("later proposal",), ("proposal",))
    assert first["decisions"] == (
        {
            "sha256": "rejection",
            "decision": "rejected",
            "dispositions": (withdrawal("rejection withdrawal", 20),),
        },
    )
    assert (later["decisions"], later["expected_effect"]) == ((), "The error falls.")
    assert (first["model"], first["dispositions"]) == ("surrogate", ())


def test_evidence_without_a_hypothesis_leads_to_none() -> None:
    """Return a proposal whose attempt followed no request, and no lineage."""
    made = campaign()
    made.edges = [one for one in made.edges if one.edge_kind != "attempts"]
    answer = questions(made).model("surrogate", "0.3.1")
    assert answer.lineages == ()
    ((evidence,), _) = sorted((one.evidence for one in answer.proposals), key=len)
    assert (evidence.attempts, evidence.hypotheses) == ((made.sha("refuted"),), ())


def test_evidence_from_a_derived_outcome_leads_to_every_attempt_behind_it() -> None:
    """Follow a chain of derived outcomes back to the attempt of another hypothesis."""
    made = Study()
    for name in ("first", "second", "third"):
        idea(made, f"{name} idea")
        frame(made, f"{name} frame", f"{name} idea")
        request(made, f"{name} request", f"{name} frame", "accepted")
        attempt(made, name, f"{name} request")
    outcome(made, "measured", "first")
    derive(made, "mean", "second", "measured")
    derive(made, "trend", "second", "mean")
    score(made, "error", "trend")
    decide(made, "admission", "admitted", "error")
    propose(made, "proposal", "0.4.0", "admission")
    answer = questions(made).model("surrogate", "0.4.0")
    (evidence,) = answer.proposals[0].evidence
    assert named(made, tuple(sorted(evidence.attempts))) == named(
        made, tuple(sorted((made.sha("first"), made.sha("second"))))
    )
    assert set(evidence.hypotheses) == {made.sha("first idea"), made.sha("second idea")}
    asked = {tuple(one.sha256 for one in lineage.hypotheses) for lineage in answer.lineages}
    assert asked == {(made.sha("first idea"),), (made.sha("second idea"),)}


def _tried(*names: str) -> Study:
    """Return one hypothesis under one frame with a request and the named attempts."""
    made = Study()
    idea(made, "idea")
    frame(made, "frame", "idea")
    request(made, "ask", "frame", "accepted")
    for name in names:
        attempt(made, name, "ask")
    return made


def _of(made: Study) -> dict[str, Any]:
    """Return the attempts of the only request by their names."""
    answer = questions(made).hypothesis(made.sha("idea"))
    found = answer.lineage.frames[0].requests[0].attempts
    return by_name(named(made, tuple(asdict(one) for one in found)))


def _receipt(made: Study, name: str, **changes: object) -> None:
    """Change members of a receipt under its name; edges to it are not there yet."""
    payload = made.nodes[name].payload
    assert isinstance(payload, AdmissionReceipt)
    made.add(name, replace(payload, **cast("Any", changes)))


def test_every_basis_of_an_outcome_counts() -> None:
    """Follow the second basis of an outcome to the outcome from which it was derived."""
    made = _tried("first", "second")
    outcome(made, "measured", "first")
    outcome(made, "mean", "second")
    derive(made, "helper", "second", "measured")
    given, helper = made.nodes["mean"].payload, made.nodes["helper"].payload
    assert isinstance(given, OutcomeRef) and isinstance(helper, OutcomeRef)
    given_by_second = ("produces", made.sha("second"))
    made.edges = [one for one in made.edges if (one.edge_kind, one.from_sha256) != given_by_second]
    del made.nodes["helper"]
    (derived,) = helper.observation_basis
    other = replace(SAID, predicate="mode_frequency", basis="historical_as_reported")
    made.add("mean", replace(given, observation_basis=(other, derived)))
    made.join("produces", "second", "mean")
    (found,) = _of(made)["second"]["outcomes"]
    assert (found["sha256"], found["derived_from"]) == ("mean", ("measured",))


def test_only_a_receipt_without_a_submission_is_joined_by_its_digests() -> None:
    """Keep a decision on one attempt away from another whose bytes it also verified."""
    made = _tried("first", "second")
    decide(made, "admission", "admitted", "first")
    made.edges.pop()
    received = tuple(sorted(domain_record(name).full_byte_sha256 for name in ("first", "second")))
    _receipt(made, "admission", verified_digests=received)
    made.join("admits", "admission", "first")
    found = _of(made)
    assert [one["sha256"] for one in found["first"]["receipts"]] == ["admission"]
    assert found["second"]["receipts"] == ()


def test_an_attested_digest_joins_a_receipt_without_a_submission() -> None:
    """Find the record whose bytes somebody vouched for and nobody verified."""
    made = _tried("vouched")
    decide(made, "nothing", "not_submitted", "vouched")
    vouched = Attestation(domain_record("vouched").full_byte_sha256, "role-cu1", signed=False)
    _receipt(made, "nothing", verified_digests=(), attested_digests=(vouched,))
    (only,) = _of(made)["vouched"]["receipts"]
    assert (only["sha256"], only["admission_status"]) == ("nothing", "not_submitted")


def test_a_score_can_stand_without_a_submission() -> None:
    """Join a receipt to a score by the digest of its result."""
    made = _tried("scored")
    outcome(made, "measured", "scored")
    score(made, "error", "measured")
    decide(made, "nothing", "not_submitted", "error")
    ((entry,),) = [one["scores"] for one in _of(made)["scored"]["outcomes"]]
    assert [one["sha256"] for one in entry["receipts"]] == ["nothing"]


def test_versions_stand_in_the_order_of_their_digests() -> None:
    """Return five versions of a hypothesis and of its frame sorted, wherever the question begins."""
    made = Study()
    for number in range(5):
        before = f"{number - 1}" if number else None
        idea(made, f"idea {number}", replaces=before and f"idea {before}")
        frame(made, f"frame {number}", replaces=before and f"frame {before}")
    made.join("frames", "idea 0", "frame 0")
    lineage = questions(made).hypothesis(made.sha("idea 3")).lineage
    for kind, entries in (("idea", lineage.hypotheses), ("frame", lineage.frames)):
        expected = sorted(made.sha(f"{kind} {number}") for number in range(5))
        assert [one.sha256 for one in entries] == expected


def test_dispositions_stand_in_the_order_of_time_then_of_digests() -> None:
    """Sort six withdrawals and restorations, two of them in each of three seconds."""
    made = _tried("changed")
    for number, hour in enumerate(("16", "14", "15", "14", "16", "15")):
        kind: DispositionKind = "restored" if number % 2 else "withdrawn"
        dispose(made, f"word {number}", made.sha("changed"), kind, hour)
    found = [
        (one["effective_utc"], made.sha(one["sha256"]))
        for one in _of(made)["changed"]["dispositions"]
    ]
    assert len(found) == 6
    assert found == sorted(found)


def test_evidence_under_a_later_frame_leads_to_the_hypothesis_of_an_earlier_one() -> None:
    """Follow the versions of a frame, because only the first one names the hypothesis."""
    made = _tried()
    frame(made, "corrected frame", replaces="frame")
    request(made, "again", "corrected frame", "accepted")
    attempt(made, "late", "again")
    decide(made, "admission", "admitted", "late")
    propose(made, "proposal", "0.5.0", "admission")
    answer = questions(made).model("surrogate", "0.5.0")
    (evidence,) = answer.proposals[0].evidence
    assert (evidence.attempts, evidence.hypotheses) == ((made.sha("late"),), (made.sha("idea"),))
    assert len(answer.lineages) == 1


def test_a_record_that_was_only_restored_is_not_counted_as_withdrawn() -> None:
    """Count two withdrawn attempts, and not a third about which only a restoration is known."""
    made = _tried("one", "two", "three")
    dispose(made, "first word", made.sha("one"), "withdrawn", "14")
    dispose(made, "second word", made.sha("two"), "withdrawn", "14")
    dispose(made, "third word", made.sha("three"), "restored", "14")
    counts = questions(made).hypothesis(made.sha("idea")).lineage.counts
    assert (counts.attempts, counts.withdrawn) == (3, 2)


def test_a_question_about_nothing_is_refused() -> None:
    """Refuse an unknown digest, a node of another kind, and a model that no proposal names."""
    made = campaign()
    asked = questions(made)
    for ask, sha256, code in (
        (asked.hypothesis, "0" * 64, "unknown_record"),
        (asked.experiment, "", "unknown_record"),
        (asked.hypothesis, made.sha("first frame"), "other_node_kind"),
        (asked.experiment, made.sha("first idea"), "other_node_kind"),
    ):
        with pytest.raises(QuestionError) as refused:
            ask(sha256)
        assert (refused.value.code, str(refused.value)) == (code, code)
    for model, version in (("surrogate", "0.4.0"), ("Surrogate", "0.3.0")):
        with pytest.raises(QuestionError, match="unknown_model"):
            asked.model(model, version)


def _framed(made: Study) -> None:
    frame(made, "one", "idea")


def _requested(made: Study) -> None:
    _framed(made)
    request(made, "ask", "one", "accepted")
    attempt(made, "try", "ask")


def _frozen(made: Study) -> None:
    _requested(made)
    freeze(made, "ice", "one")


def _tested(made: Study) -> None:
    _frozen(made)
    verdict(made, "word", "REFUTED", "try")


def _changed_afterwards(made: Study) -> None:
    _tested(made)
    frame(made, "two", replaces="one")


def _beside_a_new_one(made: Study) -> None:
    _tested(made)
    frame(made, "two", "idea")


@pytest.mark.parametrize(
    ("change", "state"),
    [
        (lambda _: None, "open"),
        (_framed, "framed"),
        (_requested, "framed"),
        (_frozen, "frozen"),
        (_tested, "tested"),
        (_changed_afterwards, "framed"),
        (_beside_a_new_one, "tested"),
    ],
)
def test_the_state_follows_from_the_frames_that_nothing_replaced(change: Any, state: str) -> None:
    """Derive the state from the records, and start again when a new frame replaces a tested one."""
    made = Study()
    idea(made, "idea")
    change(made)
    (entry,) = questions(made).hypothesis(made.sha("idea")).lineage.hypotheses
    assert entry.state == state
