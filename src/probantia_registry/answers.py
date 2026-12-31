# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — what a store answers, and the counts of an experiment
"""Hold the answers of a store as typed values, and count what was tried and what became of it.

Every entry names its record by digest and repeats the words that matter to a reader. The verdict
of a domain and the end of an attempt are the domain's own words. This package adds none: it never
says that a hypothesis is supported or refuted.

Examples
--------
>>> attempt = AttemptEntry("9b", "sweep-7", "alpha", "stopped", (), (), (), (), ())
>>> declined = AnswerEntry("4f", "declined", "The beam is off.", ())
>>> counts = count([
...     RequestEntry("1a", "Is it damped?", "sweep", (), (attempt,), (), ()),
...     RequestEntry("2b", "Is it damped now?", "sweep", (declined,), (), (), ()),
... ])
>>> counts.requests, counts.declined, counts.unanswered
(2, 1, 1)
>>> counts.attempts, counts.ends, counts.without_verdict, counts.never_submitted
(1, {'stopped': 1}, 1, 1)
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from probantia_admission.payload import (
    AdmissionStatus,
    Ceiling,
    DispositionKind,
    DomainAnswer,
    Ground,
    ModelAnswer,
    PendingReason,
    Verdict,
)

__all__ = [
    "AnswerEntry",
    "AttemptEntry",
    "Counts",
    "DecisionEntry",
    "DispositionEntry",
    "EvidenceEntry",
    "ExperimentAnswer",
    "ForecastEntry",
    "FrameCounts",
    "FrameEntry",
    "HypothesisAnswer",
    "HypothesisEntry",
    "JoinEntry",
    "Lineage",
    "ModelVersionAnswer",
    "OutcomeEntry",
    "ProposalEntry",
    "ReceiptEntry",
    "RecordEntry",
    "RequestEntry",
    "ReviewEntry",
    "ScoreEntry",
    "StandingEntry",
    "State",
    "SupportAnswer",
    "Unjoined",
    "VerdictEntry",
    "count",
]

type State = Literal["open", "framed", "frozen", "tested"]


@dataclass(frozen=True, slots=True)
class DispositionEntry:
    """A withdrawal, a restoration or a replacement, in the order of the times they state."""

    sha256: str
    disposition: DispositionKind
    reason_code: str
    effective_utc: str


@dataclass(frozen=True, slots=True)
class RecordEntry:
    """A freeze, an opening or a cost, named by its digest alone."""

    sha256: str
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class ReceiptEntry:
    """A decision on a submission; ``repairs`` names the refused receipts that it answers."""

    sha256: str
    admission_status: AdmissionStatus
    decided_utc: str
    ground: Ground | None
    pending_reason: PendingReason | None
    ceiling: Ceiling | None
    repairs: tuple[str, ...]
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class VerdictEntry:
    """The verdict of a domain in its own words."""

    sha256: str
    verdict: str
    scope: str
    authority: str
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class ScoreEntry:
    """An evaluation of an outcome, with the decisions on it."""

    sha256: str
    metric: str
    receipts: tuple[ReceiptEntry, ...]
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class OutcomeEntry:
    """An outcome of an attempt, with the outcomes from which it was derived.

    ``unavailable`` holds the stated reason when the outcome gives no value.
    """

    sha256: str
    unavailable: str | None
    derived_from: tuple[str, ...]
    scores: tuple[ScoreEntry, ...]
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class AttemptEntry:
    """One attempt with its end in the words of its domain, and all that became of it."""

    sha256: str
    attempt_id: str
    owner: str
    terminal_state: str
    verdicts: tuple[VerdictEntry, ...]
    outcomes: tuple[OutcomeEntry, ...]
    receipts: tuple[ReceiptEntry, ...]
    costs: tuple[RecordEntry, ...]
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class AnswerEntry:
    """The answer of a domain to a request."""

    sha256: str
    decision: DomainAnswer
    reason: str
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class RequestEntry:
    """A request to a domain, its answers and the attempts that followed it."""

    sha256: str
    question: str
    requested_adapter: str
    answers: tuple[AnswerEntry, ...]
    attempts: tuple[AttemptEntry, ...]
    costs: tuple[RecordEntry, ...]
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class Counts:
    """How often something was tried and what became of it, each record counted once.

    Attributes
    ----------
    requests : int
        All requests: the sum of the next five.
    accepted : int
        Requests with the one answer ``accepted``.
    declined : int
        Requests with the one answer ``declined``.
    deferred : int
        Requests with the one answer ``deferred``.
    answered_differently : int
        Requests with two or three different answers. An answer states no time, so nobody can say
        here which one is the last.
    unanswered : int
        Requests without an answer.
    attempts : int
        All attempts: the sum of ``ends``, of ``with_verdict`` and ``without_verdict``, and of
        ``submitted`` and ``never_submitted``.
    ends : dict[str, int]
        The attempts by the end that their domain states, in its words.
    with_verdict : int
        Attempts that at least one verdict is about.
    without_verdict : int
        Attempts that no verdict is about.
    submitted : int
        Attempts with a decision on them, or on a score of one of their outcomes.
    never_submitted : int
        Attempts without any such decision.
    outcomes : int
        All outcomes: ``available`` and the sum of ``unavailable``.
    available : int
        Outcomes that give a value.
    unavailable : dict[str, int]
        Outcomes that give none, by the stated reason.
    scores : int
        All evaluations of these outcomes.
    receipts : int
        All receipts: ``admitted``, the sums of ``refused`` and ``pending``, and
        ``not_submitted``.
    admitted : int
        Receipts that admit.
    refused : dict[str, int]
        Receipts that refuse, by their ground. A refusal that was repaired later still counts.
    pending : dict[str, int]
        Receipts that wait, by their reason.
    not_submitted : int
        Receipts that say that nothing was submitted.
    withdrawn : int
        Requests, attempts, verdicts, outcomes, evaluations and receipts among all of these that
        were withdrawn at least once. They stay in every other count, also after a restoration.
    """

    requests: int
    accepted: int
    declined: int
    deferred: int
    answered_differently: int
    unanswered: int
    attempts: int
    ends: dict[str, int]
    with_verdict: int
    without_verdict: int
    submitted: int
    never_submitted: int
    outcomes: int
    available: int
    unavailable: dict[str, int]
    scores: int
    receipts: int
    admitted: int
    refused: dict[str, int]
    pending: dict[str, int]
    not_submitted: int
    withdrawn: int


@dataclass(frozen=True, slots=True)
class ReviewEntry:
    """A review of a protocol; it judges the protocol and no result."""

    sha256: str
    verdict: Verdict
    points: tuple[str, ...]
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class ForecastEntry:
    """A frozen set of forecasts with the records that opened its outcomes, if any did."""

    sha256: str
    forecast_count: int
    openings: tuple[RecordEntry, ...]
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class FrameEntry:
    """A version of a protocol with everything that was done under it."""

    sha256: str
    version: str
    replaces: tuple[str, ...]
    replaced_by: tuple[str, ...]
    freezes: tuple[RecordEntry, ...]
    reviews: tuple[ReviewEntry, ...]
    forecasts: tuple[ForecastEntry, ...]
    requests: tuple[RequestEntry, ...]
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class HypothesisEntry:
    """A version of a hypothesis, how far it came, and the frames that test it."""

    sha256: str
    statement: str
    scope: str
    state: State
    replaces: tuple[str, ...]
    replaced_by: tuple[str, ...]
    frames: tuple[str, ...]
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class Lineage:
    """All versions of one hypothesis, all their frames, and the counts over all of them."""

    hypotheses: tuple[HypothesisEntry, ...]
    frames: tuple[FrameEntry, ...]
    counts: Counts


@dataclass(frozen=True, slots=True)
class Unjoined:
    """The records of the whole store that no other record connects to an experiment.

    They may belong to the asked hypothesis or not; the store does not say. A reader who counts has
    to look at them.

    Attributes
    ----------
    frames : tuple[str, ...]
        Frames that belong to no hypothesis, themselves or through another version. What was done
        under them is the answer to a question about the frame.
    attempts : tuple[str, ...]
        Attempts without a request.
    verdicts : tuple[str, ...]
        Verdicts about no attempt, or only about such attempts.
    outcomes : tuple[str, ...]
        Outcomes of no attempt, or only of such attempts.
    scores : tuple[str, ...]
        Evaluations of no outcome, or only of such outcomes.
    receipts : tuple[str, ...]
        Receipts about none of the attempts and evaluations that stand under a request.
    costs : tuple[str, ...]
        Costs of no request and of no attempt under one.
    dispositions : tuple[str, ...]
        Withdrawals, restorations and replacements that stand with no record in any answer.
    """

    frames: tuple[str, ...]
    attempts: tuple[str, ...]
    verdicts: tuple[str, ...]
    outcomes: tuple[str, ...]
    scores: tuple[str, ...]
    receipts: tuple[str, ...]
    costs: tuple[str, ...]
    dispositions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class HypothesisAnswer:
    """What became of a hypothesis."""

    asked: str
    lineage: Lineage
    unjoined: Unjoined


@dataclass(frozen=True, slots=True)
class FrameCounts:
    """One frame with everything that was done under it, the hypotheses it tests, and the counts."""

    frame: FrameEntry
    hypotheses: tuple[str, ...]
    counts: Counts


@dataclass(frozen=True, slots=True)
class ExperimentAnswer:
    """An experiment: what was done and how often, under each version of its frame and in all."""

    asked: str
    frames: tuple[FrameCounts, ...]
    counts: Counts
    unjoined: Unjoined


@dataclass(frozen=True, slots=True)
class StandingEntry:
    """A record of any kind, with what was said about its use."""

    sha256: str
    kind: str
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class JoinEntry:
    """One record that rests directly on another, with the kind of edge that says so."""

    record: str
    kind: str
    rests_on: str


@dataclass(frozen=True, slots=True)
class SupportAnswer:
    """What a record rests on and what rests on it, with the withdrawals among them.

    ``records`` holds the node that was asked about or, for the digest of a file, every node that
    states it. ``rests_on`` and ``supports`` reach as far as the records do and leave these out.
    """

    asked: str
    dispositions: tuple[DispositionEntry, ...]
    records: tuple[StandingEntry, ...]
    rests_on: tuple[StandingEntry, ...]
    supports: tuple[StandingEntry, ...]
    joins: tuple[JoinEntry, ...]


@dataclass(frozen=True, slots=True)
class DecisionEntry:
    """The answer of a domain to a proposed change of its model."""

    sha256: str
    decision: ModelAnswer
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class EvidenceEntry:
    """An admitted receipt behind a proposal, and the attempts and hypotheses that led to it."""

    receipt: ReceiptEntry
    attempts: tuple[str, ...]
    hypotheses: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ProposalEntry:
    """A proposed change of a model with the evidence it rests on and the answers to it."""

    sha256: str
    model: str
    model_version: str
    expected_effect: str
    replaces: tuple[str, ...]
    replaced_by: tuple[str, ...]
    decisions: tuple[DecisionEntry, ...]
    evidence: tuple[EvidenceEntry, ...]
    dispositions: tuple[DispositionEntry, ...]


@dataclass(frozen=True, slots=True)
class ModelVersionAnswer:
    """On what a version of a model rests, with the whole lineage of every hypothesis behind it."""

    model: str
    model_version: str
    proposals: tuple[ProposalEntry, ...]
    lineages: tuple[Lineage, ...]
    unjoined: Unjoined


type _Counted = (
    RequestEntry | AttemptEntry | VerdictEntry | OutcomeEntry | ScoreEntry | ReceiptEntry
)


def _once[E: _Counted](entries: Iterable[E]) -> list[E]:
    """Return each record once, however often it was reached."""
    return list({entry.sha256: entry for entry in entries}.values())


def _by(words: Iterable[str | None]) -> dict[str, int]:
    """Count words in the order of the alphabet, and leave out what states none."""
    return dict(sorted(Counter(word for word in words if word is not None).items()))


def _receipts(attempt: AttemptEntry) -> list[ReceiptEntry]:
    """Return the decisions on an attempt and on the scores of its outcomes."""
    scores = [score for outcome in attempt.outcomes for score in outcome.scores]
    return [*attempt.receipts, *(one for score in scores for one in score.receipts)]


def count(requests: Iterable[RequestEntry]) -> Counts:
    """Count the requests and all that is under them.

    Parameters
    ----------
    requests : Iterable[RequestEntry]
        The requests, in any order. A record that stands under several of them counts once.

    Returns
    -------
    Counts
        The counts, which add up as :class:`Counts` says.
    """
    asked = _once(requests)
    attempts = _once(attempt for request in asked for attempt in request.attempts)
    verdicts = _once(verdict for attempt in attempts for verdict in attempt.verdicts)
    outcomes = _once(outcome for attempt in attempts for outcome in attempt.outcomes)
    scores = _once(score for outcome in outcomes for score in outcome.scores)
    receipts = _once(receipt for attempt in attempts for receipt in _receipts(attempt))
    answers = [{answer.decision for answer in request.answers} for request in asked]
    decided = [
        any(one.admission_status != "not_submitted" for one in _receipts(attempt))
        for attempt in attempts
    ]
    everything: list[_Counted] = [*asked, *attempts, *verdicts, *outcomes, *scores, *receipts]
    statuses = [receipt.admission_status for receipt in receipts]
    return Counts(
        requests=len(asked),
        accepted=answers.count({"accepted"}),
        declined=answers.count({"declined"}),
        deferred=answers.count({"deferred"}),
        answered_differently=sum(len(words) > 1 for words in answers),
        unanswered=answers.count(set()),
        attempts=len(attempts),
        ends=_by(attempt.terminal_state for attempt in attempts),
        with_verdict=sum(bool(attempt.verdicts) for attempt in attempts),
        without_verdict=sum(not attempt.verdicts for attempt in attempts),
        submitted=decided.count(True),
        never_submitted=decided.count(False),
        outcomes=len(outcomes),
        available=sum(outcome.unavailable is None for outcome in outcomes),
        unavailable=_by(outcome.unavailable for outcome in outcomes),
        scores=len(scores),
        receipts=len(receipts),
        admitted=statuses.count("admitted"),
        refused=_by(receipt.ground for receipt in receipts),
        pending=_by(receipt.pending_reason for receipt in receipts),
        not_submitted=statuses.count("not_submitted"),
        withdrawn=sum(
            any(one.disposition == "withdrawn" for one in entry.dispositions)
            for entry in everything
        ),
    )
