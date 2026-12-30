# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — one invented campaign with every kind of end
"""State one invented campaign in which most things go wrong, and keep every record under a name.

Two versions of a hypothesis are tested under two versions of a frame. One attempt is supported,
one is refuted, one stays undecided, one fails and one was never submitted. One score rests on an
outcome that was derived from another. Beside them lie records that nothing connects to the
campaign.
"""

from __future__ import annotations

from dataclasses import replace

from probantia_admission.payload import (
    AttemptRef,
    BasisStatement,
    CostRecord,
    Decision,
    Disposition,
    DispositionKind,
    DomainAnswer,
    DomainDecision,
    EvaluationRef,
    Forecast,
    FrameReview,
    FreezeRecord,
    FrozenItem,
    Hypothesis,
    ModelUpdateProposal,
    OpeningRecord,
    OutcomeRef,
    OwnCost,
    ProtocolFrame,
    ReplayCapsule,
    Request,
    RoleAssignment,
    StatementRef,
    Unavailability,
    VerdictRef,
)

from study_records import ANCHOR, COORDINATE, Study, digest, domain_record, receipt

ROLES = RoleAssignment("role-au1", "role-ex1", "role-cu1", "role-ev1")
CAPSULE = ReplayCapsule("wheelhouse", digest("wheels"), 315532800, "1.0.0")
SAID = BasisStatement(
    "damping_ratio", COORDINATE, "historical_as_reported", "As the domain says.", None, ()
)


def idea(made: Study, name: str, replaces: str | None = None) -> None:
    """Add a version of a hypothesis."""
    made.add(name, Hypothesis(f"The mode is damped: {name}.", "One model.", "A review."))
    if replaces is not None:
        made.join("supersedes", name, replaces)


def frame(made: Study, name: str, *ideas: str, replaces: str | None = None) -> None:
    """Add a version of a frame that tests the ideas."""
    choices = digest(f"{name} choices")
    made.add(name, ProtocolFrame(name, digest(f"{name} text"), choices, (), CAPSULE))
    for one in ideas:
        made.join("frames", one, name)
    if replaces is not None:
        made.join("supersedes", name, replaces)


def freeze(made: Study, name: str, frozen: str) -> None:
    """Freeze a frame, and write no edge about it."""
    items = (FrozenItem("plan", digest(f"{name} plan")),)
    word = digest("owner word")
    made.add(name, FreezeRecord(made.sha(frozen), None, items, word, ROLES))


def plan(made: Study, name: str, under: str) -> None:
    """Add a review and a set of forecasts of a frame with their opening, and write no edge."""
    frame_sha256 = made.sha(under)
    points = ("The interval is not named.",)
    made.add(f"{name} review", FrameReview(frame_sha256, "CHANGES_REQUESTED", points, "role-re1"))
    forecast = made.add(name, Forecast(frame_sha256, 12, digest(f"{name} set"), "role-au1"))
    opened = (domain_record("opened outcome").canonical_sha256,)
    made.add(f"{name} opening", OpeningRecord(forecast, opened, "role-cu1", ANCHOR))


def cost(made: Study, name: str, of: str | None = None) -> None:
    """Add what a request or an attempt cost."""
    made.add(name, CostRecord(None, (OwnCost(name, "12.5", "h"),)))
    if of is not None:
        made.join("costs", name, of)


def request(made: Study, name: str, under: str, *answers: DomainAnswer) -> None:
    """Add a request under a frame with the answers of the domain, and write no edge about them."""
    sha256 = made.add(name, Request(made.sha(under), f"Is it damped: {name}?", "sweep", "a ratio"))
    for answer in answers:
        decided = DomainDecision(sha256, answer, f"It is {answer}.", "role-ow1")
        made.add(f"{name} {answer}", decided)


def attempt(made: Study, name: str, *requests: str, end: str = "completed") -> None:
    """Add an attempt that followed the requests."""
    record = domain_record(name)
    made.add(name, AttemptRef(record, f"run {name}", end, (), digest(f"{name} day"), None))
    for one in requests:
        made.join("attempts", name, one)


def verdict(made: Study, name: str, word: str, *about: str) -> None:
    """Add the verdict of the domain about the attempts."""
    made.add(name, VerdictRef(domain_record(name), "/verdict", word, "One day.", "the board"))
    for one in about:
        made.join("judges", name, one)


def outcome(made: Study, name: str, of: str, missing: str | None = None) -> None:
    """Add an outcome of an attempt, or the reason why there is none."""
    absent = None if missing is None else Unavailability(missing, None)
    rights = digest("rights statement")
    record = domain_record(name)
    basis = (SAID if missing is None else replace(SAID, basis="blocked_missing_source"),)
    made.add(name, OutcomeRef(record, "alpha-domain", rights, None, absent, None, basis))
    made.join("produces", of, name)


def derive(made: Study, name: str, of: str, *sources: str) -> None:
    """Add an outcome of an attempt that was computed from others, and write no edge to those."""
    cited = tuple(StatementRef(made.sha(one), SAID.predicate, COORDINATE) for one in sources)
    basis = replace(SAID, basis="blocked_missing_source", derived_from=cited)
    rights = digest("rights statement")
    record = domain_record(name)
    made.add(name, OutcomeRef(record, "alpha-domain", rights, None, None, None, (basis,)))
    made.join("produces", of, name)


