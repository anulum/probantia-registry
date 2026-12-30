# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the check of a whole store
"""Change one thing of a sound store at a time and compare the whole list of findings."""

from __future__ import annotations

import os
import random
import signal
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from multiprocessing import get_context
from pathlib import Path

import pytest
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
    ReplicationBundle,
    Request,
    RightsGrant,
)
from probantia_admission.record import record_bytes, record_sha256

import probantia_registry
from probantia_registry.event_reference import EventKind, EventReference, event_reference_bytes
from probantia_registry.findings import Finding, StoreTooLargeError, in_order
from probantia_registry.store import Store
from probantia_registry.validation import StoreReport, validate_store
from study_records import (
    ANCHOR,
    RECEIVED,
    Study,
    announce,
    digest,
    edge,
    node,
    put,
    receipt,
    study,
)

type Expected = set[tuple[str, str, str | None]]


def found(root: Path) -> Expected:
    """Return the findings of a check as triples, after a look at their order."""
    findings = validate_store(root).findings
    assert findings == in_order(random.sample(findings, len(findings)))
    return {(one.path, one.reason, one.about) for one in findings}


def place(whole: Study, name: str) -> str:
    """Return the path of a named node."""
    return f"{whole.nodes[name].payload.kind}/{whole.sha(name)}.json"


def edge_place(whole: Study, kind: str, source: str, target: str) -> str:
    """Return the path of the edge between two named nodes."""
    return f"edge/{record_sha256(edge(kind, whole.sha(source), whole.sha(target)))}.json"


def without(whole: Study, kind: str, source: str, target: str) -> None:
    """Take one edge out of a study."""
    whole.edges.remove(edge(kind, whole.sha(source), whole.sha(target)))


def test_a_sound_store_is_counted_and_has_no_findings(tmp_path: Path) -> None:
    """Accept every kind of node, edge and event, and name nothing in an empty store."""
    assert validate_store(tmp_path) == StoreReport(0, 0, 0, 0, 0, ())
    whole = study()
    assert len({one.edge_kind for one in whole.edges}) == 25
    assert len({one.payload.kind for one in whole.nodes.values()}) == 21
    whole.lay(tmp_path)
    report = validate_store(tmp_path)
    assert report == StoreReport(
        len(whole.nodes), len(whole.edges), len(whole.events), 1, report.unarchived, ()
    )
    assert report.sound
    # hypothesis, freeze, outcome, derived outcome and verdict stay with their domain
    assert report.unarchived == 5
    (tmp_path / "request" / "stray").write_bytes(b"")
    assert not validate_store(tmp_path).sound


def test_what_the_store_writes_is_what_the_check_reads(tmp_path: Path) -> None:
    """Agree on the layout with files that were laid without the store."""
    written, laid = tmp_path / "written", tmp_path / "laid"
    for folder in (written, laid):
        folder.mkdir()
    study().write(written)
    study().lay(laid)

    def files(root: Path) -> dict[str, bytes]:
        return {str(one.relative_to(root)): one.read_bytes() for one in root.glob("*/*")}

    assert files(written) == files(laid)


def _remove(path: Path) -> None:
    path.unlink()


def _replace(path: Path) -> None:
    path.write_bytes(record_bytes(node(Hypothesis("Another idea.", "One model.", "A review."))))


def _link(path: Path) -> None:
    path.rename(path.with_name("aside"))
    path.symlink_to("aside")


def _twice(path: Path) -> None:
    os.link(path, path.parents[2] / "aside")


def _long(path: Path) -> None:
    with path.open("r+b") as handle:
        handle.truncate(16 * 1024 * 1024 + 1)


