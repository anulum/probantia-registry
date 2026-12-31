# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — which records belong together
"""Join the records of a store by what they state themselves and by the edges between them.

A request names its frame, a freeze its frame and a derived outcome its source, whether or not
somebody also wrote the matching edge. Both ways are read, so that a missing edge hides no record.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping

from probantia_admission.payload import (
    AdmissionReceipt,
    Decision,
    Disposition,
    DomainDecision,
    DomainRecord,
    EvaluationRef,
    Forecast,
    FrameReview,
    FreezeRecord,
    ModelUpdateProposal,
    NodePayload,
    OpeningRecord,
    OutcomeRef,
    ReplicationBundle,
    Request,
    RightsGrant,
)
from probantia_admission.record import Edge, Node

from probantia_registry._graph_rules import parts

#: The edges from a receipt to what it decides on.
DECIDING = ("admits", "holds", "refuses")
#: The join of a receipt that says that nothing was submitted; no edge states it.
UNSUBMITTED = "not_submitted"
#: The edges whose source rests on their target.
RESTING = (
    "admits",
    "attempts",
    "bundles",
    "chains",
    "decides",
    "derives",
    "evaluates",
    "forecasts",
    "freezes",
    "holds",
    "judges",
    "opened_in",
    "opens",
    "proposes",
    "references",
    "refuses",
    "requests",
)
#: The edges whose target rests on their source. Every other kind states something about a record,
#: or joins two versions of one, and carries nothing.
CARRYING = ("frames", "produces")
#: The edge from each record that belongs to one frame.
_FRAMED: dict[type[NodePayload], str] = {
    Forecast: "forecasts",
    FrameReview: "reviews",
    FreezeRecord: "freezes",
    Request: "requests",
}


def _behind(outcome: OutcomeRef) -> Iterator[tuple[str, str]]:
    """Yield the opening of an outcome and the outcomes from which it was derived."""
    if outcome.opening_record_sha256 is not None:
        yield "opened_in", outcome.opening_record_sha256
    for said in outcome.observation_basis:
        yield from (("derives", cited.outcome_sha256) for cited in said.derived_from)


def _stated(payload: NodePayload) -> Iterator[tuple[str, str]]:
    """Yield the records to which a payload says that it belongs, each with the kind of edge."""
    match payload:
        case Forecast() | FrameReview() | FreezeRecord() | Request():
            yield _FRAMED[type(payload)], payload.frame_sha256
            if isinstance(payload, FreezeRecord) and payload.previous_freeze_sha256 is not None:
                yield "chains", payload.previous_freeze_sha256
        case OpeningRecord():
            yield "opens", payload.forecast_sha256
        case DomainDecision():
            yield "decides", payload.request_sha256
        case Decision():
            yield "decides", payload.proposal_sha256
        case ModelUpdateProposal():
            yield from (("proposes", one) for one in payload.admitted_receipt_sha256s)
        case ReplicationBundle():
            yield from (("bundles", one) for one in payload.member_sha256s)
        case OutcomeRef():
            yield from _behind(payload)
        case _:
            return


def _names(sha256: str, payload: NodePayload) -> set[str]:
    """Return every digest by which a record can be meant: its own and those of its bytes."""
    names = {sha256}
    record = getattr(payload, "record", None)
    if isinstance(record, DomainRecord):
        names |= {record.canonical_sha256, record.full_byte_sha256}
    if isinstance(payload, EvaluationRef):
        names.add(payload.result_sha256)
    return names


def _meant(payload: NodePayload) -> tuple[str, Iterable[str]] | None:
    """Return the digests that a payload means by name only, with the kind of the join."""
    if isinstance(payload, Disposition):
        return "disposes", (payload.target_artifact_sha256,)
    if isinstance(payload, AdmissionReceipt) and payload.admission_status == "not_submitted":
        attested = (one.sha256 for one in payload.attested_digests)
        return UNSUBMITTED, (*payload.verified_digests, *attested)
    return None


def _reached(given: Iterable[str], step: Callable[[str], Iterable[str]]) -> tuple[str, ...]:
    """Return the given records and all that repeated steps lead to, in the order of digests."""
    found = set(given)
    left = list(found)
    while left:
        new = set(step(left.pop())) - found
        found |= new
        left += new
    return tuple(sorted(found))


class Links:
    """The joins between the records of one store, in both directions.

    Parameters
    ----------
    nodes : Mapping[str, Node]
        Every node by its digest.
    edges : Iterable[Edge]
        Every edge between them.
    """

    def __init__(self, nodes: Mapping[str, Node], edges: Iterable[Edge]) -> None:
        self._from: defaultdict[tuple[str, str], set[str]] = defaultdict(set)
        self._to: defaultdict[tuple[str, str], set[str]] = defaultdict(set)
        known: defaultdict[str, set[str]] = defaultdict(set)
        for edge in edges:
            self._join(edge.edge_kind, edge.from_sha256, edge.to_sha256)
        for sha256, node in nodes.items():
            for kind, target in _stated(node.payload):
                self._join(kind, sha256, target)
            for name in _names(sha256, node.payload):
                known[name].add(sha256)
        for sha256, node in nodes.items():
            meant = _meant(node.payload)
            if meant is not None:
                kind, names = meant
                for name in names:
                    for target in known.get(name, ()):
                        self._join(kind, sha256, target)

    def _join(self, kind: str, source: str, target: str) -> None:
        self._from[kind, target].add(source)
        self._to[kind, source].add(target)

    def sources(self, sha256: str, *kinds: str) -> tuple[str, ...]:
        """Return the records joined to one record by the kinds, in the order of their digests."""
        return tuple(sorted({one for kind in kinds for one in self._from.get((kind, sha256), ())}))

    def targets(self, sha256: str, *kinds: str) -> tuple[str, ...]:
        """Return the records to which one record is joined by the kinds, in the same order."""
        return tuple(sorted({one for kind in kinds for one in self._to.get((kind, sha256), ())}))

    def versions(self, given: Iterable[str]) -> tuple[str, ...]:
        """Return the given records with all that they replaced and all that replaced them."""
        return _reached(
            given,
            lambda one: (*self.sources(one, "supersedes"), *self.targets(one, "supersedes")),
        )

    def rests(self, sha256: str) -> tuple[tuple[str, str], ...]:
        """Return the records on which one record rests directly, each with the kind of the join."""
        return tuple(
            (kind, one)
            for kinds, joined in ((RESTING, self.targets), (CARRYING, self.sources))
            for kind in kinds
            for one in joined(sha256, kind)
        )

    def below(self, given: Iterable[str]) -> tuple[str, ...]:
        """Return the given records with all on which they rest, however far."""
        return _reached(given, lambda one: (lower for _, lower in self.rests(one)))

    def above(self, given: Iterable[str]) -> tuple[str, ...]:
        """Return the given records with all that rest on them, however far."""
        return _reached(
            given, lambda one: (*self.sources(one, *RESTING), *self.targets(one, *CARRYING))
        )

    def origins(self, outcomes: Iterable[str]) -> tuple[str, ...]:
        """Return the given outcomes with all from which they were derived, however far."""
        return _reached(outcomes, lambda one: self.targets(one, "derives"))


def stating(nodes: Mapping[str, Node], sha256: str) -> tuple[str, ...]:
    """Return the nodes that state a digest anywhere, but for grants and dispositions about it."""
    return tuple(
        name
        for name, node in sorted(nodes.items())
        if not isinstance(node.payload, RightsGrant | Disposition)
        and any(part == sha256 for part in parts(node.payload))
    )
