# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of what a record rests on
"""Ask on what a record rests and what rests on it, and compare with answers written by hand."""

from __future__ import annotations

import json
import tempfile
from collections.abc import Iterable
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis.configuration import set_hypothesis_home_dir

from campaign_records import campaign, dispose
from probantia_registry.answers import SupportAnswer
from probantia_registry.questions import QuestionError, Questions
from probantia_registry.records import Records, read_records
from study_records import RECEIVED, Study, digest, study
from test_question_properties import files, studies

# Hypothesis keeps its character tables in a directory; the ignored tool cache holds it, not the public tree.
set_hypothesis_home_dir(Path(__file__).resolve().parents[1] / ".tool-cache/hypothesis")
#: No example database: a failure prints the example, and nothing depends on an earlier run.
PROFILE = settings(database=None, deadline=None, max_examples=60)
ROOT = Path(__file__).resolve().parents[1]
#: What each record of the study rests on directly, by hand from its description.
STUDY = {
    "idea": {"domain idea"},
    "frame": {"idea", "domain freeze"},
    "first freeze": {"frame"},
    "freeze": {"frame", "first freeze"},
    "forecast": {"frame"},
    "request": {"frame"},
    "answer": {"request"},
    "opening": {"forecast"},
    "attempt": {"request"},
    "outcome": {"attempt", "opening"},
    "derived outcome": {"attempt", "opening", "outcome"},
    "verdict": {"attempt"},
    "score": {"outcome"},
    "refusal": {"attempt"},
    "admission": {"attempt"},
    "waiting": {"score"},
    "proposal": {"admission"},
    "decision": {"proposal"},
    "bundle": {"frame", "outcome"},
}


def asked(made: Study, sha256: str) -> SupportAnswer:
    """Return the answer about a digest from the records of a study."""
    nodes = {made.sha(name): node for name, node in made.nodes.items()}
    edges = {str(at): edge for at, edge in enumerate(made.edges)}
    return Questions(Records(nodes, edges)).support(sha256)


def names(made: Study, entries: Iterable[Any]) -> set[str]:
    """Return the names in the study of the records of some entries."""
    known = {made.sha(name): name for name in made.nodes}
    return {known[entry.sha256] for entry in entries}


def reached(start: str, steps: dict[str, set[str]]) -> set[str]:
    """Return everything to which steps lead from one name, without the name itself."""
    found: set[str] = set()
    left = [start]
    while left:
        new = steps.get(left.pop(), set()) - found
        found |= new
        left += new
    return found


@pytest.mark.parametrize("name", sorted(study().nodes))
def test_every_kind_rests_on_what_its_edges_say(name: str) -> None:
    """Go through a study with all kinds of node and edge, and find both sides of each record."""
    made = study()
    turned = {below: {one for one in STUDY if below in STUDY[one]} for below in made.nodes}
    answer = asked(made, made.sha(name))
    assert names(made, answer.records) == {name}
    below, above = reached(name, STUDY), reached(name, turned)
    assert (names(made, answer.rests_on), names(made, answer.supports)) == (below, above)
    shown = {name, *below, *above}
    known = {made.sha(one): one for one in made.nodes}
    assert {(known[one.record], known[one.rests_on]) for one in answer.joins} == {
        (one, lower) for one in shown for lower in STUDY.get(one, ()) if lower in shown
    }
    assert [one.kind for one in answer.records] == [made.nodes[name].payload.kind]


def test_a_join_that_a_record_states_needs_no_edge() -> None:
    """Follow the fields of the records alone, and lose only the joins that no record states."""
    made = study()
    whole = asked(made, made.sha("decision"))
    made.edges = []
    alone = asked(made, made.sha("decision"))
    assert names(made, alone.rests_on) == {"proposal", "admission"}
    assert names(made, whole.rests_on) > names(made, alone.rests_on)
    assert {one.kind for one in asked(made, made.sha("freeze")).joins} == {"chains", "freezes"}
    assert names(made, asked(made, made.sha("opening")).supports) == {
        "outcome",
        "derived outcome",
        "bundle",
    }


def test_an_undone_result_leads_to_the_decision_about_the_model() -> None:
    """Follow an outcome of the campaign up to two proposals, and down to its hypothesis."""
    made = campaign()
    answer = asked(made, made.sha("refuted outcome"))
    assert names(made, answer.rests_on) == {
        "refuted",
        "sweep",
        "late sweep",
        "first frame",
        "second frame",
        "first idea",
    }
    assert names(made, answer.supports) == {
        "refuted mean",
        "refuted score",
        "refusal",
        "repair",
        "proposal",
        "later proposal",
        "rejection",
    }
    [rejection] = [one for one in answer.supports if one.sha256 == made.sha("rejection")]
    assert [one.disposition for one in rejection.dispositions] == ["withdrawn"]
    assert answer.dispositions == ()


def test_what_is_said_about_a_record_carries_nothing() -> None:
    """Leave versions, reviews, costs, grants, repairs and withdrawals out of both sides."""
    made = campaign()
    frame = asked(made, made.sha("first frame"))
    beside = {"second frame", "forecasts review", "sweep hours", "freeze withdrawal"}
    assert not beside & names(made, (*frame.rests_on, *frame.supports))
    repair = asked(made, made.sha("repair"))
    assert "refusal" not in names(made, repair.rests_on)
    assert {one.kind for one in repair.joins}.isdisjoint(
        {"costs", "disposes", "grants", "repairs", "reviews", "supersedes"}
    )


