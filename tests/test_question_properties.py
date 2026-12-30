# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — properties of the answers
"""Hold the answers to properties over drawn stores, with a count that shares no code with them.

The second count reads the plain JSON files. It joins them by repeated passes over all pairs and
knows neither the classes nor the joins of the package.
"""

from __future__ import annotations

import json
import tempfile
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict
from itertools import pairwise
from pathlib import Path
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir
from probantia_admission.payload import DispositionKind, DomainAnswer
from probantia_admission.record import record_bytes, record_sha256

from campaign_records import (
    attempt,
    cost,
    decide,
    derive,
    dispose,
    frame,
    idea,
    outcome,
    plan,
    request,
    score,
    verdict,
)
from git_repositories import Repository
from probantia_registry.answers import Counts
from probantia_registry.questions import Questions
from probantia_registry.records import Records, UnsoundStoreError, read_records
from study_records import Study, digest, put

# Hypothesis keeps its character tables in a directory; the ignored tool cache holds it, not the public tree.
set_hypothesis_home_dir(Path(__file__).resolve().parents[1] / ".tool-cache/hypothesis")
#: No example database: a failure prints the example, and nothing depends on an earlier run.
PROFILE = settings(database=None, deadline=None, max_examples=60)
HISTORIES = settings(database=None, deadline=None, max_examples=12)
ANSWERS: tuple[DomainAnswer, ...] = ("accepted", "declined", "deferred")
DISPOSED: tuple[DispositionKind, ...] = ("withdrawn", "restored")
STATUSES = ("admitted", "refused", "pending", "not_submitted")
type Files = dict[str, dict[str, Any]]


@st.composite
def studies(draw: st.DrawFn) -> Study:
    """Draw a sound store: versions, requests, answers, attempts, results, decisions, withdrawals."""

    def some(of: Iterable[str], most: int) -> list[str]:
        return draw(st.lists(st.sampled_from(sorted(of)), unique=True, max_size=most)) if of else []

    made = Study()
    ideas, frames, requests, attempts, outcomes, scores = (list[str]() for _ in range(6))
    for at in range(draw(st.integers(1, 3))):
        idea(made, f"idea {at}", replaces=next(iter(some(ideas, 1)), None))
        ideas.append(f"idea {at}")
    for at in range(draw(st.integers(0, 4))):
        frame(made, f"frame {at}", *some(ideas, 2), replaces=next(iter(some(frames, 1)), None))
        frames.append(f"frame {at}")
        if draw(st.booleans()):
            plan(made, f"plan {at}", f"frame {at}")
    for at in range(draw(st.integers(0, 4)) if frames else 0):
        answers = draw(st.lists(st.sampled_from(ANSWERS), unique=True, max_size=2))
        request(made, f"request {at}", draw(st.sampled_from(frames)), *answers)
        requests.append(f"request {at}")
    for at in range(draw(st.integers(0, 5))):
        end = draw(st.sampled_from(["completed", "aborted", "Completed"]))
        attempt(made, f"attempt {at}", *some(requests, 2), end=end)
        attempts.append(f"attempt {at}")
    for at in range(draw(st.integers(0, 4))):
        verdict(made, f"verdict {at}", f"WORD {at}", *some(attempts, 2))
    for at in range(draw(st.integers(0, 4)) if attempts else 0):
        missing = draw(st.sampled_from([None, "not_released", "lost"]))
        of, sources = draw(st.sampled_from(attempts)), some(outcomes, 2)
        if sources:
            derive(made, f"outcome {at}", of, *sources)
        else:
            outcome(made, f"outcome {at}", of, missing)
        outcomes.append(f"outcome {at}")
    for at in range(draw(st.integers(0, 3))):
        score(made, f"score {at}", *some(outcomes, 2))
        scores.append(f"score {at}")
    for at in range(draw(st.integers(0, 5)) if attempts or scores else 0):
        on = draw(st.sampled_from([*attempts, *scores]))
        decide(made, f"receipt {at}", draw(st.sampled_from(STATUSES)), on, at=f"1{at}")
    for at in range(draw(st.integers(0, 3))):
        cost(made, f"cost {at}", next(iter(some([*requests, *attempts], 1)), None))
    for at, name in enumerate(some(made.nodes, 3)):
        kind = draw(st.sampled_from(DISPOSED))
        dispose(made, f"disposition {at}", made.sha(name), kind, f"1{at}")
    return made