FILE_FAULTS: list[tuple[str, Callable[[Path], None], Callable[[str], Expected]]] = [
    ("", _remove, lambda one: {(one, "sidecar_without_record", None)}),
    ("", _replace, lambda one: {(one, "name_is_not_digest", None)}),
    (
        "",
        _link,
        lambda one: {
            (one, "not_regular_file", None),
            ("hypothesis/aside", "unexpected_entry", None),
        },
    ),
    ("", _twice, lambda one: {(one, "not_single_link", None)}),
    ("", _long, lambda one: {(one, "file_too_large", None)}),
]
SIDECAR_FAULTS: list[tuple[str, Callable[[Path], None], Callable[[str], Expected]]] = [
    (".sha256", _remove, lambda one: {(one, "missing_sidecar", None)}),
    (".sha256", _replace, lambda one: {(one, "wrong_sidecar", None)}),
    (
        ".sha256",
        _link,
        lambda one: {
            (f"{one}.sha256", "not_regular_file", None),
            ("hypothesis/aside", "unexpected_entry", None),
        },
    ),
    (".sha256", _twice, lambda one: {(f"{one}.sha256", "not_single_link", None)}),
    (".sha256", _long, lambda one: {(f"{one}.sha256", "file_too_large", None)}),
]


@pytest.mark.parametrize(("ending", "change", "expected"), FILE_FAULTS + SIDECAR_FAULTS)
def test_a_fault_of_one_file_is_named_once(
    tmp_path: Path,
    ending: str,
    change: Callable[[Path], None],
    expected: Callable[[str], Expected],
) -> None:
    """Keep a record with a faulty sidecar in the graph, and take one with other bytes out of it."""
    root = tmp_path / "store"
    root.mkdir()
    whole = Study()
    whole.add("idea", Hypothesis("The mode is damped.", "One model.", "A review."))
    whole.lay(root)
    change(root / (place(whole, "idea") + ending))
    assert found(root) == expected(place(whole, "idea"))
    assert validate_store(root).nodes == (1 if ending else 0)


def test_two_faults_of_one_file_are_both_named(tmp_path: Path) -> None:
    """Look at the sidecar also when the record itself is refused."""
    whole = Study()
    whole.add("idea", Hypothesis("The mode is damped.", "One model.", "A review."))
    whole.lay(tmp_path)
    path = place(whole, "idea")
    (tmp_path / path).write_bytes(b"[")
    (tmp_path / f"{path}.sha256").unlink()
    assert found(tmp_path) == {
        (path, "name_is_not_digest", None),
        (path, "refused_record", "not_json"),
        (path, "missing_sidecar", None),
    }


def test_a_record_in_another_folder_takes_no_part(tmp_path: Path) -> None:
    """Refuse a node among the edges, an edge among the nodes and a node of another kind."""
    idea = record_bytes(node(Hypothesis("The mode is damped.", "One model.", "A review.")))
    joined = record_bytes(edge("frames", digest("a"), digest("b")))
    reference = event_reference_bytes(study().events[0])
    put(tmp_path, f"edge/{digest(idea)}.json", idea)
    put(tmp_path, f"request/{digest(idea)}.json", idea)
    put(tmp_path, f"hypothesis/{digest(joined)}.json", joined)
    put(tmp_path, f"event_reference/{digest(idea)}.json", idea)
    put(tmp_path, f"edge/{digest(reference)}.json", reference)
    put(tmp_path, f"original/{digest(idea)}", idea)
    assert found(tmp_path) == {
        (f"edge/{digest(idea)}.json", "wrong_folder", "hypothesis"),
        (f"request/{digest(idea)}.json", "wrong_folder", "hypothesis"),
        (f"hypothesis/{digest(joined)}.json", "wrong_folder", "edge"),
        (f"event_reference/{digest(idea)}.json", "refused_record", "unexpected_field"),
        (f"edge/{digest(reference)}.json", "refused_record", "missing_field"),
    }
    report = validate_store(tmp_path)
    assert (report.nodes, report.edges, report.event_references, report.originals) == (0, 0, 0, 1)