def score(made: Study, name: str, *of: str) -> None:
    """Add an evaluation of the outcomes."""
    made.add(name, EvaluationRef(digest("scorer"), name, digest(f"{name} result"), "role-ev1"))
    for one in of:
        made.join("evaluates", name, one)


def decide(
    made: Study, name: str, status: str, on: str, *, at: str = "09", repairs: str | None = None
) -> None:
    """Add a receipt about an attempt or a score, decided at an hour of the day."""
    about = made.nodes[on].payload
    meant = (
        about.record.full_byte_sha256 if isinstance(about, AttemptRef) else digest(f"{on} result")
    )
    said = replace(receipt(status, meant), decided_utc=f"2026-12-27T{at}:00:00Z")
    if status != "not_submitted":
        said = replace(said, submission_sha256=digest(f"{name} submission"))
    made.add(name, said)
    kind = {"admitted": "admits", "refused": "refuses", "pending": "holds"}.get(status)
    if kind is not None:
        made.join(kind, name, on)
    if repairs is not None:
        made.join("repairs", name, repairs)


def propose(made: Study, name: str, version: str, *receipts: str) -> None:
    """Add a proposal for a version of the model that rests on the receipts."""
    evidence = tuple(sorted(made.sha(one) for one in receipts))
    effect = "The error falls."
    made.add(name, ModelUpdateProposal("surrogate", version, evidence, effect, "None."))


def dispose(made: Study, name: str, target: str, kind: DispositionKind, at: str) -> None:
    """Add the withdrawal or the restoration of an artefact, and write no edge about it."""
    when = f"2026-12-27T{at}:00:00Z"
    made.add(name, Disposition(target, kind, name.replace(" ", "_"), when, "approval 12", None))


def campaign() -> Study:
    """Return the whole campaign with the records beside it."""
    made = Study()
    idea(made, "first idea")
    idea(made, "second idea", replaces="first idea")
    frame(made, "first frame", "first idea")
    freeze(made, "first freeze", "first frame")
    frame(made, "second frame", replaces="first frame")
    plan(made, "forecasts", "first frame")
    request(made, "sweep", "first frame", "accepted")
    request(made, "refused beam", "first frame", "declined")
    request(made, "late sweep", "second frame", "deferred", "accepted")
    request(made, "silent sweep", "second frame")
    attempt(made, "supported", "sweep")
    verdict(made, "for it", "SUPPORTED", "supported")
    outcome(made, "supported outcome", "supported")
    decide(made, "admission", "admitted", "supported")
    attempt(made, "refuted", "sweep", "late sweep")
    verdict(made, "against it", "REFUTED", "refuted")
    outcome(made, "refuted outcome", "refuted")
    derive(made, "refuted mean", "refuted", "refuted outcome")
    score(made, "refuted score", "refuted mean")
    cost(made, "sweep hours", "sweep")
    cost(made, "refuted hours", "refuted")
    decide(made, "refusal", "refused", "refuted score", at="10")
    decide(made, "repair", "admitted", "refuted score", at="11", repairs="refusal")
    attempt(made, "undecided", "late sweep")
    verdict(made, "neither", "INCONCLUSIVE", "undecided")
    outcome(made, "undecided outcome", "undecided", missing="not_released")
    decide(made, "waiting", "pending", "undecided")
    attempt(made, "failed", "late sweep", end="aborted")
    attempt(made, "unsubmitted", "silent sweep")
    outcome(made, "unsubmitted outcome", "unsubmitted")
    decide(made, "nothing submitted", "not_submitted", "unsubmitted")
    dispose(made, "restoration", made.sha("against it"), "restored", "15")
    dispose(made, "withdrawal", domain_record("against it").canonical_sha256, "withdrawn", "14")
    beside(made)
    model(made)
    return made


def beside(made: Study) -> None:
    """Add what no record connects to the campaign."""
    frame(made, "foreign frame")
    request(made, "foreign request", "foreign frame")
    attempt(made, "foreign attempt", "foreign request")
    attempt(made, "loose attempt")
    verdict(made, "loose verdict", "REFUTED")
    verdict(made, "loose attempt verdict", "REFUTED", "loose attempt")
    outcome(made, "loose attempt outcome", "loose attempt")
    derive(made, "loose mean", "loose attempt", "loose attempt outcome")
    score(made, "loose score", "loose mean")
    cost(made, "loose hours")
    cost(made, "loose attempt hours", "loose attempt")
    made.add("loose receipt", receipt("not_submitted", digest("something else")))
    dispose(made, "loose withdrawal", digest("first freeze plan"), "withdrawn", "16")
    dispose(made, "loose attempt withdrawal", made.sha("loose attempt"), "withdrawn", "17")
    dispose(made, "freeze withdrawal", made.sha("first freeze"), "withdrawn", "18")
    dispose(made, "answer withdrawal", made.sha("refused beam declined"), "withdrawn", "19")


def model(made: Study) -> None:
    """Add two proposals for two versions of a model with the answer to the first."""
    propose(made, "proposal", "0.3.0", "admission", "repair")
    propose(made, "later proposal", "0.3.1", "repair")
    made.join("supersedes", "later proposal", "proposal")
    made.add("rejection", Decision(made.sha("proposal"), "rejected", "role-ow1"))
    dispose(made, "rejection withdrawal", made.sha("rejection"), "withdrawn", "20")
