# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — drawn stores for the tests of the answers
"""Draw sound stores, read them as plain files, and say which end of an edge rests on the other."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir
from probantia_admission.payload import DispositionKind, DomainAnswer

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
from study_records import Study

# Hypothesis keeps its character tables in a directory; the ignored tool cache holds it, not the public tree.
set_hypothesis_home_dir(Path(__file__).resolve().parents[1] / ".tool-cache/hypothesis")
ANSWERS: tuple[DomainAnswer, ...] = ("accepted", "declined", "deferred")
DISPOSED: tuple[DispositionKind, ...] = ("withdrawn", "restored")
STATUSES = ("admitted", "refused", "pending", "not_submitted")
type Files = dict[str, dict[str, Any]]
#: The table of the reference page of the questions; a test of the pages compares both.
RESTING = {
    "The source rests on the target": (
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
    ),
    "The target rests on the source": ("frames", "produces"),
    "The edge carries nothing": (
        "costs",
        "disposes",
        "grants",
        "repairs",
        "reviews",
        "supersedes",
    ),
}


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