def files(root: Path) -> Files:
    """Return every record of a store as plain JSON, by its digest."""
    return {path.stem: json.loads(path.read_bytes()) for path in root.glob("*/*.json")}


def closed(plain: Files, start: set[str]) -> set[str]:
    """Return records with everything that replaced them or that they replaced."""
    pairs = [
        {one["from_sha256"], one["to_sha256"]}
        for one in plain.values()
        if one.get("edge_kind") == "supersedes"
    ]
    known = set(start)
    while True:
        more = {sha256 for pair in pairs if pair & known for sha256 in pair}
        if more <= known:
            return known
        known |= more


def joined(plain: Files, kind: str, ends: set[str], *, back: bool) -> set[str]:
    """Return what edges of a kind join to the records, against or along their direction."""
    here, there = ("to_sha256", "from_sha256") if back else ("from_sha256", "to_sha256")
    return {
        one[there] for one in plain.values() if one.get("edge_kind") == kind and one[here] in ends
    }


def about(payload: dict[str, Any]) -> set[Any]:
    """Return the digests of the bytes that a record is about, and nothing for a part it lacks."""
    record = payload.get("record") or {}
    return {
        record.get("full_byte_sha256"),
        record.get("canonical_sha256"),
        payload.get("result_sha256"),
    }


def receipts(plain: Files, on: set[str]) -> set[str]:
    """Return the receipts that decide on records, or say that they were not submitted."""
    decided = {
        one for kind in ("admits", "refuses", "holds") for one in joined(plain, kind, on, back=True)
    }
    received = {sha256 for one in on for sha256 in about(plain[one]["payload"])}
    silent = {
        sha256
        for sha256 in of_kind(plain, "admission_receipt")
        if plain[sha256]["payload"]["admission_status"] == "not_submitted"
        and received & set(plain[sha256]["payload"]["verified_digests"])
    }
    return decided | silent


def of_kind(plain: Files, kind: str) -> set[str]:
    """Return every node of a kind."""
    return {sha256 for sha256, one in plain.items() if one.get("node_kind") == kind}


def under(plain: Files, frames: set[str]) -> dict[str, set[str]]:
    """Return what was done under the frames, by kind."""
    requests = {
        one for one in of_kind(plain, "request") if plain[one]["payload"]["frame_sha256"] in frames
    }
    attempts = joined(plain, "attempts", requests, back=True)
    outcomes = joined(plain, "produces", attempts, back=False)
    scores = joined(plain, "evaluates", outcomes, back=True)
    return {
        "requests": requests,
        "attempts": attempts,
        "verdicts": joined(plain, "judges", attempts, back=True),
        "outcomes": outcomes,
        "scores": scores,
        "receipts": receipts(plain, attempts | scores),
        "costs": joined(plain, "costs", requests | attempts, back=True),
    }


