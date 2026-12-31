# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the draft's schema
"""Hold the JSON Schema of a draft against the reader: the same drafts, and the rules it leaves."""

from __future__ import annotations

import json
from collections.abc import Callable
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from campaign_records import campaign
from graph_drafts import SCHEMA_ID, draft_of, write_draft
from probantia_registry.graph_draft import DraftError, read_draft
from study_records import Study, study

ROOT = Path(__file__).resolve().parents[1]
REVIEWED = ROOT / f"schemas/{SCHEMA_ID}.schema.json"
SCHEMA = json.loads(REVIEWED.read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)
FRAME = ("nodes", "frame", "payload")


def _at(draft: Any, place: tuple[str | int, ...]) -> Any:
    for step in place:
        draft = draft[step]
    return draft


def _put(place: tuple[str | int, ...], value: Any) -> Callable[[dict[str, Any]], None]:
    """Return a change that puts one value at a place of a draft."""

    def change(draft: dict[str, Any]) -> None:
        _at(draft, place[:-1])[place[-1]] = value

    return change


def _code(draft: dict[str, Any], folder: Path) -> str:
    """Return the code with which the reader refuses a draft beside the files of the study."""
    with pytest.raises(DraftError) as refused:
        read_draft(write_draft(folder, study(), draft))
    return refused.value.code


def test_the_schema_is_valid_and_shipped() -> None:
    """Ship the reviewed schema byte for byte under the name that a draft states."""
    Draft202012Validator.check_schema(SCHEMA)
    assert SCHEMA["$id"] == SCHEMA_ID
    shipped = resources.files("probantia_registry") / "schemas/graph_draft.v1.schema.json"
    assert shipped.read_bytes() == REVIEWED.read_bytes()


@pytest.mark.parametrize("make", [study, campaign])
def test_every_sound_draft_has_the_form(make: Callable[[], Study]) -> None:
    """Accept the drafts of every kind of node and edge."""
    assert VALIDATOR.is_valid(draft_of(make()))


@pytest.mark.parametrize(
    ("place", "value"),
    [
        (("schema_id",), "probantia_registry.graph_draft.v2"),
        (("more",), 1),
        (("nodes",), []),
        (("nodes", "Frame"), {"node_kind": "hypothesis", "payload": {}}),
        (("nodes", "f" * 64), {"node_kind": "hypothesis", "payload": {}}),
        (("nodes", "frame\n"), {"node_kind": "hypothesis", "payload": {}}),
        (("nodes", "frame"), "a frame"),
        (("nodes", "frame", "node_kind"), None),
        (("nodes", "frame", "artifact_identity"), {}),
        (FRAME, None),
        ((*FRAME, "text_sha256"), {"$node": "frame"}),
        ((*FRAME, "text_sha256"), {"$record": 1}),
        ((*FRAME, "text_sha256"), {"$record": "review", "$file": "plan.md"}),
        ((*FRAME, "text_sha256"), {"$file": "plan.md", "version": "0.1"}),
        ((*FRAME, "replay_capsule", "source_date_epoch"), 0.5),
        ((*FRAME, "verdict_sha256s"), [{"$": "a"}]),
        (("artifact_identity", "schema_id"), "probantia_admission.record_identity.v1"),
        (("artifact_identity", "author_role_id"), "somebody"),
        (("artifact_identity", "producer_commit_sha"), "0" * 41),
        (("artifact_identity", "producer_version"), "v1"),
        (("artifact_identity", "producer_distribution"), "Example"),
        (("edges",), {}),
        (("edges", 0), "frames"),
        (("edges", 0, "from"), 7),
        (("edges", 0, "to"), "A" * 64),
        (("edges", 0, "anchor_reference"), "a head"),
        (("edges", 0, "more"), 1),
        (("originals",), "plan.md"),
        (("originals",), [1]),
        (("originals",), ["plan.md", "plan.md"]),
    ],
)
def test_what_the_schema_refuses_the_reader_refuses(
    tmp_path: Path, place: tuple[str | int, ...], value: Any
) -> None:
    """Refuse the same drafts in both, for one change of a sound one."""
    draft = draft_of(study())
    _put(place, value)(draft)
    assert not VALIDATOR.is_valid(draft)
    assert _code(draft, tmp_path) != "file_unavailable"


@pytest.mark.parametrize(
    "member", ["artifact_identity", "edges", "nodes", "originals", "schema_id"]
)
def test_every_member_is_needed(tmp_path: Path, member: str) -> None:
    """Leave no member out, also not an empty one."""
    draft = draft_of(study())
    del draft[member]
    assert not VALIDATOR.is_valid(draft)
    assert _code(draft, tmp_path) == "missing_field"


@pytest.mark.parametrize(
    ("place", "value", "code"),
    [
        (("edges", 0, "to"), "nobody", "unknown_name"),
        (("edges", 0, "edge_kind"), "likes", "unknown_kind"),
        (("nodes", "frame", "node_kind"), "idea", "unknown_kind"),
        ((*FRAME, "text_sha256"), "the text", "invalid_value"),
        ((*FRAME, "text_sha256"), {"$record": "nobody"}, "unknown_name"),
        ((*FRAME, "text_sha256"), {"$file": "../plan.md"}, "path_outside"),
        ((*FRAME, "text_sha256"), {"$record": "freeze"}, "names_in_a_circle"),
    ],
)
def test_what_the_schema_leaves_to_the_reader(
    tmp_path: Path, place: tuple[str | int, ...], value: Any, code: str
) -> None:
    """Accept by the schema what no look at one value can judge, as the page says."""
    draft = draft_of(study())
    _put(place, value)(draft)
    assert VALIDATOR.is_valid(draft)
    assert _code(draft, tmp_path) == code