def test_every_entry_that_no_store_has_is_named(tmp_path: Path) -> None:
    """Name strange files, folders, names and bytes, and follow none of them."""
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "store"
    root.mkdir()
    study().lay(root)
    (root / "README.md").write_text("A store.\n")
    (root / "claim").mkdir()
    (root / "claim" / "x.json").write_text("{}")
    (root / "original" / "deep").mkdir()
    (root / "original" / f"{digest('x')}.json").write_bytes(b"")
    (root / "edge" / digest("x")).write_bytes(b"")
    (root / "edge" / f"{digest('x').upper()}.json").write_bytes(b"")
    (root / "edge" / "line\nbreak.sha256").write_bytes(b"")
    os.close(os.open(os.fsencode(root / "edge") + b"/\xff", os.O_CREAT | os.O_WRONLY))
    (root / "cost_record").rename(outside / "cost_record")
    (root / "cost_record").symlink_to(outside / "cost_record")
    whole = study()
    joined = edge_place(whole, "costs", "cost", "request")
    assert found(root) == {
        ("README.md", "unexpected_entry", None),
        ("claim", "unexpected_entry", None),
        ("cost_record", "not_a_folder", None),
        ("original/deep", "unexpected_entry", None),
        (f"original/{digest('x')}.json", "unexpected_entry", None),
        (f"edge/{digest('x')}", "unexpected_entry", None),
        (f"edge/{digest('x').upper()}.json", "unexpected_entry", None),
        ("edge/line\nbreak.sha256", "unexpected_entry", None),
        ("edge/\\udcff", "unexpected_entry", None),
        (joined, "absent_node", whole.sha("cost")),
    }


def payload[P](whole: Study, name: str, kind: type[P]) -> P:
    """Return the payload of a named node, which has the class."""
    found_payload = whole.nodes[name].payload
    assert isinstance(found_payload, kind)
    return found_payload


type Naming = Callable[[Study, str], NodePayload]
NAMING: dict[str, Naming] = {
    "freeze to frame": lambda w, x: replace(payload(w, "freeze", FreezeRecord), frame_sha256=x),
    "freeze to freeze": lambda w, x: replace(
        payload(w, "freeze", FreezeRecord), previous_freeze_sha256=x
    ),
    "review": lambda w, x: replace(payload(w, "review", FrameReview), frame_sha256=x),
    "forecast": lambda w, x: replace(payload(w, "forecast", Forecast), frame_sha256=x),
    "request": lambda w, x: replace(payload(w, "request", Request), frame_sha256=x),
    "opening": lambda w, x: replace(payload(w, "opening", OpeningRecord), forecast_sha256=x),
    "answer": lambda w, x: replace(payload(w, "answer", DomainDecision), request_sha256=x),
    "decision": lambda w, x: replace(payload(w, "decision", Decision), proposal_sha256=x),
    "proposal": lambda w, x: replace(
        payload(w, "proposal", ModelUpdateProposal), admitted_receipt_sha256s=(x,)
    ),
    "bundle": lambda w, x: replace(payload(w, "bundle", ReplicationBundle), member_sha256s=(x,)),
}


@pytest.mark.parametrize("make", NAMING.values(), ids=NAMING)
def test_a_named_node_must_be_there_and_of_its_kind(tmp_path: Path, make: Naming) -> None:
    """Name a node that nobody stored, and then one that is there and is a cost record."""
    for case, reason in (("nobody", "absent_node"), ("cost", "other_node_kind")):
        whole = study()
        named = whole.sha("cost") if case == "cost" else digest("nobody")
        whole.add("extra", make(whole, named))
        root = tmp_path / case
        root.mkdir()
        whole.lay(root)
        assert found(root) == {(place(whole, "extra"), reason, named)}


def test_an_outcome_names_its_opening_and_what_it_is_derived_from(tmp_path: Path) -> None:
    """Follow both ways in which an outcome names other nodes, and pass one that was not opened."""
    whole = study()
    first = payload(whole, "outcome", OutcomeRef)
    derived = payload(whole, "derived outcome", OutcomeRef)
    [said] = derived.observation_basis
    [cited] = said.derived_from
    nobody, cost = digest("nobody"), whole.sha("cost")
    for name, made in (
        ("not opened", replace(first, opening_record_sha256=None)),
        ("no opening", replace(first, opening_record_sha256=nobody)),
        ("a cost opened it", replace(first, opening_record_sha256=cost)),
        (
            "no source",
            replace(
                derived,
                observation_basis=(
                    replace(said, derived_from=(replace(cited, outcome_sha256=nobody),)),
                ),
            ),
        ),
    ):
        whole.add(name, made)
        whole.join("produces", "attempt", name)
    whole.lay(tmp_path)
    assert found(tmp_path) == {
        (place(whole, "no opening"), "absent_node", nobody),
        (place(whole, "a cost opened it"), "other_node_kind", cost),
        (place(whole, "no source"), "absent_node", nobody),
    }


