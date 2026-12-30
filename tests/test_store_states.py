# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — states of a store
"""Write, damage and mend a store in any order, and compare every reading with a model of its files."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir
from hypothesis.stateful import (
    RuleBasedStateMachine,
    invariant,
    rule,
    run_state_machine_as_test,
)

from probantia_registry.findings import StoreError
from probantia_registry.store import Store
from study_records import digest

# Hypothesis keeps its character tables in a directory; the ignored tool cache holds it, not the public tree.
set_hypothesis_home_dir(Path(__file__).resolve().parents[1] / ".tool-cache/hypothesis")
CONTENTS = [b"", b"one", b"two", b"three"]
CONTENT = st.sampled_from(CONTENTS)


class StoreStates(RuleBasedStateMachine):
    """A store of received bytes beside a model: what lies under each name and in each sidecar."""

    def __init__(self) -> None:
        super().__init__()
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.store = Store(self.root)
        self.files: dict[str, bytes] = {}

    def teardown(self) -> None:
        """Remove the folder of this example."""
        self.folder.cleanup()

    def expected(self, data: bytes) -> dict[str, bytes]:
        """Return the two files that a sound writing of the bytes leaves."""
        name = digest(data)
        return {name: data, f"{name}.sha256": f"{name}  {name}\n".encode()}

    @rule(data=CONTENT)
    def write(self, data: bytes) -> None:
        """Store bytes; the model says whether that is new, completes something or is refused."""
        sound = self.expected(data)
        there = [name for name in sound if name in self.files]
        wrong = [name for name in there if self.files[name] != sound[name]]
        try:
            state = self.store.write_original(data, digest(data)).state
        except StoreError as error:
            assert wrong
            sidecar = wrong[0].endswith(".sha256")
            assert error.reason == ("wrong_sidecar" if sidecar else "name_is_not_digest")
            return
        assert not wrong
        file_is_new = digest(data) not in there
        assert state == ("stored" if file_is_new else ("found" if len(there) == 2 else "completed"))
        self.files |= sound

    @rule(data=CONTENT, ending=st.sampled_from(["", ".sha256"]), other=CONTENT)
    def overwrite(self, data: bytes, ending: str, other: bytes) -> None:
        """Put other bytes under a name, as a program that ignores the store could."""
        name = digest(data) + ending
        if name in self.files:
            (self.root / "original" / name).write_bytes(other)
            self.files[name] = other

    @rule(data=CONTENT, ending=st.sampled_from(["", ".sha256"]))
    def remove(self, data: bytes, ending: str) -> None:
        """Remove one file, as an interrupted copy could."""
        name = digest(data) + ending
        if self.files.pop(name, None) is not None:
            (self.root / "original" / name).unlink()

    @invariant()
    def reading_agrees_with_the_model(self) -> None:
        """Return bytes only when both files are the ones that a sound writing leaves."""
        for data in CONTENTS:
            sound = self.expected(data)
            name = digest(data)
            held = {one: self.files[one] for one in sound if one in self.files}
            try:
                found = self.store.read("original", name)
            except FileNotFoundError:
                assert name not in held
            except StoreError as error:
                if held.get(name) != data:
                    assert error.reason == "name_is_not_digest"
                else:
                    missing = f"{name}.sha256" not in held
                    assert error.reason == ("missing_sidecar" if missing else "wrong_sidecar")
            else:
                assert found == data and held == sound

    @invariant()
    def the_folder_holds_only_the_files_of_the_model(self) -> None:
        """Leave no other file behind, whatever happened."""
        found = {one.name: one.read_bytes() for one in self.root.glob("original/*")}
        assert found == self.files


def test_a_store_in_any_order() -> None:
    """Follow one known order that meets every answer, then orders drawn at random."""
    known = StoreStates()
    one, two = CONTENTS[1:3]
    steps: tuple[Callable[[], object], ...] = (
        lambda: known.write(one),  # new
        lambda: known.write(one),  # there already
        lambda: known.remove(one, ".sha256"),
        lambda: known.write(one),  # completes the pair
        lambda: known.overwrite(one, ".sha256", two),
        lambda: known.write(one),  # refused for the sidecar
        lambda: known.overwrite(one, "", two),
        lambda: known.write(one),  # refused for the file
        lambda: known.remove(one, ""),
        lambda: known.remove(one, ""),  # nothing is left to remove
        lambda: known.overwrite(two, "", one),  # nor to overwrite
    )
    for step in steps:
        step()
        known.reading_agrees_with_the_model()
        known.the_folder_holds_only_the_files_of_the_model()
    known.teardown()
    # The class that the library makes for this names the library's file as the place of the test.
    drawn = settings(database=None, deadline=None, max_examples=30, stateful_step_count=12)
    run_state_machine_as_test(StoreStates, settings=drawn)
