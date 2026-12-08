# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — declared design tests
"""Describe the declared design from the packaged descriptor, and refuse a descriptor that says more."""

from __future__ import annotations

import io
import json
import tomllib
from pathlib import Path
from typing import Any

import pytest

from documentation_policy import CONCEPT_DOI as DOCUMENTED_DOI
from probantia_registry import __version__, describe
from probantia_registry.describe import CONCEPT_DOI, DISTRIBUTION, REPOSITORY, DescriptorError, main

ROOT = Path(__file__).resolve().parents[1]
PACKAGED = ROOT / "src/probantia_registry/descriptor.json"


def _descriptor(**change: object) -> bytes:
    value: dict[str, Any] = json.loads(PACKAGED.read_text(encoding="utf-8"))
    value.update(change)
    return json.dumps(value).encode("utf-8")


def test_the_packaged_descriptor_is_the_repository_descriptor() -> None:
    """Ship the repository descriptor byte for byte, under the names the repository declares."""
    assert PACKAGED.read_bytes() == (ROOT / "repository-domain.json").read_bytes()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert (DISTRIBUTION, __version__) == (project["name"], project["version"])
    assert REPOSITORY == json.loads(PACKAGED.read_text(encoding="utf-8"))["repository_name"]
    assert CONCEPT_DOI == DOCUMENTED_DOI


def test_the_description_names_the_design_and_claims_nothing() -> None:
    """Describe the declared design with no capability and no claim."""
    report = describe.describe(PACKAGED.read_bytes())
    assert report["repository"] == "PROBANTIA-REGISTRY"
    assert report["evidence_maturity"] == "architecture_only"
    assert report["capabilities"] == [] and report["claims"] == []
    assert report["planned_owned_schema_ids"] == [
        "probantia_registry.record_node.v1",
        "probantia_registry.freeze_chain.v1",
        "probantia_registry.attempt_index.v1",
        "probantia_registry.disposition_event.v1",
        "probantia_registry.intake_provenance.v1",
        "probantia_registry.roster.v1",
        "probantia_registry.public_projection.v1",
    ]
    assert report["concept_doi"] == CONCEPT_DOI
    assert "implements no capability" in str(report["statement"])


@pytest.mark.parametrize(
    "data",
    [b"{", b'{"a": 1, "a": 2}', b'{"a": 1.5}', b"[]", b"\xef\xbb\xbf{}"],
)
def test_a_descriptor_that_is_not_one_strict_object_is_refused(data: bytes) -> None:
    """Refuse malformed, duplicated, float-carrying, non-object or byte-order-marked documents."""
    with pytest.raises(DescriptorError) as refused:
        describe.describe(data)
    assert (refused.value.code, refused.value.exit_code) in {
        ("descriptor_not_strict_json", 2),
        ("descriptor_not_selected", 2),
    }


@pytest.mark.parametrize(
    "change",
    [
        {"repository_name": "PROBANTIA-OTHER"},
        {"evidence_maturity": "computational_prototype"},
        {"capabilities": [{"capability_id": "x"}]},
        {"qualified_owned_schema_ids": ["x"]},
        {"claims": ["x"]},
        {"planned_owned_schema_ids": "x"},
        {"planned_owned_schema_ids": [1]},
        {"lifecycle": 1},
        {"public_remote": None},
    ],
)
def test_a_descriptor_that_says_more_or_other_is_refused(change: dict[str, object]) -> None:
    """Refuse another repository, a capability, a qualified schema, a claim or a wrongly typed field."""
    with pytest.raises(DescriptorError) as refused:
        describe.describe(_descriptor(**change))
    assert (refused.value.code, refused.value.exit_code) == ("descriptor_not_selected", 2)


def _run(arguments: list[str]) -> tuple[int, str]:
    stream = io.StringIO()
    code = main(arguments, output=stream)
    return code, stream.getvalue()


def test_the_command_describes_and_refuses_with_its_exit_codes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exit 0 described, 2 refused, 3 unavailable, 4 invalid; help exits zero."""
    code, text = _run([])
    assert code == 0 and json.loads(text)["status"] == "described"
    for flag in ("--help", "-h"):
        code, text = _run([flag])
        assert code == 0 and text.startswith("usage: probantia-registry describe\n")
    assert _run(["now"]) == (
        4,
        json.dumps({"code": "invalid_arguments", "status": "invalid_invocation"}) + "\n",
    )
    monkeypatch.setattr(describe, "_packaged", lambda: b"[]")
    code, text = _run([])
    assert (code, json.loads(text)) == (2, {"code": "descriptor_not_selected", "status": "refused"})


def test_an_unreadable_packaged_descriptor_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report the packaged descriptor as unavailable when it cannot be read."""

    class _Missing:
        def joinpath(self, name: str) -> _Missing:
            return self

        def read_bytes(self) -> bytes:
            raise FileNotFoundError("descriptor.json")

    monkeypatch.setattr("importlib.resources.files", lambda package: _Missing())
    code, text = _run([])
    assert (code, json.loads(text)) == (
        3,
        {"code": "descriptor_unavailable", "status": "unavailable"},
    )


def test_a_failing_destination_is_unavailable() -> None:
    """Return 3 or higher when the report cannot be written."""
    closed = io.StringIO()
    closed.close()
    assert main([], output=closed) == 3
    assert main(["now"], output=closed) == 4