#: What a bundle may hold, stated here once more.
BUNDLED = {
    "admission_receipt",
    "attempt_ref",
    "evaluation_ref",
    "forecast",
    "freeze_record",
    "opening_record",
    "outcome_ref",
    "protocol_frame",
    "verdict_ref",
}


def test_a_bundle_holds_nine_kinds_and_no_bundle(tmp_path: Path) -> None:
    """Try a bundle of every node of the study, one by one."""
    whole = study()
    expected: Expected = set()
    for name, member in list(whole.nodes.items()):
        made = replace(
            payload(whole, "bundle", ReplicationBundle), member_sha256s=(whole.sha(name),)
        )
        whole.add(f"bundle of {name}", made)
        if member.payload.kind not in BUNDLED:
            path = place(whole, f"bundle of {name}")
            expected.add((path, "other_node_kind", whole.sha(name)))
    whole.lay(tmp_path)
    assert len(expected) == 14
    assert found(tmp_path) == expected


@pytest.mark.parametrize("gone", sorted(study().nodes))
def test_a_deleted_node_is_noticed_wherever_it_is_named(tmp_path: Path, gone: str) -> None:
    """Take out one node at a time and look for its digest in the bytes of all the others."""
    whole = study()
    lost = whole.sha(gone)
    path = place(whole, gone)
    laid = whole.lay(tmp_path)
    for ending in ("", ".sha256"):
        (tmp_path / (path + ending)).unlink()
    del laid[path]
    naming = {name for name, data in laid.items() if lost.encode() in data}
    about = {name for name in naming if name.split("/")[0] in ("rights_grant", "disposition")}
    others = {
        name for name in naming - about if name.split("/")[0] not in ("edge", "event_reference")
    }
    expected: Expected = {(name, "absent_node", lost) for name in naming - about}
    if not others:
        expected |= {(name, "unknown_artefact", lost) for name in about}
    alone = {
        "attempt": [
            ("outcome", "no_producing_attempt"),
            ("derived outcome", "no_producing_attempt"),
            ("refusal", "no_decision_edge"),
            ("admission", "no_decision_edge"),
        ],
        "score": [("waiting", "no_decision_edge")],
    }
    expected |= {(place(whole, name), reason, None) for name, reason in alone.get(gone, [])}
    assert found(tmp_path) == expected


def test_an_edge_is_held_against_both_nodes_by_the_record_package(tmp_path: Path) -> None:
    """Name the code of the record package for wrong kinds, payloads and decisions."""
    whole = study()
    refused = {
        whole.join("frames", "request", "frame"): "endpoint_kind_mismatch",
        whole.join("produces", "outcome", "attempt"): "endpoint_kind_mismatch",
        whole.join("chains", "first freeze", "freeze"): "edge_payload_mismatch",
        whole.join("admits", "refusal", "attempt"): "edge_payload_mismatch",
        whole.join("holds", "no submission", "attempt"): "edge_payload_mismatch",
        whole.join("admits", "admission", "score"): "edge_payload_mismatch",
    }
    whole.lay(tmp_path)
    expected: Expected = {
        (f"edge/{record_sha256(one)}.json", "refused_edge", code) for one, code in refused.items()
    }
    # The two chains between the freezes also lead back to where they start.
    for source, target in (("freeze", "first freeze"), ("first freeze", "freeze")):
        expected.add((edge_place(whole, "chains", source, target), "edge_on_cycle", "chains"))
    assert found(tmp_path) == expected


def test_both_missing_ends_of_an_edge_are_named(tmp_path: Path) -> None:
    """Name each end that is no node, also when it is another edge or archived bytes."""
    whole = study()
    other = record_sha256(whole.edges[0])
    joined = edge("frames", other, digest(RECEIVED))
    whole.edges.append(joined)
    whole.lay(tmp_path)
    path = f"edge/{record_sha256(joined)}.json"
    assert found(tmp_path) == {
        (path, "absent_node", other),
        (path, "absent_node", digest(RECEIVED)),
    }


