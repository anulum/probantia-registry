# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — random drafts
"""Shuffle random graphs, resolve their names and hold the result against a rule of its own."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir
from probantia_admission.payload import (
    FreezeRecord,
    FrozenItem,
    Hypothesis,
    NodePayload,
    ProtocolFrame,
    ReplicationBundle,
)
from probantia_admission.record import record_bytes, record_sha256

from campaign_records import CAPSULE, ROLES
from graph_drafts import draft_of, name_of
from probantia_registry.graph_draft import DraftError, read_draft
from study_records import Study, digest

# Hypothesis keeps its character tables in a directory; the ignored tool cache holds it, not the public tree.
set_hypothesis_home_dir(Path(__file__).resolve().parents[1] / ".tool-cache/hypothesis")
#: No example database: a failure prints the example, and nothing depends on an earlier run.
PROFILE = settings(database=None, deadline=None, max_examples=60)


def _made(kinds: list[int], picks: list[int]) -> Study:
    """Return a study in which each record names earlier ones, as the numbers choose them."""
    study = Study()
    frame = study.add("0", ProtocolFrame("0.1", digest("text"), digest("choices"), (), CAPSULE))
    freezes: list[str] = []
    members = [frame]
    for at, (kind, pick) in enumerate(zip(kinds, picks, strict=True), 1):
        payload: NodePayload = Hypothesis(f"Idea {at}.", "One model.", "A review.")
        if kind == 1:
            previous = freezes[pick % len(freezes)] if freezes and pick % 3 else None
            items = (FrozenItem("plan", digest(f"plan {at}")),)
            payload = FreezeRecord(frame, previous, items, digest("word"), ROLES)
        elif kind == 2:
            chosen = tuple(sorted({members[pick % len(members)], members[pick * 7 % len(members)]}))
            payload = ReplicationBundle(chosen, digest(f"environment {at}"), None)
        sha256 = study.add(str(at), payload)
        if kind == 1:
            freezes.append(sha256)
            members.append(sha256)
    return study


@st.composite
def studies(draw: st.DrawFn) -> Study:
    """Draw a study of up to thirty records that name each other."""
    kinds = draw(st.lists(st.integers(0, 2), max_size=30))
    picks = draw(st.lists(st.integers(0, 1000), min_size=len(kinds), max_size=len(kinds)))
    return _made(kinds, picks)


def _read(draft: dict[str, Any]) -> Any:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "draft.json")
        path.write_text(json.dumps(draft), encoding="utf-8")
        return read_draft(path)


@PROFILE
@given(studies(), st.randoms(use_true_random=False))
def test_the_order_in_a_draft_says_nothing(study: Study, chance: Any) -> None:
    """Give every record the digest that it has when its author makes one after the other."""
    draft = draft_of(study)
    names = list(draft["nodes"])
    chance.shuffle(names)
    made = _read({**draft, "nodes": {name: draft["nodes"][name] for name in names}})
    assert {name: record_sha256(node) for name, node in made.nodes.items()} == {
        name_of(title): study.sha(title) for title in study.nodes
    }
    seen: set[str] = set()
    known = {record_sha256(node) for node in made.nodes.values()}
    for node in made.nodes.values():
        text = record_bytes(node).decode()
        assert {one for one in known if one in text} <= seen
        seen.add(record_sha256(node))


@PROFILE
@given(st.integers(1, 12), st.integers(0, 11), st.randoms(use_true_random=False))
def test_a_circle_is_found_wherever_it_lies(length: int, back: int, chance: Any) -> None:
    """Close a chain of freezes at one of its members, and leave every other chain alone."""
    study = _made([1] * length, [0] * length)
    draft = draft_of(study)
    for at in range(1, length + 1):
        payload = draft["nodes"][str(at)]["payload"]
        payload["previous_freeze_sha256"] = {"$record": str(at - 1)} if at > 1 else None
    closed = back % length + 1
    draft["nodes"]["1"]["payload"]["previous_freeze_sha256"] = {"$record": str(closed)}
    names = list(draft["nodes"])
    chance.shuffle(names)
    with pytest.raises(DraftError) as refused:
        _read({**draft, "nodes": {name: draft["nodes"][name] for name in names}})
    circle = [str(at) for at in range(1, closed + 1)]
    assert (refused.value.code, refused.value.where) == (
        "names_in_a_circle",
        f"nodes.{min(circle)}",
    )
