# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — declared state tests
"""Describe the declared state from the packaged descriptor, and refuse a descriptor that says more."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import pytest

import probantia_registry
from probantia_registry import describe
from probantia_registry.describe import CONCEPT_DOI, DescriptorError, main

PACKAGED = Path(describe.__file__).with_name("descriptor.json")


def _descriptor(**change: object) -> bytes:
    value: dict[str, Any] = json.loads(PACKAGED.read_text(encoding="utf-8"))
    value.update(change)
    return json.dumps(value).encode("utf-8")


def test_the_description_names_the_capabilities_and_claims_nothing() -> None:
    """Describe the declared state with its capabilities, the schema of a draft and no claim."""
    report = describe.describe(PACKAGED.read_bytes())
    assert report["repository"] == "PROBANTIA-REGISTRY"
    assert report["evidence_maturity"] == "computational_prototype"
    assert report["capabilities"] == [
        "append-only-history",
        "evidence-graph",
        "record-queries",
        "record-store",
        "registration-order",
        "store-validation",
    ]
    assert report["claims"] == []
    assert report["qualified_owned_schema_ids"] == ["probantia_registry.graph_draft.v1"]
    assert report["planned_owned_schema_ids"] == [
        "probantia_registry.record_node.v1",
        "probantia_registry.freeze_chain.v1",
        "probantia_registry.attempt_index.v1",
        "probantia_registry.disposition_event.v1",
        "probantia_registry.intake_provenance.v1",
        "probantia_registry.roster.v1",
        "probantia_registry.public_projection.v1",
        "probantia_registry.graph_draft.v1",
    ]
    assert report["concept_doi"] == CONCEPT_DOI
    assert "no list of what must be there" in str(report["statement"])
    assert "makes no claim" in str(report["statement"])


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
        {"evidence_maturity": "architecture_only"},
        {"evidence_maturity": "qualified"},
        {"capabilities": []},
        {"capabilities": None},
        {"capabilities": ["record-store"]},
        {"capabilities": [{"capability_id": "x"}]},
        {"capabilities": [{"capability_id": name} for name in reversed(describe.CAPABILITIES)]},
        {"capabilities": [{"capability_id": name} for name in describe.CAPABILITIES[1:]]},
        {"capabilities": [{"capability_id": name} for name in (*describe.CAPABILITIES, "x")]},
        {"qualified_owned_schema_ids": ["x"]},
        {"claims": ["x"]},
        {"planned_owned_schema_ids": "x"},
        {"planned_owned_schema_ids": [1]},
        {"lifecycle": 1},
        {"public_remote": None},
    ],
)
def test_a_descriptor_that_says_more_or_other_is_refused(change: dict[str, object]) -> None:
    """Refuse another repository, maturity or capability, a schema, a claim or a wrongly typed field."""
    with pytest.raises(DescriptorError) as refused:
        describe.describe(_descriptor(**change))
    assert (refused.value.code, refused.value.exit_code) == ("descriptor_not_selected", 2)


def _run(arguments: list[str]) -> tuple[int, str]:
    stream = io.StringIO()
    code = main(arguments, output=stream)
    return code, stream.getvalue()


def test_the_command_describes_and_refuses_with_its_exit_codes() -> None:
    """Exit 0 when described and 4 for an invalid invocation; help exits zero."""
    code, text = _run([])
    assert code == 0 and json.loads(text)["status"] == "described"
    for flag in ("--help", "-h"):
        code, text = _run([flag])
        assert code == 0 and text.startswith("usage: probantia-registry describe\n")
    assert _run(["now"]) == (
        4,
        json.dumps({"code": "invalid_arguments", "status": "invalid_invocation"}) + "\n",
    )


@pytest.mark.parametrize(
    ("content", "code", "status"),
    [
        (None, {"code": "descriptor_unavailable", "status": "unavailable"}, 3),
        (b"not JSON", {"code": "descriptor_not_strict_json", "status": "refused"}, 2),
        (b"[]", {"code": "descriptor_not_selected", "status": "refused"}, 2),
    ],
)
def test_a_package_without_its_descriptor(
    tmp_path: Path, content: bytes | None, code: dict[str, str], status: int
) -> None:
    """Report a package directory without a descriptor as unavailable and refuse a wrong one."""
    if content is not None:
        (tmp_path / "descriptor.json").write_bytes(content)
    stream = io.StringIO()
    result = main([], output=stream, package=tmp_path)
    assert (result, json.loads(stream.getvalue())) == (status, code)


def test_a_failing_destination_is_unavailable() -> None:
    """Return 3 or higher when the report cannot be written."""
    closed = io.StringIO()
    closed.close()
    assert main([], output=closed) == 3
    assert main(["now"], output=closed) == 4


def test_a_refusal_crosses_to_another_process() -> None:
    """Keep the code and the exit code when a process of a pool refuses a descriptor."""
    with ProcessPoolExecutor(1, get_context("spawn")) as pool:
        there = pool.submit(describe.describe, b"{").exception(timeout=300)
    assert isinstance(there, DescriptorError)
    assert (there.code, there.exit_code) == ("descriptor_not_strict_json", 2)
    assert str(there) == there.code


def test_the_main_function_takes_the_arguments_and_the_output_of_its_process() -> None:
    """Call it in a real process without an argument, as the entry point of a console script does."""
    called = subprocess.run(
        [
            sys.executable,
            "-c",
            "import probantia_registry.describe as m; raise SystemExit(m.main())",
            "-h",
        ],
        env={**os.environ, "PYTHONPATH": str(Path(probantia_registry.__file__).parents[1])},
        capture_output=True,
        text=True,
        check=False,
    )
    assert (called.returncode, called.stderr) == (0, "")
    assert called.stdout.startswith("usage: ")