def test_the_findings_have_one_order() -> None:
    """Sort by path, then by the order of the reasons, then by what they are about, each once."""
    ordered = (
        Finding("a", "missing_sidecar"),
        *(Finding("b", "unknown_artefact", digest) for digest in map(str, range(8))),
        Finding("c", "missing_sidecar"),
        Finding("c", "unknown_artefact", "0"),
    )
    for _ in range(3):
        assert in_order([*random.sample(ordered, len(ordered)), ordered[3]]) == ordered


def test_a_relation_is_stated_once(tmp_path: Path) -> None:
    """Name all edges with the same kind and ends, whoever wrote them, and no edge of another kind."""
    whole = study()
    first = whole.edges[0]
    others = [
        replace(first, anchor_reference=ANCHOR),
        replace(
            first, artifact_identity=replace(first.artifact_identity, author_role_id="role-xx9")
        ),
    ]
    whole.edges += others
    whole.lay(tmp_path)
    lowest, middle, highest = sorted(record_sha256(one) for one in (first, *others))
    assert found(tmp_path) == {
        (f"edge/{lowest}.json", "repeated_edge", middle),
        (f"edge/{middle}.json", "repeated_edge", lowest),
        (f"edge/{highest}.json", "repeated_edge", lowest),
    }


def test_nothing_precedes_itself(tmp_path: Path) -> None:
    """Name the edges of a ring for two kinds, and none that only leads into it or out of it."""
    whole = study()
    for number in range(3):
        whole.add(f"ring {number}", Hypothesis(f"Idea {number}.", "One model.", "A review."))
        whole.add(f"refusal {number}", receipt("refused", digest(f"received {number}")))
        whole.join("refuses", f"refusal {number}", "attempt")
    turning = [
        whole.join(kind, f"{name} {start}", f"{name} {end}")
        for kind, name in (("supersedes", "ring"), ("repairs", "refusal"))
        for start, end in ((0, 1), (1, 2), (2, 0))
    ]
    whole.join("supersedes", "idea", "ring 0")
    whole.join("supersedes", "ring 0", "first idea")
    whole.lay(tmp_path)
    assert found(tmp_path) == {
        (f"edge/{record_sha256(one)}.json", "edge_on_cycle", one.edge_kind) for one in turning
    }


def test_a_long_ring_is_followed_to_its_end(tmp_path: Path) -> None:
    """Go round a ring that is longer than the interpreter lets a function call itself."""
    whole = Study()
    names = [f"idea {number}" for number in range(sys.getrecursionlimit() + 100)]
    for name in names:
        whole.add(name, Hypothesis(f"{name}.", "One model.", "A review."))
    for start, end in zip(names, [*names[1:], names[0]], strict=True):
        whole.join("supersedes", start, end)
    whole.lay(tmp_path)
    findings = validate_store(tmp_path).findings
    assert len(findings) == len(names)
    assert {(one.reason, one.about) for one in findings} == {("edge_on_cycle", "supersedes")}


def test_an_outcome_has_exactly_one_producing_attempt(tmp_path: Path) -> None:
    """Name an outcome without an attempt, and one with two, but not one attempt stated twice."""
    whole = study()
    without(whole, "produces", "attempt", "derived outcome")
    first = whole.edges[0]
    assert first.edge_kind == "supersedes"
    whole.add("second attempt", replace(payload(whole, "attempt", AttemptRef), attempt_id="s-8"))
    whole.join("produces", "second attempt", "outcome")
    whole.lay(tmp_path)
    assert found(tmp_path) == {
        (place(whole, "derived outcome"), "no_producing_attempt", None),
        (place(whole, "outcome"), "several_producing_attempts", whole.sha("attempt")),
        (place(whole, "outcome"), "several_producing_attempts", whole.sha("second attempt")),
    }