def counted(plain: Files, frames: set[str]) -> dict[str, Any]:
    """Count everything under the frames from the plain files."""
    nodes = {sha256: one["payload"] for sha256, one in plain.items() if "payload" in one}
    found = under(plain, frames)
    words: dict[str, set[str]] = {one: set() for one in found["requests"]}
    for sha256 in of_kind(plain, "domain_decision"):
        if nodes[sha256]["request_sha256"] in words:
            words[nodes[sha256]["request_sha256"]].add(nodes[sha256]["decision"])

    def submitted(one: str) -> bool:
        mine = joined(plain, "evaluates", joined(plain, "produces", {one}, back=False), back=True)
        decided = receipts(plain, {one} | mine)
        return any(nodes[each]["admission_status"] != "not_submitted" for each in decided)

    attempts, outcomes, given = found["attempts"], found["outcomes"], found["receipts"]
    withdrawn = {
        nodes[sha256]["target_artifact_sha256"]
        for sha256 in of_kind(plain, "disposition")
        if nodes[sha256]["disposition"] == "withdrawn"
    }
    everything = {one for kind, some in found.items() if kind != "costs" for one in some}
    single = Counter(next(iter(one)) if len(one) == 1 else len(one) for one in words.values())
    reasons = [(nodes[one].get("unavailability") or {}).get("reason_code") for one in outcomes]
    judged = {one for one in attempts if joined(plain, "judges", {one}, back=True)}
    sent = {one for one in attempts if submitted(one)}
    statuses = Counter(nodes[one]["admission_status"] for one in given)
    return {
        "requests": len(words),
        **{answer: single[answer] for answer in ANSWERS},
        "answered_differently": single[2],
        "unanswered": single[0],
        "attempts": len(attempts),
        "ends": Counter(nodes[one]["terminal_state"] for one in attempts),
        "with_verdict": len(judged),
        "without_verdict": len(attempts - judged),
        "submitted": len(sent),
        "never_submitted": len(attempts - sent),
        "outcomes": len(outcomes),
        "available": reasons.count(None),
        "unavailable": Counter(one for one in reasons if one is not None),
        "scores": len(found["scores"]),
        "receipts": len(given),
        "admitted": statuses["admitted"],
        "refused": Counter(nodes[one]["ground"] for one in given if nodes[one].get("ground")),
        "pending": Counter(
            nodes[one]["pending_reason"] for one in given if nodes[one].get("pending_reason")
        ),
        "not_submitted": statuses["not_submitted"],
        "withdrawn": len(everything & withdrawn),
    }


def adds_up(counts: Counts) -> None:
    """Hold every sum that the description of the counts promises."""
    answers = (counts.accepted, counts.declined, counts.deferred)
    assert counts.requests == sum(answers) + counts.answered_differently + counts.unanswered
    assert counts.attempts == sum(counts.ends.values())
    assert counts.attempts == counts.with_verdict + counts.without_verdict
    assert counts.attempts == counts.submitted + counts.never_submitted
    assert counts.outcomes == counts.available + sum(counts.unavailable.values())
    decided = sum(counts.refused.values()) + sum(counts.pending.values())
    assert counts.receipts == counts.admitted + decided + counts.not_submitted


@PROFILE
@given(studies())
def test_the_counts_equal_a_count_over_the_plain_files(made: Study) -> None:
    """Count every experiment and every hypothesis a second time, without the package."""
    with tempfile.TemporaryDirectory() as folder:
        made.lay(Path(folder))
        plain, questions = files(Path(folder)), Questions(read_records(Path(folder)))
    for name, node in made.nodes.items():
        start = {made.sha(name)}
        if node.payload.kind == "protocol_frame":
            counts = questions.experiment(made.sha(name)).counts
        elif node.payload.kind == "hypothesis":
            counts = questions.hypothesis(made.sha(name)).lineage.counts
            start = joined(plain, "frames", closed(plain, start), back=False)
        else:
            continue
        assert asdict(counts) == counted(plain, closed(plain, start))
        adds_up(counts)


def written(value: Any) -> set[str]:
    """Return every digest that names an entry, anywhere in an answer that was made plain."""
    if isinstance(value, dict):
        found = {value["sha256"]} if "sha256" in value else set[str]()
        return found.union(*(written(one) for one in value.values()))
    return set[str]().union(*map(written, value)) if isinstance(value, tuple) else set()


