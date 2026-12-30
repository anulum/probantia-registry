# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — rules between the records of a store
"""Hold the records of one store against each other: endpoints, named nodes, counts and cycles.

Each rule yields its findings for the whole graph. An edge is verified by the record package
itself; only what no single edge can show is decided here.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Iterator
from dataclasses import dataclass, field, fields, is_dataclass
from itertools import chain
from typing import TypeIs

from probantia_admission.payload import (
    AdmissionReceipt,
    Decision,
    Disposition,
    DomainDecision,
    DomainRecord,
    Forecast,
    FrameReview,
    FreezeRecord,
    ModelUpdateProposal,
    OpeningRecord,
    OutcomeRef,
    RecordError,
    ReplicationBundle,
    Request,
    RightsGrant,
)
from probantia_admission.record import Edge, Node, verify_edge

from probantia_registry._cycles import arrows_on_cycles
from probantia_registry._entries import EDGES, EVENTS, file_name
from probantia_registry.event_reference import EventKind, EventReference
from probantia_registry.findings import Finding, Reason

type _Kinds = tuple[str, ...]
type _Named = Iterable[tuple[str | None, _Kinds]]

_ACYCLIC = ("chains", "repairs", "supersedes")
_DECIDING = ("admits", "holds", "refuses")
#: What a replication bundle may hold; a bundle never holds a bundle.
_BUNDLED = (
    "admission_receipt",
    "attempt_ref",
    "evaluation_ref",
    "forecast",
    "freeze_record",
    "opening_record",
    "outcome_ref",
    "protocol_frame",
    "verdict_ref",
)
#: The kinds of node that each kind of event announces.
_ANNOUNCED: dict[EventKind, _Kinds] = {
    "admission_decided": ("admission_receipt",),
    "disposition_recorded": ("disposition", "rights_grant"),
    "first_opening_recorded": ("opening_record",),
    "forecast_registered": ("forecast",),
    "model_decision_recorded": ("decision",),
    "protocol_frozen": ("freeze_record",),
}


@dataclass(frozen=True, slots=True)
class Graph:
    """The records of a store that can be used, by their digests, and which bytes are archived."""

    nodes: dict[str, Node] = field(default_factory=dict[str, Node])
    edges: dict[str, Edge] = field(default_factory=dict[str, Edge])
    events: dict[str, EventReference] = field(default_factory=dict[str, EventReference])
    originals: set[str] = field(default_factory=set[str])


def _is_tuple(value: object) -> TypeIs[tuple[object, ...]]:
    return isinstance(value, tuple)


def _parts(value: object) -> Iterator[object]:
    """Yield a payload and everything inside it."""
    yield value
    if _is_tuple(value):
        for one in value:
            yield from _parts(one)
    elif is_dataclass(value):
        for member in fields(value):
            yield from _parts(getattr(value, member.name))


def received_forms(graph: Graph) -> set[str]:
    """Return the digest of the received bytes of every domain record that a node names."""
    return {
        part.full_byte_sha256
        for node in graph.nodes.values()
        for part in _parts(node.payload)
        if isinstance(part, DomainRecord)
    }


def _naming[S](source: type[S], named: Callable[[S], _Named]) -> Callable[[object], _Named]:
    """Return a reader of the nodes that a payload of one class names; it finds none in another."""

    def found(payload: object) -> _Named:
        return named(payload) if isinstance(payload, source) else ()

    return found


_FRAME = ("protocol_frame",)
#: Each field that an edge must agree with, and therefore names a node, with the kinds it may name.
_NAMED: tuple[Callable[[object], _Named], ...] = (
    _naming(
        FreezeRecord,
        lambda one: [
            (one.frame_sha256, _FRAME),
            (one.previous_freeze_sha256, ("freeze_record",)),
        ],
    ),
    _naming(FrameReview, lambda one: [(one.frame_sha256, _FRAME)]),
    _naming(Forecast, lambda one: [(one.frame_sha256, _FRAME)]),
    _naming(Request, lambda one: [(one.frame_sha256, _FRAME)]),
    _naming(OpeningRecord, lambda one: [(one.forecast_sha256, ("forecast",))]),
    _naming(DomainDecision, lambda one: [(one.request_sha256, ("request",))]),
    _naming(Decision, lambda one: [(one.proposal_sha256, ("model_update_proposal",))]),
    _naming(
        OutcomeRef,
        lambda one: [
            (one.opening_record_sha256, ("opening_record",)),
            *(
                (cited.outcome_sha256, ("outcome_ref",))
                for said in one.observation_basis
                for cited in said.derived_from
            ),
        ],
    ),
    _naming(
        ModelUpdateProposal,
        lambda one: [(receipt, ("admission_receipt",)) for receipt in one.admitted_receipt_sha256s],
    ),
    _naming(ReplicationBundle, lambda one: [(member, _BUNDLED) for member in one.member_sha256s]),
)


def _node_path(graph: Graph, sha256: str) -> str:
    kind = graph.nodes[sha256].payload.kind
    return f"{kind}/{file_name(kind, sha256)}"


def _edge_path(sha256: str) -> str:
    return f"{EDGES}/{file_name(EDGES, sha256)}"


def _event_path(sha256: str) -> str:
    return f"{EVENTS}/{file_name(EVENTS, sha256)}"


def _named_nodes(graph: Graph) -> Iterator[Finding]:
    """Ask that every node which another node names is there and has the right kind."""
    for sha256, node in graph.nodes.items():
        for reader in _NAMED:
            for named, kinds in reader(node.payload):
                if named is None:
                    continue
                target = graph.nodes.get(named)
                if target is None:
                    yield Finding(_node_path(graph, sha256), "absent_node", named)
                elif target.payload.kind not in kinds:
                    yield Finding(_node_path(graph, sha256), "other_node_kind", named)


def _artefacts(graph: Graph) -> Iterator[Finding]:
    """Ask that what a grant or a disposition is about is known to the store in some way.

    It may be a node, archived bytes, or a digest that any other node states, such as the received
    form of a record that stays with its domain.
    """
    about: dict[str, tuple[str, ...]] = {}
    others: list[Node] = []
    for sha256, node in graph.nodes.items():
        payload = node.payload
        if isinstance(payload, RightsGrant):
            about[sha256] = (payload.artifact_sha256,)
        elif isinstance(payload, Disposition):
            replaced = (payload.target_artifact_sha256, payload.replacement_artifact_sha256)
            about[sha256] = tuple(one for one in replaced if one is not None)
        else:
            others.append(node)
    unknown = set(chain.from_iterable(about.values())) - graph.nodes.keys() - graph.originals
    for node in others:
        unknown.difference_update(part for part in _parts(node.payload) if isinstance(part, str))
    for sha256, artefacts in about.items():
        for artefact in unknown.intersection(artefacts):
            yield Finding(_node_path(graph, sha256), "unknown_artefact", artefact)


def _verified(graph: Graph, found: list[Finding]) -> dict[str, Edge]:
    """Return the edges that hold between their two nodes, and add what is wrong with the others."""
    verified: dict[str, Edge] = {}
    for sha256, edge in graph.edges.items():
        path = _edge_path(sha256)
        source, target = graph.nodes.get(edge.from_sha256), graph.nodes.get(edge.to_sha256)
        if source is None or target is None:
            ends = {edge.from_sha256, edge.to_sha256} - graph.nodes.keys()
            found += [Finding(path, "absent_node", end) for end in ends]
            continue
        try:
            verify_edge(edge, source, target)
        except RecordError as error:
            found.append(Finding(path, "refused_edge", error.code))
        else:
            verified[sha256] = edge
    return verified


def _repeated[Key: Hashable](
    reason: Reason, keys: Iterable[tuple[Key, str]], place: Callable[[str], str]
) -> Iterator[Finding]:
    """Name every record that shares its key with another one, each with the first of the others."""
    groups: defaultdict[Key, list[str]] = defaultdict(list)
    for key, sha256 in keys:
        groups[key].append(sha256)
    for group in groups.values():
        first, *others = sorted(group)
        for sha256 in others:
            yield Finding(place(sha256), reason, first)
        for sha256 in others[:1]:
            yield Finding(place(first), reason, sha256)


def _cycles(graph: Graph) -> Iterator[Finding]:
    """Ask that no record precedes itself, by the edges as they stand, verified or not."""
    for kind in _ACYCLIC:
        arrows = {
            sha256: (edge.from_sha256, edge.to_sha256)
            for sha256, edge in graph.edges.items()
            if edge.edge_kind == kind
        }
        turning = arrows_on_cycles(arrows.values())
        for sha256, arrow in arrows.items():
            if arrow in turning:
                yield Finding(_edge_path(sha256), "edge_on_cycle", kind)


def _exactly_one(
    graph: Graph, asked: Iterable[str], pairs: Iterable[tuple[str, str]], none: Reason, more: Reason
) -> Iterator[Finding]:
    """Ask that each asked node is paired with exactly one other node."""
    partners: dict[str, set[str]] = {sha256: set() for sha256 in asked}
    for sha256, partner in pairs:
        partners[sha256].add(partner)
    for sha256, found in partners.items():
        path = _node_path(graph, sha256)
        if not found:
            yield Finding(path, none)
        elif len(found) > 1:
            yield from (Finding(path, more, partner) for partner in found)


def _outcomes(graph: Graph, verified: Iterable[Edge]) -> Iterator[Finding]:
    """Ask for the one attempt that produced each outcome."""
    outcomes = [one for one, node in graph.nodes.items() if isinstance(node.payload, OutcomeRef)]
    pairs = [(one.to_sha256, one.from_sha256) for one in verified if one.edge_kind == "produces"]
    return _exactly_one(
        graph, outcomes, pairs, "no_producing_attempt", "several_producing_attempts"
    )


def _receipts(graph: Graph, verified: Iterable[Edge]) -> Iterator[Finding]:
    """Ask for the one record that each decision on a submission is about."""
    receipts = [
        sha256
        for sha256, node in graph.nodes.items()
        if isinstance(node.payload, AdmissionReceipt)
        and node.payload.admission_status != "not_submitted"
    ]
    pairs = [(one.from_sha256, one.to_sha256) for one in verified if one.edge_kind in _DECIDING]
    return _exactly_one(graph, receipts, pairs, "no_decision_edge", "several_decision_edges")


def _announcements(graph: Graph) -> Iterator[Finding]:
    """Ask that each event announced a node of its kind, and each node and event stands once."""
    for sha256, reference in graph.events.items():
        node = graph.nodes.get(reference.node_sha256)
        if node is None:
            yield Finding(_event_path(sha256), "absent_node", reference.node_sha256)
        elif node.payload.kind not in _ANNOUNCED[reference.event_kind]:
            yield Finding(_event_path(sha256), "event_kind_mismatch", node.payload.kind)
    for keys in (
        [(one.node_sha256, sha256) for sha256, one in graph.events.items()],
        [(one.event_sha256, sha256) for sha256, one in graph.events.items()],
    ):
        yield from _repeated("repeated_event", keys, _event_path)


def graph_findings(graph: Graph) -> list[Finding]:
    """Return everything that is wrong between the records of a store, in no particular order."""
    found: list[Finding] = []
    verified = _verified(graph, found).values()
    triples = [
        ((edge.edge_kind, edge.from_sha256, edge.to_sha256), sha256)
        for sha256, edge in graph.edges.items()
    ]
    for findings in (
        _named_nodes(graph),
        _artefacts(graph),
        _repeated("repeated_edge", triples, _edge_path),
        _cycles(graph),
        _outcomes(graph, verified),
        _receipts(graph, verified),
        _announcements(graph),
    ):
        found += findings
    return found