def test_an_attempt_that_is_stated_twice_is_still_one(tmp_path: Path) -> None:
    """Find the repeated edge and nothing else."""
    whole = study()
    twice = replace(whole.join("produces", "attempt", "outcome"), anchor_reference=ANCHOR)
    whole.edges.append(twice)
    whole.lay(tmp_path)
    assert {reason for _, reason, _ in found(tmp_path)} == {"repeated_edge"}


DECIDING = [
    ("refuses", "refusal", "attempt"),
    ("admits", "admission", "attempt"),
    ("holds", "waiting", "score"),
]


@pytest.mark.parametrize(("kind", "name", "target"), DECIDING)
def test_a_decision_is_about_exactly_one_record(
    tmp_path: Path, kind: str, name: str, target: str
) -> None:
    """Name a receipt without its edge, and one with an edge to two records."""
    whole = study()
    without(whole, kind, name, target)
    bare = tmp_path / "bare"
    bare.mkdir()
    whole.lay(bare)
    assert found(bare) == {(place(whole, name), "no_decision_edge", None)}
    received = payload(whole, name, AdmissionReceipt).verified_digests[0]
    second = replace(
        payload(whole, "score", EvaluationRef), metric="Other.", result_sha256=received
    )
    whole.add("second", second)
    whole.join(kind, name, target)
    whole.join(kind, name, "second")
    twice = tmp_path / "twice"
    twice.mkdir()
    whole.lay(twice)
    assert found(twice) == {
        (place(whole, name), "several_decision_edges", whole.sha(target)),
        (place(whole, name), "several_decision_edges", whole.sha("second")),
    }


#: Which kinds of node each kind of event announces, stated here once more.
ANNOUNCED: dict[EventKind, set[str]] = {
    "admission_decided": {"admission_receipt"},
    "disposition_recorded": {"disposition", "rights_grant"},
    "first_opening_recorded": {"opening_record"},
    "forecast_registered": {"forecast"},
    "model_decision_recorded": {"decision"},
    "protocol_frozen": {"freeze_record"},
}


@pytest.mark.parametrize("kind", ANNOUNCED)
def test_an_event_announces_a_node_of_its_kind(tmp_path: Path, kind: EventKind) -> None:
    """Let one kind of event announce every node of the study in turn."""
    whole = study()
    whole.events = [announce(whole, kind, name) for name in whole.nodes]
    whole.lay(tmp_path)
    assert found(tmp_path) == {
        (
            f"event_reference/{digest(event_reference_bytes(reference))}.json",
            "event_kind_mismatch",
            made.payload.kind,
        )
        for reference, made in zip(whole.events, whole.nodes.values(), strict=True)
        if made.payload.kind not in ANNOUNCED[kind]
    }


def test_an_announcement_stands_once_and_leads_to_a_node(tmp_path: Path) -> None:
    """Name two references with one node, two with one event, and one that leads nowhere."""
    whole = study()
    frozen = announce(whole, "protocol_frozen", "freeze")
    again = replace(frozen, event_sha256=digest("another event"))
    shared = replace(frozen, node_sha256=whole.sha("first freeze"))
    nowhere = replace(frozen, node_sha256=digest("nobody"), event_sha256=digest("lost event"))
    whole.events += [again, shared, nowhere]
    whole.lay(tmp_path)

    def name(reference: EventReference) -> str:
        return digest(event_reference_bytes(reference))

    assert found(tmp_path) == {
        (f"event_reference/{name(frozen)}.json", "repeated_event", name(again)),
        (f"event_reference/{name(again)}.json", "repeated_event", name(frozen)),
        (f"event_reference/{name(frozen)}.json", "repeated_event", name(shared)),
        (f"event_reference/{name(shared)}.json", "repeated_event", name(frozen)),
        (f"event_reference/{name(nowhere)}.json", "absent_node", digest("nobody")),
    }


