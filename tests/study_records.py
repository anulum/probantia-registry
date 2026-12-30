# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — one invented study as records
"""State one invented study with every kind of node, edge and event, and write it into a store.

The records are made with the public classes of the record package. The tests of the validator
change one thing of the study and compare the whole list of findings.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace
from pathlib import Path

from probantia_admission.payload import (
    AdmissionReceipt,
    Anchor,
    AttemptRef,
    BasisStatement,
    Ceiling,
    CostRecord,
    Decision,
    Disposition,
    DomainDecision,
    DomainRecord,
    EvaluationRef,
    Forecast,
    FrameReview,
    FreezeRecord,
    FreezeRef,
    FrozenItem,
    Hypothesis,
    HypothesisRef,
    ModelUpdateProposal,
    NodePayload,
    OpeningRecord,
    OutcomeRef,
    OwnCost,
    Parent,
    ProtocolFrame,
    ReplayCapsule,
    ReplicationBundle,
    Request,
    RightsGrant,
    RoleAssignment,
    SourceCoordinate,
    StatementRef,
    VerdictRef,
)
from probantia_admission.record import ArtifactIdentity, Edge, Node, record_bytes, record_sha256

from probantia_registry.event_reference import EventKind, EventReference, event_reference_bytes
from probantia_registry.store import Store

IDENTITY = ArtifactIdentity(
    "example-producer", "1.2.0", "0123456789abcdef" * 2 + "01234567", "role-au1"
)
ANCHOR = Anchor("external_independent", hashlib.sha256(b"published head").hexdigest())
#: The received form of the attempt, which its domain released for the archive.
RECEIVED = b'{"attempt": "sweep-0007", "state": "completed"}\n'


def digest(name: str | bytes) -> str:
    """Return the SHA-256 of bytes, or of a text that stands for something outside the store."""
    return hashlib.sha256(name.encode() if isinstance(name, str) else name).hexdigest()


def node(payload: NodePayload) -> Node:
    """Return a node with the producer of the tests."""
    return Node(IDENTITY, payload)


def edge(kind: str, source: str, target: str, anchor: Anchor | None = None) -> Edge:
    """Return an edge with the producer of the tests."""
    return Edge(IDENTITY, kind, source, target, anchor)


def domain_record(name: str, received: str | None = None) -> DomainRecord:
    """Return the reference to a record that a domain keeps."""
    return DomainRecord(
        "alpha-domain", "alpha.record.v2", digest(f"{name} canonical"), received or digest(name)
    )


def receipt(status: str, received: str) -> AdmissionReceipt:
    """Return a receipt of one status about the bytes with the digest."""
    decided = AdmissionReceipt(
        submission_sha256=digest(f"{status} submission"),
        decided_utc="2026-12-26T21:00:00Z",
        admission_status="admitted",
        pending_reason=None,
        ground=None,
        affected_sha256s=None,
        ceiling=Ceiling("simulator", "feasibility"),
        verified_digests=(received,),
        attested_digests=(),
        outward_verifiable=False,
        trust_policy_sha256=digest("trust policy"),
    )
    if status == "refused":
        return replace(
            decided,
            admission_status="refused",
            ceiling=None,
            ground="custody_digest_mismatch",
            affected_sha256s=(received,),
        )
    if status == "pending":
        return replace(
            decided, admission_status="pending", ceiling=None, pending_reason="awaiting_review"
        )
    if status == "not_submitted":
        return replace(
            decided, admission_status="not_submitted", ceiling=None, submission_sha256=None
        )
    return decided


COORDINATE = SourceCoordinate((("job", "job-7"), ("pub", 0)))
BASIS = BasisStatement(
    "archived_histogram", COORDINATE, "historical_as_reported", "As the domain says.", None, ()
)


@dataclass
class Study:
    """Records under names of their own, to be changed by a test and then written."""

    nodes: dict[str, Node] = field(default_factory=dict)
    edges: list[Edge] = field(default_factory=list)
    events: list[EventReference] = field(default_factory=list)
    originals: list[bytes] = field(default_factory=list)

    def add(self, name: str, payload: NodePayload) -> str:
        """Add a node under a name and return its identity."""
        self.nodes[name] = node(payload)
        return self.sha(name)

    def sha(self, name: str) -> str:
        """Return the identity of a named node."""
        return record_sha256(self.nodes[name])

    def join(self, kind: str, source: str, target: str) -> Edge:
        """Add an edge between two named nodes and return it."""
        joined = edge(kind, self.sha(source), self.sha(target))
        self.edges.append(joined)
        return joined

    def write(self, root: Path) -> Store:
        """Write everything into the store in a folder."""
        store = Store(root)
        for made in self.nodes.values():
            store.write_record(made)
        for joined in self.edges:
            store.write_record(joined)
        for reference in self.events:
            store.write_event_reference(reference)
        for data in self.originals:
            store.write_original(data, digest(data))
        return store

    def lay(self, root: Path) -> dict[str, bytes]:
        """Lay every file at its place without the store, and return the files that are no sidecars."""
        files = {f"original/{digest(data)}": data for data in self.originals}
        for name, records in (
            *((one.payload.kind, [record_bytes(one)]) for one in self.nodes.values()),
            ("edge", [record_bytes(one) for one in self.edges]),
            ("event_reference", [event_reference_bytes(one) for one in self.events]),
        ):
            files |= {f"{name}/{digest(data)}.json": data for data in records}
        for path, data in files.items():
            put(root, path, data)
        return files


def put(root: Path, path: str, data: bytes) -> None:
    """Write one file and its sidecar with plain file operations."""
    place = root / path
    place.parent.mkdir(exist_ok=True)
    place.write_bytes(data)
    place.with_name(f"{place.name}.sha256").write_text(f"{digest(data)}  {place.name}\n")


def _protocol(study: Study) -> None:
    study.add("first idea", Hypothesis("The mode is damped.", "One model.", "A review."))
    study.add("idea", Hypothesis("The third mode is damped.", "One model.", "A review."))
    study.add("domain idea", HypothesisRef(domain_record("hypothesis")))
    capsule = ReplayCapsule("wheelhouse", digest("wheels"), 315532800, "1.0.0")
    frame = study.add("frame", ProtocolFrame("0.6", digest("text"), digest("choices"), (), capsule))
    study.add("domain freeze", FreezeRef(domain_record("preregistration")))
    roles = RoleAssignment("role-au1", "role-ex1", "role-cu1", "role-ev1")
    items = (FrozenItem("analysis plan", digest("plan")),)
    word = digest("owner word")
    first = study.add("first freeze", FreezeRecord(frame, None, items, word, roles))
    study.add("freeze", FreezeRecord(frame, first, items, word, roles))
    study.add("review", FrameReview(frame, "CLEAR", (), "role-re1"))
    study.add("forecast", Forecast(frame, 12, digest("forecasts"), "role-au1"))
    request = study.add("request", Request(frame, "Is it damped?", "oscillation", "a ratio"))
    study.add("answer", DomainDecision(request, "accepted", "It is ready.", "role-ow1"))
    study.add("cost", CostRecord(None, (OwnCost("processor time", "12.5", "h"),)))
    for kind, source, target in (
        ("supersedes", "idea", "first idea"),
        ("references", "idea", "domain idea"),
        ("frames", "idea", "frame"),
        ("references", "frame", "domain freeze"),
        ("freezes", "first freeze", "frame"),
        ("freezes", "freeze", "frame"),
        ("chains", "freeze", "first freeze"),
        ("reviews", "review", "frame"),
        ("forecasts", "forecast", "frame"),
        ("requests", "request", "frame"),
        ("decides", "answer", "request"),
        ("costs", "cost", "request"),
    ):
        study.join(kind, source, target)


def _results(study: Study) -> None:
    source = domain_record("outcome")
    derived = domain_record("derived outcome")
    opened = tuple(sorted((source.canonical_sha256, derived.canonical_sha256)))
    opening = study.add("opening", OpeningRecord(study.sha("forecast"), opened, "role-cu1", ANCHOR))
    rights = digest("rights statement")
    outcome = study.add(
        "outcome", OutcomeRef(source, "alpha-domain", rights, opening, None, None, (BASIS,))
    )
    cited = StatementRef(outcome, BASIS.predicate, COORDINATE)
    said = replace(
        BASIS,
        predicate="damping_ratio",
        basis="conditional_recomputation",
        derived_from=(cited,),
    )
    study.add(
        "derived outcome",
        OutcomeRef(derived, "alpha-domain", rights, opening, None, None, (said,)),
    )
    attempt = AttemptRef(
        domain_record("attempt", digest(RECEIVED)),
        "sweep-0007",
        "completed",
        (Parent("calibration", digest("calibration"), "alpha-domain"),),
        digest("device and day"),
        None,
    )
    study.add("attempt", attempt)
    study.add(
        "verdict",
        VerdictRef(domain_record("verdict"), "/verdict", "SUPPORTED", "One day.", "the board"),
    )
    study.add("score", EvaluationRef(digest("scorer"), "Mean error.", digest("result"), "role-ev1"))
    study.originals.append(RECEIVED)
    for kind, start, end in (
        ("opens", "opening", "forecast"),
        ("opened_in", "outcome", "opening"),
        ("opened_in", "derived outcome", "opening"),
        ("attempts", "attempt", "request"),
        ("produces", "attempt", "outcome"),
        ("produces", "attempt", "derived outcome"),
        ("derives", "derived outcome", "outcome"),
        ("judges", "verdict", "attempt"),
        ("evaluates", "score", "outcome"),
    ):
        study.join(kind, start, end)


def _decisions(study: Study) -> None:
    received = digest(RECEIVED)
    study.add("refusal", receipt("refused", received))
    admission = study.add("admission", receipt("admitted", received))
    study.add("waiting", receipt("pending", digest("result")))
    study.add("no submission", receipt("not_submitted", received))
    proposal = study.add(
        "proposal",
        ModelUpdateProposal("surrogate", "0.3.0", (admission,), "The error falls.", "None."),
    )
    study.add("decision", Decision(proposal, "rejected", "role-ow1"))
    outcome = study.sha("outcome")
    study.add(
        "grant",
        RightsGrant(outcome, "scores only", "score", "internal", "one comparison", "approval 9"),
    )
    study.add(
        "received grant",
        RightsGrant(received, "scores only", "score", "internal", "one comparison", "approval 9"),
    )
    study.add(
        "withdrawal",
        Disposition(
            study.sha("score"), "withdrawn", "wrong", "2026-12-26T16:45:00Z", "approval 12", None
        ),
    )
    members = tuple(sorted((study.sha("frame"), outcome)))
    study.add("bundle", ReplicationBundle(members, digest("wheels"), None))
    for kind, source, target in (
        ("refuses", "refusal", "attempt"),
        ("admits", "admission", "attempt"),
        ("repairs", "admission", "refusal"),
        ("holds", "waiting", "score"),
        ("proposes", "proposal", "admission"),
        ("decides", "decision", "proposal"),
        ("grants", "grant", "outcome"),
        ("disposes", "withdrawal", "score"),
        ("bundles", "bundle", "frame"),
        ("bundles", "bundle", "outcome"),
    ):
        study.join(kind, source, target)
    study.events += [
        announce(study, "protocol_frozen", "freeze"),
        announce(study, "forecast_registered", "forecast"),
        announce(study, "first_opening_recorded", "opening"),
        announce(study, "admission_decided", "admission"),
        announce(study, "disposition_recorded", "withdrawal"),
        announce(study, "disposition_recorded", "grant"),
        announce(study, "model_decision_recorded", "decision"),
    ]


def announce(study: Study, kind: EventKind, name: str) -> EventReference:
    """Return the reference to an event of a kind that announced a named node."""
    return EventReference(study.sha(name), kind, digest(f"{kind} {name}"), ANCHOR)


def study() -> Study:
    """Return the whole study, which is sound."""
    made = Study()
    _protocol(made)
    _results(made)
    _decisions(made)
    return made