@PROFILE
@given(studies())
def test_no_record_is_left_out(made: Study) -> None:
    """Find every record in the answer about its hypothesis or frame, or among the unjoined."""
    with tempfile.TemporaryDirectory() as folder:
        made.lay(Path(folder))
        plain, questions = files(Path(folder)), Questions(read_records(Path(folder)))
    ideas, frames = of_kind(plain, "hypothesis"), of_kind(plain, "protocol_frame")
    framed = closed(plain, joined(plain, "frames", ideas, back=False))
    beside = {kind: set(some) for kind, some in asdict(questions.unjoined()).items()}
    assert beside.pop("frames") == frames - framed
    kinds = {
        "attempts": "attempt_ref",
        "verdicts": "verdict_ref",
        "outcomes": "outcome_ref",
        "scores": "evaluation_ref",
        "receipts": "admission_receipt",
        "costs": "cost_record",
    }
    ideas_told = [written(asdict(questions.hypothesis(one).lineage)) for one in ideas]
    frames_told = [written(asdict(questions.experiment(one))) for one in frames]
    told = set[str]().union(*ideas_told, *frames_told)
    assert beside.pop("dispositions") == of_kind(plain, "disposition") - told
    tried = under(plain, frames)
    assert beside == {kind: of_kind(plain, name) - tried[kind] for kind, name in kinds.items()}
    planned = [of_kind(plain, kind) for kind in ("frame_review", "forecast", "opening_record")]
    assert ideas.union(frames, *tried.values(), *planned) <= told
    in_lineages = framed.union(*under(plain, framed).values())
    assert in_lineages <= set[str]().union(*ideas_told)


def grown(made: Study) -> list[tuple[str, bytes]]:
    """Return the files of a study in an order in which it can grow, each edge after its ends."""
    order: list[tuple[str, bytes]] = []
    present: set[str] = set()
    waiting = list(made.edges)
    for node in made.nodes.values():
        present.add(record_sha256(node))
        order.append((node.payload.kind, record_bytes(node)))
        for edge in [one for one in waiting if {one.from_sha256, one.to_sha256} <= present]:
            waiting.remove(edge)
            order.append(("edge", record_bytes(edge)))
    return [(f"{folder}/{digest(data)}.json", data) for folder, data in order]


def records_or_faults(root: Path, commit: str | None = None) -> Records | tuple[int, int]:
    """Return the records of a store, or the numbers of its faults."""
    try:
        return read_records(root, commit)
    except UnsoundStoreError as unsound:
        return unsound.findings, unsound.changes


@HISTORIES
@given(studies(), st.data())
def test_a_commit_answers_like_a_store_that_never_grew(made: Study, data: st.DataObject) -> None:
    """Commit the files in parts, and compare each commit with a folder of only its files."""
    whole = grown(made)
    compare_commits(whole, data.draw(st.lists(st.integers(0, len(whole)), max_size=3)))


def test_each_file_in_a_commit_of_its_own() -> None:
    """Compare the commits of a small study, of which some hold a store that is not sound yet."""
    made = Study()
    idea(made, "idea")
    frame(made, "frame", "idea")
    request(made, "request", "frame", "accepted")
    attempt(made, "attempt", "request")
    outcome(made, "outcome", "attempt", None)
    whole = grown(made)
    compare_commits(whole, range(1, len(whole)))


def compare_commits(whole: list[tuple[str, bytes]], places: Iterable[int]) -> None:
    """Commit files up to each place, and compare each commit with a folder of only its files."""
    cuts = sorted(places)
    with tempfile.TemporaryDirectory() as folder:
        repository = Repository(Path(folder) / "repository")
        commits: list[tuple[str, int]] = []
        for start, end in pairwise([0, *cuts, len(whole)]):
            for path, content in whole[start:end]:
                put(repository.store, path, content)
            commits.append((repository.commit(), end))
        for commit, end in commits:
            alone = Path(folder) / commit
            alone.mkdir()
            for path, content in whole[:end]:
                put(alone, path, content)
            expected = records_or_faults(alone)
            if isinstance(expected, Records):
                expected = Records(expected.nodes, expected.edges, commit)
            assert records_or_faults(repository.store, commit) == expected