def test_rights_and_dispositions_are_about_something_known(tmp_path: Path) -> None:
    """Accept a node, archived bytes and a digest that another node states, and name the rest."""
    whole = study()
    grant = payload(whole, "grant", RightsGrant)
    withdrawn = payload(whole, "withdrawal", Disposition)
    trace, nobody, next_one = digest("result"), digest("nobody"), digest("next")
    whole.originals.append(b"archived")
    whole.add("grant of a score", replace(grant, artifact_sha256=trace))
    whole.add("grant of bytes", replace(grant, artifact_sha256=digest(b"archived")))
    whole.add("grant of nothing", replace(grant, artifact_sha256=nobody))
    whole.add("withdrawal of nothing", replace(withdrawn, target_artifact_sha256=nobody))
    whole.add(
        "replacement",
        replace(withdrawn, disposition="superseded", replacement_artifact_sha256=next_one),
    )
    whole.lay(tmp_path)
    assert found(tmp_path) == {
        (place(whole, "grant of nothing"), "unknown_artefact", nobody),
        (place(whole, "withdrawal of nothing"), "unknown_artefact", nobody),
        (place(whole, "replacement"), "unknown_artefact", next_one),
    }


def test_a_store_with_too_many_entries_is_not_checked(tmp_path: Path) -> None:
    """Count folders, files and sidecars, and give up at the first one too many."""
    whole = Study()
    whole.add("idea", Hypothesis("The mode is damped.", "One model.", "A review."))
    whole.add("cost", payload(study(), "cost", CostRecord))
    whole.lay(tmp_path)
    assert validate_store(tmp_path, max_entries=6).sound
    for limit in (5, 1, 0):
        with pytest.raises(StoreTooLargeError, match=f"^the store has more than {limit} entries$"):
            validate_store(tmp_path, max_entries=limit)


def test_the_limit_crosses_a_process_boundary(tmp_path: Path) -> None:
    """Keep the limit when another process gives up."""
    (tmp_path / "hypothesis").mkdir()
    with ProcessPoolExecutor(1, get_context("spawn")) as pool:
        there = pool.submit(validate_store, tmp_path, max_entries=0).exception(timeout=300)
    assert isinstance(there, StoreTooLargeError)
    assert (there.limit, str(there)) == (0, "the store has more than 0 entries")
    assert there.code == "store_too_large"


def test_a_store_that_cannot_be_opened_is_not_sound(tmp_path: Path) -> None:
    """Raise the error of the operating system for a missing folder, a file and a link."""
    (tmp_path / "file").write_bytes(b"")
    (tmp_path / "store").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "store")
    with pytest.raises(FileNotFoundError):
        validate_store(tmp_path / "missing")
    for name in ("file", "link"):
        with pytest.raises(NotADirectoryError):
            validate_store(tmp_path / name)


#: Writes ideas into the store that the first argument names until it is stopped.
WRITER = """
import sys
from itertools import count
from pathlib import Path
from probantia_admission.payload import Hypothesis
from probantia_registry.store import Store
from study_records import node
store = Store(Path(sys.argv[1]))
for number in count():
    store.write_record(node(Hypothesis(f"Idea {number}.", "One model.", "A review.")))
    print(number, flush=True)
"""


def test_a_killed_writer_leaves_at_most_a_record_without_its_sidecar(tmp_path: Path) -> None:
    """Stop a real program without warning, several times, and complete the store afterwards."""
    paths = [str(Path(probantia_registry.__file__).parents[1]), str(Path(__file__).parent)]
    inherited = os.environ.get("PYTHONPATH", "").split(os.pathsep)
    variables = {**os.environ, "PYTHONPATH": os.pathsep.join(paths + inherited)}
    for enough in (1, 5, 9):
        with subprocess.Popen(
            [sys.executable, "-c", WRITER, str(tmp_path)],
            env=variables,
            stdout=subprocess.PIPE,
        ) as writer:
            assert writer.stdout is not None
            for _ in range(enough):
                assert writer.stdout.readline()
            writer.kill()
        assert writer.returncode == -signal.SIGKILL
        assert {reason for _, reason, _ in found(tmp_path)} <= {"missing_sidecar"}
    store = Store(tmp_path)
    for number in range(validate_store(tmp_path).nodes):
        store.write_record(node(Hypothesis(f"Idea {number}.", "One model.", "A review.")))
    assert validate_store(tmp_path).sound
