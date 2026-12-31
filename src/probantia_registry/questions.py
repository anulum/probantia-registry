# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — questions about a hypothesis, an experiment and a model
"""Ask the sound records of a store what became of a hypothesis, an experiment or a model.

A hypothesis, a frame and a proposal are asked about with all their versions, because an attempt
under an older version is an attempt all the same. An answer hides nothing: a failure, a refusal, a
verdict against the hypothesis and a withdrawn record stand in it like everything else, and what no
record connects to an experiment is listed beside it.

Examples
--------
>>> from probantia_admission.payload import Hypothesis
>>> from probantia_admission.record import ArtifactIdentity, Node, record_sha256
>>> identity = ArtifactIdentity("example-producer", "1.0.0", "0" * 40, "role-a1")
>>> node = Node(identity, Hypothesis("The mode is damped.", "One model.", "A review."))
>>> questions = Questions(Records({record_sha256(node): node}, {}))
>>> answer = questions.hypothesis(record_sha256(node))
>>> [(one.statement, one.state) for one in answer.lineage.hypotheses]
[('The mode is damped.', 'open')]
>>> answer.lineage.counts.attempts
0
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Set
from dataclasses import fields, is_dataclass
from typing import Literal, cast, get_args

from probantia_admission.payload import (
    AdmissionReceipt,
    AttemptRef,
    CostRecord,
    Decision,
    Disposition,
    DomainDecision,
    EvaluationRef,
    Forecast,
    FrameReview,
    FreezeRecord,
    Hypothesis,
    ModelUpdateProposal,
    NodePayload,
    OpeningRecord,
    OutcomeRef,
    ProtocolFrame,
    Request,
    VerdictRef,
)

from probantia_registry._links import DECIDING, UNSUBMITTED, Links, stating
from probantia_registry.answers import (
    AnswerEntry,
    AttemptEntry,
    DecisionEntry,
    DispositionEntry,
    EvidenceEntry,
    ExperimentAnswer,
    ForecastEntry,
    FrameCounts,
    FrameEntry,
    HypothesisAnswer,
    HypothesisEntry,
    JoinEntry,
    Lineage,
    ModelVersionAnswer,
    OutcomeEntry,
    ProposalEntry,
    ReceiptEntry,
    RecordEntry,
    RequestEntry,
    ReviewEntry,
    ScoreEntry,
    StandingEntry,
    State,
    SupportAnswer,
    Unjoined,
    VerdictEntry,
    count,
)
from probantia_registry.records import Records

__all__ = ["QuestionError", "Questions"]

type QuestionCode = Literal["unknown_record", "other_node_kind", "unknown_model"]

#: How far a hypothesis can come, from the first step to the last.
STATES: tuple[State, ...] = get_args(State.__value__)


class QuestionError(ValueError):
    """The store holds nothing that the question is about.

    Parameters
    ----------
    code : QuestionCode
        ``unknown_record`` for a digest of no node, ``other_node_kind`` for a node of another
        kind, and ``unknown_model`` when no proposal names the model and its version.
    """

    def __init__(self, code: QuestionCode) -> None:
        super().__init__(code)
        self.code: QuestionCode = code


def _shown(entries: Iterable[object]) -> Iterator[str]:
    """Yield the digest of every entry, of the entries inside it, and so on."""
    for entry in entries:
        if is_dataclass(entry):
            for field in fields(entry):
                value = getattr(entry, field.name)
                if field.name == "sha256":
                    yield value
                elif isinstance(value, tuple):
                    yield from _shown(cast("tuple[object, ...]", value))


class Questions:
    """The questions that can be asked about the records of one store.

    Parameters
    ----------
    records : Records
        The records of a sound store, from :func:`probantia_registry.records.read_records`.
    """

    def __init__(self, records: Records) -> None:
        self._nodes = records.nodes
        self._links = Links(records.nodes, records.edges.values())

    def _all[P](self, kind: type[P], among: Iterable[str]) -> Iterator[tuple[str, P]]:
        """Yield those of the given nodes whose payload is of one class, with the payload."""
        for sha256 in among:
            payload = self._nodes[sha256].payload
            if isinstance(payload, kind):
                yield sha256, payload

    def _asked(self, sha256: str, kind: type[Hypothesis | ProtocolFrame]) -> None:
        """Refuse a question about a node that is not there or of another kind."""
        if sha256 not in self._nodes:
            raise QuestionError("unknown_record")
        if not isinstance(self._nodes[sha256].payload, kind):
            raise QuestionError("other_node_kind")

    def _replaces(self, sha256: str) -> tuple[str, ...]:
        return self._links.targets(sha256, "supersedes")

    def _replaced_by(self, sha256: str) -> tuple[str, ...]:
        return self._links.sources(sha256, "supersedes")

    def _said(self, dispositions: Iterable[str]) -> tuple[DispositionEntry, ...]:
        found = [
            DispositionEntry(one, said.disposition, said.reason_code, said.effective_utc)
            for one, said in self._all(Disposition, dispositions)
        ]
        return tuple(sorted(found, key=lambda one: (one.effective_utc, one.sha256)))

    def _dispositions(self, sha256: str) -> tuple[DispositionEntry, ...]:
        return self._said(self._links.sources(sha256, "disposes"))

    def _named(self, kind: type[NodePayload], joined: Iterable[str]) -> tuple[RecordEntry, ...]:
        """Return records of one class by their digests, with what was said about their use."""
        return tuple(
            RecordEntry(sha256, self._dispositions(sha256)) for sha256, _ in self._all(kind, joined)
        )

    def _costs(self, sha256: str) -> tuple[RecordEntry, ...]:
        return self._named(CostRecord, self._links.sources(sha256, "costs"))

    def _receipt(self, sha256: str, receipt: AdmissionReceipt) -> ReceiptEntry:
        return ReceiptEntry(
            sha256,
            receipt.admission_status,
            receipt.decided_utc,
            receipt.ground,
            receipt.pending_reason,
            receipt.ceiling,
            self._links.targets(sha256, "repairs"),
            self._dispositions(sha256),
        )

    def _receipts(self, sha256: str) -> tuple[ReceiptEntry, ...]:
        """Return the decisions on a record, the oldest first."""
        joined = self._links.sources(sha256, *DECIDING, UNSUBMITTED)
        found = [self._receipt(one, said) for one, said in self._all(AdmissionReceipt, joined)]
        return tuple(sorted(found, key=lambda one: (one.decided_utc, one.sha256)))

    def _outcomes(self, attempt: str) -> Iterator[OutcomeEntry]:
        for sha256, outcome in self._all(OutcomeRef, self._links.targets(attempt, "produces")):
            scores = [
                ScoreEntry(one, score.metric, self._receipts(one), self._dispositions(one))
                for one, score in self._all(EvaluationRef, self._links.sources(sha256, "evaluates"))
            ]
            missing = outcome.unavailability
            reason = None if missing is None else missing.reason_code
            sources = self._links.targets(sha256, "derives")
            yield OutcomeEntry(sha256, reason, sources, tuple(scores), self._dispositions(sha256))

    def _attempts(self, request: str) -> Iterator[AttemptEntry]:
        for sha256, attempt in self._all(AttemptRef, self._links.sources(request, "attempts")):
            verdicts = [
                VerdictEntry(one, said.verdict, said.scope, said.authority, self._dispositions(one))
                for one, said in self._all(VerdictRef, self._links.sources(sha256, "judges"))
            ]
            yield AttemptEntry(
                sha256,
                attempt.attempt_id,
                attempt.record.owner,
                attempt.terminal_state,
                tuple(verdicts),
                tuple(self._outcomes(sha256)),
                self._receipts(sha256),
                self._costs(sha256),
                self._dispositions(sha256),
            )

    def _requests(self, frame: str) -> Iterator[RequestEntry]:
        for sha256, request in self._all(Request, self._links.sources(frame, "requests")):
            answers = [
                AnswerEntry(one, said.decision, said.reason, self._dispositions(one))
                for one, said in self._all(DomainDecision, self._links.sources(sha256, "decides"))
            ]
            yield RequestEntry(
                sha256,
                request.question,
                request.requested_adapter,
                tuple(answers),
                tuple(self._attempts(sha256)),
                self._costs(sha256),
                self._dispositions(sha256),
            )

    def _reviews(self, frame: str) -> Iterator[ReviewEntry]:
        for sha256, review in self._all(FrameReview, self._links.sources(frame, "reviews")):
            yield ReviewEntry(sha256, review.verdict, review.points, self._dispositions(sha256))

    def _forecasts(self, frame: str) -> Iterator[ForecastEntry]:
        for sha256, forecast in self._all(Forecast, self._links.sources(frame, "forecasts")):
            openings = self._named(OpeningRecord, self._links.sources(sha256, "opens"))
            number = forecast.forecast_count
            yield ForecastEntry(sha256, number, openings, self._dispositions(sha256))

    def _frames(self, frames: Iterable[str]) -> tuple[FrameEntry, ...]:
        return tuple(
            FrameEntry(
                sha256,
                frame.version,
                self._replaces(sha256),
                self._replaced_by(sha256),
                self._named(FreezeRecord, self._links.sources(sha256, "freezes")),
                tuple(self._reviews(sha256)),
                tuple(self._forecasts(sha256)),
                tuple(self._requests(sha256)),
                self._dispositions(sha256),
            )
            for sha256, frame in self._all(ProtocolFrame, frames)
        )

    def _framed(self, hypotheses: Iterable[str]) -> tuple[str, ...]:
        """Return the frames of the hypotheses in all their versions."""
        frames = {frame for one in hypotheses for frame in self._links.targets(one, "frames")}
        return self._links.versions(frames)

    def _state(self, hypothesis: str) -> State:
        """Say how far a hypothesis came with the frames that nothing has replaced."""

        def reached(frame: str) -> int:
            attempts = (
                attempt
                for request in self._links.sources(frame, "requests")
                for attempt in self._links.sources(request, "attempts")
            )
            if any(self._links.sources(attempt, "judges") for attempt in attempts):
                return STATES.index("tested")
            return STATES.index("frozen" if self._links.sources(frame, "freezes") else "framed")

        current = (one for one in self._framed([hypothesis]) if not self._replaced_by(one))
        return STATES[max(map(reached, current), default=0)]

    def _hypotheses(self, hypotheses: Iterable[str]) -> tuple[HypothesisEntry, ...]:
        return tuple(
            HypothesisEntry(
                sha256,
                hypothesis.statement,
                hypothesis.scope,
                self._state(sha256),
                self._replaces(sha256),
                self._replaced_by(sha256),
                self._links.targets(sha256, "frames"),
                self._dispositions(sha256),
            )
            for sha256, hypothesis in self._all(Hypothesis, hypotheses)
        )

    def _lineage(self, hypotheses: tuple[str, ...]) -> Lineage:
        """Return the whole lineage of hypotheses that are the versions of one."""
        frames = self._frames(self._framed(hypotheses))
        counts = count(request for frame in frames for request in frame.requests)
        return Lineage(self._hypotheses(hypotheses), frames, counts)

    def unjoined(self) -> Unjoined:
        """Return the records of the whole store that nothing connects to an experiment.

        Returns
        -------
        Unjoined
            Their digests by kind, each in the order of the digests.
        """
        nodes = sorted(self._nodes)
        framed = set(self._framed(sha256 for sha256, _ in self._all(Hypothesis, nodes)))
        tried = set(_shown(self._frames(nodes)))
        shown = tried.union(_shown(self._hypotheses(nodes)), _shown(self._proposals(nodes)))

        def missing(kind: type[NodePayload], among: Set[str]) -> tuple[str, ...]:
            return tuple(sha256 for sha256, _ in self._all(kind, nodes) if sha256 not in among)

        return Unjoined(
            frames=missing(ProtocolFrame, framed),
            attempts=missing(AttemptRef, tried),
            verdicts=missing(VerdictRef, tried),
            outcomes=missing(OutcomeRef, tried),
            scores=missing(EvaluationRef, tried),
            receipts=missing(AdmissionReceipt, tried),
            costs=missing(CostRecord, tried),
            dispositions=missing(Disposition, shown),
        )

    def hypothesis(self, sha256: str) -> HypothesisAnswer:
        """Say what became of a hypothesis, in all its versions.

        Parameters
        ----------
        sha256 : str
            The digest of any version of the hypothesis.

        Returns
        -------
        HypothesisAnswer
            Every version with its frames, every request and attempt under them, the counts, and
            the records that nothing connects to an experiment.

        Notes
        -----
        A digest that is no hypothesis of the store raises :class:`QuestionError`.
        """
        self._asked(sha256, Hypothesis)
        return HypothesisAnswer(
            sha256, self._lineage(self._links.versions([sha256])), self.unjoined()
        )

    def experiment(self, sha256: str) -> ExperimentAnswer:
        """Say what was tried under a frame and count it, for each of its versions and for all.

        Parameters
        ----------
        sha256 : str
            The digest of any version of the frame.

        Returns
        -------
        ExperimentAnswer
            Every version with what was done under it, the counts, and the records that nothing
            connects to an experiment.

        Notes
        -----
        A digest that is no frame of the store raises :class:`QuestionError`.
        """
        self._asked(sha256, ProtocolFrame)
        frames = self._frames(self._links.versions([sha256]))
        return ExperimentAnswer(
            sha256,
            tuple(
                FrameCounts(
                    frame, self._links.sources(frame.sha256, "frames"), count(frame.requests)
                )
                for frame in frames
            ),
            count(request for frame in frames for request in frame.requests),
            self.unjoined(),
        )

    def _standing(self, among: Iterable[str]) -> tuple[StandingEntry, ...]:
        """Return records of any kind, with what was said about their use."""
        return tuple(
            StandingEntry(one, self._nodes[one].payload.kind, self._dispositions(one))
            for one in among
        )

    def support(self, sha256: str) -> SupportAnswer:
        """Say on what a record rests and what rests on it, however far.

        Parameters
        ----------
        sha256 : str
            The digest of a node of any kind, or of anything else that a node states, such as the
            file of a plan or the received form of a result.

        Returns
        -------
        SupportAnswer
            The records on both sides, each with every withdrawal, restoration and replacement
            that was recorded for it, and the joins between them.

        Raises
        ------
        QuestionError
            ``unknown_record`` when no node has the digest and none states it.
        """
        known = sha256 in self._nodes
        asked = (sha256,) if known else stating(self._nodes, sha256)
        if not asked:
            raise QuestionError("unknown_record")
        about = (
            one
            for one, said in self._all(Disposition, self._nodes)
            if said.target_artifact_sha256 == sha256
        )
        below, above = self._links.below(asked), self._links.above(asked)
        shown = {*below, *above}
        return SupportAnswer(
            sha256,
            self._dispositions(sha256) if known else self._said(about),
            self._standing(asked),
            self._standing(one for one in below if one not in asked),
            self._standing(one for one in above if one not in asked),
            tuple(
                JoinEntry(one, kind, lower)
                for one in sorted(shown)
                for kind, lower in self._links.rests(one)
                if lower in shown
            ),
        )

    def _behind(self, receipt: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """Return the attempts that a receipt is about, and the hypotheses that they test.

        A score of a derived outcome rests also on the attempts that gave the outcomes behind it.
        """
        links = self._links
        decided = links.targets(receipt, *DECIDING)
        outcomes = links.origins(
            one for score in decided for one in links.targets(score, "evaluates")
        )
        attempts = {
            *decided,
            *(one for outcome in outcomes for one in links.sources(outcome, "produces")),
        }
        frames = {
            frame
            for attempt in attempts
            for request in links.targets(attempt, "attempts")
            for frame in links.targets(request, "requests")
        }
        hypotheses = {
            one for frame in links.versions(frames) for one in links.sources(frame, "frames")
        }
        return (
            tuple(sha256 for sha256, _ in self._all(AttemptRef, sorted(attempts))),
            tuple(sorted(hypotheses)),
        )

    def _evidence(self, proposal: ModelUpdateProposal) -> Iterator[EvidenceEntry]:
        receipts = proposal.admitted_receipt_sha256s
        for sha256, receipt in self._all(AdmissionReceipt, receipts):
            yield EvidenceEntry(self._receipt(sha256, receipt), *self._behind(sha256))

    def _proposals(self, proposals: Iterable[str]) -> tuple[ProposalEntry, ...]:
        return tuple(
            ProposalEntry(
                sha256,
                one.model,
                one.model_version,
                one.expected_effect,
                self._replaces(sha256),
                self._replaced_by(sha256),
                tuple(
                    DecisionEntry(answer, said.decision, self._dispositions(answer))
                    for answer, said in self._all(Decision, self._links.sources(sha256, "decides"))
                ),
                tuple(self._evidence(one)),
                self._dispositions(sha256),
            )
            for sha256, one in self._all(ModelUpdateProposal, proposals)
        )

    def model(self, model: str, model_version: str) -> ModelVersionAnswer:
        """Say on what a version of a model rests.

        Parameters
        ----------
        model : str
            The name of the model, exactly as the proposals write it.
        model_version : str
            Its version, exactly as the proposals write it.

        Returns
        -------
        ModelVersionAnswer
            Every proposal for the version, with its other versions, its evidence and the answers
            to it; the whole lineage of each hypothesis behind the evidence, failures included; and
            the records that nothing connects to an experiment.

        Raises
        ------
        QuestionError
            When no proposal names the model and the version.
        """
        named = [
            sha256
            for sha256, one in self._all(ModelUpdateProposal, self._nodes)
            if (one.model, one.model_version) == (model, model_version)
        ]
        if not named:
            raise QuestionError("unknown_model")
        proposals = self._proposals(self._links.versions(named))
        lineages = {
            self._links.versions([hypothesis])
            for proposal in proposals
            for evidence in proposal.evidence
            for hypothesis in evidence.hypotheses
        }
        return ModelVersionAnswer(
            model,
            model_version,
            proposals,
            tuple(self._lineage(versions) for versions in sorted(lineages)),
            self.unjoined(),
        )