def test_a_file_is_asked_about_by_its_digest() -> None:
    """Begin at every record that states the digest, and show what was said about the file."""
    made = study()
    answer = asked(made, digest(RECEIVED))
    assert names(made, answer.records) == {"attempt", "refusal", "admission", "no submission"}
    assert names(made, answer.rests_on) == reached("attempt", STUDY)
    assert names(made, answer.supports) == {
        "outcome",
        "derived outcome",
        "verdict",
        "score",
        "waiting",
        "proposal",
        "decision",
        "bundle",
    }
    made = campaign()
    plan = digest("first freeze plan")
    answer = asked(made, plan)
    assert (answer.asked, names(made, answer.records)) == (plan, {"first freeze"})
    [said] = answer.dispositions
    assert (said.sha256, said.disposition) == (made.sha("loose withdrawal"), "withdrawn")


def test_a_withdrawn_record_keeps_its_place() -> None:
    """Show every withdrawal and restoration of a record on both sides, in the order of time."""
    made = campaign()
    attempt = asked(made, made.sha("refuted"))
    [verdict] = [one for one in attempt.supports if one.sha256 == made.sha("against it")]
    said = [(one.disposition, one.effective_utc) for one in verdict.dispositions]
    assert said == [("withdrawn", "2026-12-27T14:00:00Z"), ("restored", "2026-12-27T15:00:00Z")]
    itself = asked(made, made.sha("against it"))
    assert itself.dispositions == verdict.dispositions == itself.records[0].dispositions


def test_a_digest_that_nothing_states_is_unknown() -> None:
    """Refuse a digest that is no node and stands in none, also when only a withdrawal is about it."""
    made = study()
    dispose(made, "gone", digest("only withdrawn"), "withdrawn", "14")
    for sha256 in (digest("nothing"), digest("only withdrawn"), "", "0" * 64):
        with pytest.raises(QuestionError) as refused:
            asked(made, sha256)
        assert refused.value.code == "unknown_record"


def _table() -> dict[str, str]:
    """Return which end of each kind of edge rests on the other, from the page."""
    page = (ROOT / "docs/api/questions.md").read_text(encoding="utf-8")
    table: dict[str, str] = {}
    for row in page.splitlines():
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        if len(cells) == 2 and cells[0].startswith("The ") and cells[1].startswith("`"):
            for kind in cells[1].replace("`", "").split(", "):
                table[kind] = cells[0]
    return table


def _pairs(plain: dict[str, dict[str, Any]]) -> set[tuple[str, str]]:
    """Return which record rests on which, from the plain files and the table of the page."""
    table, found = _table(), set[tuple[str, str]]()
    for sha256, one in plain.items():
        if "edge_kind" in one:
            ends = (one["from_sha256"], one["to_sha256"])
            says = table[one["edge_kind"]]
            if says != "The edge carries nothing":
                found.add(ends if says == "The source rests on the target" else ends[::-1])
        for named in _named(one.get("node_kind"), one.get("payload", {})):
            found.add((sha256, named))
    return found


def _named(kind: str | None, payload: dict[str, Any]) -> Iterable[str]:
    """Yield the nodes on which a payload says that it rests."""
    for member in ("frame_sha256", "previous_freeze_sha256", "forecast_sha256", "request_sha256"):
        if kind != "frame_review" and payload.get(member):
            yield payload[member]
    for member in ("proposal_sha256", "opening_record_sha256"):
        if payload.get(member):
            yield payload[member]
    yield from payload.get("admitted_receipt_sha256s", ())
    yield from payload.get("member_sha256s", ())
    for said in payload.get("observation_basis", ()):
        yield from (cited["outcome_sha256"] for cited in said["derived_from"])


@PROFILE
@given(studies())
def test_both_sides_are_what_the_page_says(made: Study) -> None:
    """Compare every answer in drawn stores with repeated steps over the plain files."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        made.lay(root)
        records = read_records(root)
        plain = files(root)
    pairs = _pairs(plain)
    questions = Questions(records)
    lower: dict[str, set[str]] = {}
    upper: dict[str, set[str]] = {}
    for one, other in pairs:
        lower.setdefault(one, set()).add(other)
        upper.setdefault(other, set()).add(one)
    for sha256 in records.nodes:
        answer = questions.support(sha256)
        below, above = reached(sha256, lower), reached(sha256, upper)
        assert [one.sha256 for one in answer.rests_on] == sorted(below - {sha256})
        assert [one.sha256 for one in answer.supports] == sorted(above - {sha256})
        shown = {sha256, *below, *above}
        assert {(one.record, one.rests_on) for one in answer.joins} == {
            pair for pair in pairs if set(pair) <= shown
        }


def test_the_page_places_every_kind_of_edge_once() -> None:
    """Name each kind of edge that the record package knows in exactly one row."""
    schema = resources.files("probantia_admission") / "schemas/record_identity.v1.schema.json"
    known: list[str] = json.loads(schema.read_bytes())["$defs"]["edge"]["properties"]["edge_kind"][
        "enum"
    ]
    assert sorted(_table()) == sorted(known)
