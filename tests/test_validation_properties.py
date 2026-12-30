# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — properties of the check of a store
"""Hold the check of a store to properties over drawn damage and drawn graphs."""

from __future__ import annotations

import tempfile
from itertools import product
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir
from probantia_admission.payload import Hypothesis
from probantia_admission.record import record_sha256

from probantia_registry.validation import validate_store
from study_records import Study, study

# Hypothesis keeps its character tables in a directory; the ignored tool cache holds it, not the public tree.
set_hypothesis_home_dir(Path(__file__).resolve().parents[1] / ".tool-cache/hypothesis")
#: No example database: a failure prints the example, and nothing depends on an earlier run.
PROFILE = settings(database=None, deadline=None, max_examples=60)
PLACES = range(6)
ARROWS = [pair for pair in product(PLACES, PLACES) if pair[0] != pair[1]]


@PROFILE
@given(st.data())
def test_no_changed_byte_goes_unnoticed(data: st.DataObject) -> None:
    """Change one byte of one file of a sound store, or cut the file, and find something."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        study().lay(root)
        files = sorted(root.glob("*/*"))
        file = data.draw(st.sampled_from(files))
        content = file.read_bytes()
        at = data.draw(st.integers(0, len(content) - 1))
        byte = data.draw(st.integers(0, 255).filter(lambda one: one != content[at]))
        changed = data.draw(
            st.sampled_from([content[:at], content[:at] + bytes([byte]) + content[at + 1 :]])
        )
        file.write_bytes(changed)
        record = f"{file.parent.name}/{file.name.removesuffix('.sha256')}"
        reasons = {one.reason for one in validate_store(root).findings if one.path == record}
        sidecar = file.name.endswith(".sha256")
        assert ("wrong_sidecar" if sidecar else "name_is_not_digest") in reasons


def _reaches(arrows: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """Return every pair of which the first leads to the second, by repeated joining."""
    known = set(arrows)
    while True:
        longer = {(start, end) for start, way in known for on, end in known if way == on}
        if longer <= known:
            return known
        known |= longer


@PROFILE
@given(st.sets(st.sampled_from(ARROWS), max_size=14))
def test_exactly_the_edges_on_a_cycle_are_named(arrows: set[tuple[int, int]]) -> None:
    """Compare the named edges with all pairs that lead to each other in a small graph."""
    whole = Study()
    for number in PLACES:
        whole.add(f"{number}", Hypothesis(f"Idea {number}.", "One model.", "A review."))
    paths = {
        (start, end): f"edge/{record_sha256(whole.join('supersedes', f'{start}', f'{end}'))}.json"
        for start, end in arrows
    }
    with tempfile.TemporaryDirectory() as folder:
        whole.lay(Path(folder))
        found = validate_store(Path(folder)).findings
    assert {one.reason for one in found} <= {"edge_on_cycle"}
    back = _reaches(arrows)
    assert {one.path for one in found} == {
        path for (start, end), path in paths.items() if (end, start) in back
    }
