# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — real metadata API and CLI contracts
"""Exercise actual selected metadata through the library and subprocess command."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import get_args

import pytest
from jsonschema import Draft202012Validator

from check_repository_metadata import (
    CAPABILITIES,
    PLANNED_OWNED_SCHEMA_IDS,
    SCOPE,
    capability_invariant_issues,
    main,
    repository_schema,
    validate_repository_metadata,
)
from declared_dependencies import DECLARED
from documentation_policy import CONCEPT_DOI as DOCUMENTED_DOI
from probantia_registry import __version__, describe
from probantia_registry.describe import CONCEPT_DOI, DISTRIBUTION, REPOSITORY
from probantia_registry.event_reference import EVENT_KINDS
from probantia_registry.findings import REASONS, HistoryCode
from probantia_registry.graph_draft import DraftCode
from probantia_registry.history import CHANGE_REASONS

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools" / "check_repository_metadata.py"
INPUTS = (
    "repository-domain.json",
    "schemas/repository-domain.schema.json",
    "requirements-dev.txt",
    "pyproject.toml",
    "CITATION.cff",
    "codemeta.json",
)


#: A capability entry of the selected shape that this repository does not declare.
SAMPLE_CAPABILITY = {
    "capability_id": "example-capability",
    "evidence": {
        "coverage_scope": "src/probantia_registry",
        "test_modules": ["tests/test_describe.py"],
        "validation_anchor": "example-capability",
    },
    "maturity": "computational_prototype",
    "module": "probantia_registry.describe",
    "public_entry_points": ["main"],
    "schema_ids_qualified": [],
}


@pytest.fixture
def candidate(tmp_path: Path) -> Path:
    """Copy only the actual consumed metadata inputs to an owned candidate."""
    for name in INPUTS:
        destination = tmp_path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((ROOT / name).read_bytes())
    return tmp_path


def _invoke(
    root: Path, *arguments: str, json_output: bool = True
) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        "-m",
        "coverage",
        "run",
        "--branch",
        "--parallel-mode",
        "--source=tools",
        str(SOURCE),
        "--root",
        str(root),
    ]
    if json_output:
        command.append("--json")
    command.extend(arguments)
    return subprocess.run(
        command,
        cwd=ROOT,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def _report(result: subprocess.CompletedProcess[str], exit_code: int) -> dict[str, object]:
    assert result.returncode == exit_code, result.stderr
    report: dict[str, object] = json.loads(result.stdout)
    assert set(report) == {"gate", "scope", "status", "reasons"}
    assert report["gate"] == "repository_metadata"
    assert report["scope"] == SCOPE
    assert report["status"] == {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[exit_code]
    return report


def _api_report(root: Path, exit_code: int) -> dict[str, object]:
    report = validate_repository_metadata(root)
    assert report.exit_code == exit_code
    return report.as_dict()


def test_actual_selected_repository_and_repeated_command_are_stable(candidate: Path) -> None:
    """Accept real selected inputs without rewriting them or implying domain success."""
    before = {name: (candidate / name).read_bytes() for name in INPUTS}
    first = _invoke(candidate)
    second = _invoke(candidate)
    assert first.stdout == second.stdout
    assert _report(first, 0)["reasons"] == []
    assert str(candidate) not in first.stdout
    assert {name: (candidate / name).read_bytes() for name in INPUTS} == before
    assert validate_repository_metadata(candidate).exit_code == 0
    Draft202012Validator(repository_schema()).validate(
        json.loads((candidate / INPUTS[0]).read_text())
    )


def test_schema_generation_is_valid_and_has_no_persistent_mutable_selection() -> None:
    """Reproduce the committed schema through the public generator and external checker."""
    supplied: dict[str, object] = json.loads((ROOT / INPUTS[1]).read_text())
    generated = repository_schema()
    Draft202012Validator.check_schema(generated)
    assert generated == supplied
    generated["title"] = "changed local object"
    assert repository_schema() == supplied


@pytest.mark.parametrize(
    ("path", "value", "invariants"),
    [
        ("repository_name", "another-project", []),
        ("owner_group", "another-group", []),
        ("lifecycle", "implemented_capability", []),
        ("lifecycle", "local_scaffold", []),
        ("public_remote", "https://github.com/anulum/another-project", []),
        ("public_remote", "https://github.com/anulum/PROBANTIA-REGISTRY", []),
        (
            "evidence_maturity",
            "qualified",
            ["maturity_capability_mismatch", "capability_maturity_exceeds_repository"],
        ),
        (
            "capabilities",
            ["run"],
            ["maturity_capability_mismatch", "qualified_schema_ids_not_union"],
        ),
        ("claims", ["equivalent"], []),
        (
            "qualified_owned_schema_ids",
            ["probantia_registry.case.v1"],
            ["qualified_schema_ids_not_union"],
        ),
        ("domain_runtime_dependencies", ["numpy"], []),
        ("planned_owned_schema_ids", [], []),
        ("planned_owned_schema_ids", list(PLANNED_OWNED_SCHEMA_IDS[:1]), []),
        ("planned_owned_schema_ids", list(PLANNED_OWNED_SCHEMA_IDS[1:]), []),
        ("planned_owned_schema_ids", list(reversed(PLANNED_OWNED_SCHEMA_IDS)), []),
        (
            "planned_owned_schema_ids",
            [*PLANNED_OWNED_SCHEMA_IDS[:-1], PLANNED_OWNED_SCHEMA_IDS[0]],
            [],
        ),
        ("validation_profile", {"id": "another-profile"}, []),
        ("tooling_python.actual_version", "3.12.0", []),
        ("tooling_python.design_baseline", "3.12", []),
        ("tooling_python.supported_range", ">=3.12", []),
        ("tooling_python.development_lock_sha256", "0" * 64, []),
        ("schema_id", "unselected-evidence-format", []),
        ("claims", None, []),
        (
            "capabilities",
            False,
            ["maturity_capability_mismatch", "qualified_schema_ids_not_union"],
        ),
        (
            "evidence_maturity",
            "architecture_only",
            ["maturity_capability_mismatch", "capability_maturity_exceeds_repository"],
        ),
        (
            "capabilities",
            [{**entry, "maturity": "qualified"} for entry in CAPABILITIES],
            ["capability_maturity_exceeds_repository"],
        ),
    ],
)
def test_each_selected_identity_claim_and_toolchain_boundary_refuses(
    candidate: Path, path: str, value: object, invariants: list[str]
) -> None:
    """Reject every independently changed field through the real public file API."""
    target = candidate / INPUTS[0]
    metadata: dict[str, object] = json.loads(target.read_text())
    head, separator, tail = path.partition(".")
    if separator:
        block = metadata[head]
        assert isinstance(block, dict)
        block[tail] = value
    else:
        metadata[head] = value
    target.write_text(json.dumps(metadata))
    assert not Draft202012Validator(repository_schema()).is_valid(metadata)
    report = _api_report(candidate, 2)
    assert report["reasons"] == [
        *({"path": INPUTS[0], "code": code} for code in invariants),
        {"path": INPUTS[0], "code": "metadata_not_selected"},
    ]


def test_a_capability_that_is_not_selected_refuses(candidate: Path) -> None:
    """Refuse another capability also when it has the form that the schema asks for."""
    target = candidate / INPUTS[0]
    metadata: dict[str, object] = json.loads(target.read_text())
    owned = metadata["qualified_owned_schema_ids"]
    metadata["capabilities"] = [{**SAMPLE_CAPABILITY, "schema_ids_qualified": owned}]
    target.write_text(json.dumps(metadata))
    assert Draft202012Validator(repository_schema()).is_valid(metadata)
    assert _api_report(candidate, 2)["reasons"] == [
        {"path": INPUTS[0], "code": "metadata_not_selected"}
    ]


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"{",
        b"\xff",
        b'{"x":1,"x":2}',
        b'{"nested":{"x":1,"x":2}}',
        b'{"x":NaN}',
        b'{"x":Infinity}',
        b'{"x":-Infinity}',
    ],
)
def test_malformed_duplicate_and_nonfinite_metadata_refuses(candidate: Path, data: bytes) -> None:
    """Reject actual byte inputs before schema interpretation can normalise them."""
    (candidate / INPUTS[0]).write_bytes(data)
    assert _api_report(candidate, 2)["reasons"] == [
        {"path": INPUTS[0], "code": "invalid_metadata_json"}
    ]


@pytest.mark.parametrize(
    "data",
    [
        b"[]",
        b"null",
        b"false",
        b"1",
        b'{"repository_name":"x"}',
        pytest.param(b'{"nested":' * 2000 + b"0" + b"}" * 2000, id="unselected-nested-object"),
    ],
)
def test_wrong_root_shape_and_incomplete_population_refuse(candidate: Path, data: bytes) -> None:
    """Require the complete closed descriptor rather than a truthy partial result."""
    (candidate / INPUTS[0]).write_bytes(data)
    _api_report(candidate, 2)


@pytest.mark.parametrize("name", INPUTS)
def test_missing_required_input_is_unavailable(candidate: Path, name: str) -> None:
    """Distinguish missing real inputs from an accepted or ordinary refused candidate."""
    (candidate / name).unlink()
    assert _api_report(candidate, 3)["reasons"] == [
        {"path": name, "code": "required_input_unavailable"}
    ]


@pytest.mark.parametrize(("name", "exit_code"), [(INPUTS[0], 2), (INPUTS[1], 4), (INPUTS[2], 2)])
def test_each_input_has_a_bounded_read(candidate: Path, name: str, exit_code: int) -> None:
    """Refuse oversized metadata, schema and lock bytes with their declared precedence."""
    (candidate / name).write_bytes(b" " * 1_048_577)
    assert _api_report(candidate, exit_code)["reasons"] == [
        {"path": name, "code": "input_limit_exceeded"}
    ]


def test_candidate_schema_cannot_accept_its_own_new_claims(candidate: Path) -> None:
    """Reject a weakened schema even when candidate content would satisfy that schema."""
    (candidate / INPUTS[1]).write_text('{"type":"object"}\n')
    (candidate / INPUTS[0]).write_text('{"claims":["equivalent"]}\n')
    assert _report(_invoke(candidate), 4)["reasons"] == [
        {"path": INPUTS[1], "code": "schema_not_selected"},
        {"path": INPUTS[0], "code": "maturity_capability_mismatch"},
        {"path": INPUTS[0], "code": "qualified_schema_ids_not_union"},
        {"path": INPUTS[0], "code": "metadata_not_selected"},
    ]


def test_schema_identity_uses_exact_selected_bytes(candidate: Path) -> None:
    """Do not silently rebind a reformatted or changed schema."""
    path = candidate / INPUTS[1]
    path.write_bytes(path.read_bytes() + b"\n")
    _api_report(candidate, 4)


def test_changed_lock_is_not_qualified_by_unchanged_metadata(candidate: Path) -> None:
    """Check actual lock bytes independently of their declared digest."""
    path = candidate / INPUTS[2]
    path.write_bytes(path.read_bytes() + b"\n")
    assert _report(_invoke(candidate), 2)["reasons"] == [
        {"path": INPUTS[2], "code": "development_lock_changed"}
    ]


def test_all_missing_inputs_remain_visible(candidate: Path) -> None:
    """Keep the full input failure population in deterministic order."""
    for name in INPUTS:
        (candidate / name).unlink()
    assert _report(_invoke(candidate), 3)["reasons"] == [
        {"path": INPUTS[1], "code": "required_input_unavailable"},
        {"path": INPUTS[0], "code": "required_input_unavailable"},
        {"path": INPUTS[2], "code": "required_input_unavailable"},
        {"path": INPUTS[3], "code": "required_input_unavailable"},
        {"path": INPUTS[4], "code": "required_input_unavailable"},
        {"path": INPUTS[5], "code": "required_input_unavailable"},
    ]


def test_unavailable_precedes_refusal_and_configuration_precedes_unavailable(
    candidate: Path,
) -> None:
    """Preserve the selected 4 then 3 then 2 outcome order across real input failures."""
    (candidate / INPUTS[2]).unlink()
    (candidate / INPUTS[0]).write_text("{}")
    _report(_invoke(candidate), 3)
    (candidate / INPUTS[1]).write_text("{}")
    _report(_invoke(candidate), 4)


def test_plain_text_diagnostics_and_informational_help(candidate: Path) -> None:
    """Exercise the public human-readable command without treating help as validation."""
    result = _invoke(candidate, json_output=False)
    assert result.returncode == 0
    assert result.stdout == "repository_metadata: pass\n"
    (candidate / INPUTS[0]).write_text("{}")
    result = _invoke(candidate, json_output=False)
    assert result.returncode == 2
    assert "repository-domain.json: metadata_not_selected" in result.stdout
    help_result = _invoke(candidate, "--help")
    assert help_result.returncode == 0
    assert "Repository root" in help_result.stdout


@pytest.mark.parametrize("arguments", [("--unknown",), ("--root",)])
def test_invalid_invocation_is_a_controlled_configuration_outcome(
    candidate: Path, arguments: tuple[str, ...]
) -> None:
    """Return authored diagnostics instead of an interpreter traceback or ignored argument."""
    _report(_invoke(candidate, *arguments), 4)


def test_public_report_destination_and_output_failures(candidate: Path, tmp_path: Path) -> None:
    """Use real streams to verify report delivery and refusal on unavailable output."""
    output = io.StringIO()
    assert main(["--root", str(candidate), "--json"], output=output) == 0
    assert json.loads(output.getvalue())["reasons"] == []
    output.close()
    assert main(["--root", str(candidate), "--json"], output=output) == 3
    destination = tmp_path / "report.txt"
    destination.write_text("existing output")
    with destination.open("r") as read_only:
        assert main(["--root", str(candidate), "--json"], output=read_only) == 3
        (candidate / INPUTS[1]).write_text("{}")
        assert main(["--root", str(candidate), "--json"], output=read_only) == 4
    assert destination.read_text() == "existing output"


def test_actual_unsupported_interpreter_is_not_qualified_by_selected_metadata(
    candidate: Path,
) -> None:
    """Refuse the unchanged selected descriptor under a genuinely different runtime."""
    executable = shutil.which(os.environ.get("PROBANTIA_REGISTRY_REJECTION_PYTHON", "python3.12"))
    assert executable is not None, "A real rejection-test Python with coverage is required"
    result = subprocess.run(
        [
            executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            "--parallel-mode",
            "--source=tools",
            str(SOURCE),
            "--root",
            str(candidate),
            "--json",
        ],
        cwd=ROOT,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert _report(result, 3)["reasons"] == [
        {"path": "tooling_python", "code": "interpreter_not_selected"}
    ]


@pytest.mark.parametrize("value", ["bad\0root", "\ud800"])
def test_invalid_root_name_is_reported_by_api_and_cli(value: str) -> None:
    """Reject invalid filesystem names before source reads without leaking exceptions."""
    report = validate_repository_metadata(Path(value))
    assert report.exit_code == 4
    assert report.as_dict()["reasons"] == [{"path": "invocation", "code": "invalid_root"}]
    output = io.StringIO()
    assert main(["--root", value, "--json"], output=output) == 4
    assert json.loads(output.getvalue())["status"] == "invalid"


@pytest.mark.parametrize(("name", "exit_code"), [(INPUTS[0], 2), (INPUTS[1], 4), (INPUTS[2], 2)])
def test_a_linked_or_non_regular_input_is_refused(
    candidate: Path, name: str, exit_code: int
) -> None:
    """Refuse an input that is a link or not a regular file instead of following or blocking on it."""
    path = candidate / name
    target = candidate / "target"
    target.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(target)
    assert _api_report(candidate, exit_code)["reasons"] == [
        {"path": name, "code": "input_link_refused"}
    ]
    path.unlink()
    os.mkfifo(path)
    assert _api_report(candidate, exit_code)["reasons"] == [
        {"path": name, "code": "input_not_regular"}
    ]
    path.unlink()
    path.mkdir()
    assert _api_report(candidate, exit_code)["reasons"] == [
        {"path": name, "code": "input_not_regular"}
    ]


def test_a_linked_root_is_refused(candidate: Path) -> None:
    """Refuse a checkout reached through a link before reading any input."""
    linked = candidate.parent / "linked"
    linked.symlink_to(candidate)
    assert _api_report(linked, 2)["reasons"] == [
        {"path": "repository_root", "code": "root_link_refused"}
    ]


def test_a_linked_schema_directory_is_refused(candidate: Path) -> None:
    """Refuse the schema when its parent directory is a link, without following that link."""
    schemas = candidate / "schemas"
    moved = candidate.parent / (candidate.name + "-schemas")
    schemas.rename(moved)
    schemas.symlink_to(moved, target_is_directory=True)
    assert _api_report(candidate, 4)["reasons"] == [
        {"path": INPUTS[1], "code": "input_link_refused"}
    ]


def test_a_schema_parent_that_is_not_a_directory_is_unavailable(candidate: Path) -> None:
    """Report the schema as unavailable when its parent is a regular file."""
    schemas = candidate / "schemas"
    shutil.rmtree(schemas)
    schemas.write_bytes(b"")
    assert _api_report(candidate, 3)["reasons"] == [
        {"path": INPUTS[1], "code": "required_input_unavailable"}
    ]


def test_a_capability_within_the_repository_maturity_is_admitted() -> None:
    """Admit a capability whose maturity the repository's maturity covers, with its schema union."""
    value = {
        "capabilities": [SAMPLE_CAPABILITY],
        "evidence_maturity": "computational_prototype",
        "qualified_owned_schema_ids": [],
    }
    assert capability_invariant_issues(value) == ()


def test_the_graph_reference_names_every_member_reference_and_refusal() -> None:
    """Keep the tables of the graph reference equal to the schema and to the refusals of a draft."""
    page = (ROOT / "docs" / "api" / "graph.md").read_text(encoding="utf-8")
    schema = json.loads(
        (ROOT / "schemas/probantia_registry.graph_draft.v1.schema.json").read_bytes()
    )
    tables = [
        [[cell.strip() for cell in row.strip("|").split("|")] for row in rows.splitlines()]
        for rows in re.findall(r"^\|(?: -+ \|)+\n((?:\|.*\n)+)", page, re.MULTILINE)
    ]
    members, references, report = tables
    assert {row[0].strip("`") for row in members} == schema["properties"].keys()
    [forms] = [form["oneOf"] for form in [schema["$defs"]["reference"]]]
    assert [next(iter(json.loads(row[0].strip("`")))) for row in references] == [
        name for form in forms for name in form["properties"]
    ]
    refused = [row[1].strip("`") for row in report if row[0] == "`refused`"]
    assert refused[:-2] == sorted(get_args(DraftCode.__value__))


def test_codemeta_must_be_the_selection_from_its_inputs(candidate: Path) -> None:
    """Refuse a codemeta.json other than the selection, and a selection its inputs refuse."""
    codemeta = candidate / "codemeta.json"
    codemeta.write_bytes(codemeta.read_bytes().replace(b'"version":', b'"version" :', 1))
    assert _api_report(candidate, 2)["reasons"] == [
        {"path": "codemeta.json", "code": "codemeta_not_selected"}
    ]
    shutil.copyfile(ROOT / "codemeta.json", codemeta)
    pyproject = candidate / "pyproject.toml"
    text = pyproject.read_text()
    for declared, code in (
        ('["x"]', "runtime_dependencies_not_described"),
        ('["example-needed>=1"]', "runtime_dependencies_not_in_the_descriptor"),
    ):
        pyproject.write_text(text.replace(DECLARED, f"dependencies = {declared}"))
        assert _api_report(candidate, 2)["reasons"] == [{"path": "pyproject.toml", "code": code}]


def test_the_packaged_descriptor_is_the_repository_descriptor() -> None:
    """Ship the repository descriptor byte for byte, under the names the repository declares."""
    packaged = ROOT / "src/probantia_registry/descriptor.json"
    assert packaged.read_bytes() == (ROOT / "repository-domain.json").read_bytes()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert (DISTRIBUTION, __version__) == (project["name"], project["version"])
    assert REPOSITORY == json.loads(packaged.read_text(encoding="utf-8"))["repository_name"]
    assert CONCEPT_DOI == DOCUMENTED_DOI


def test_the_reference_names_every_code_of_the_command(tmp_path: Path) -> None:
    """Keep the table of the describe reference equal to the codes the command really reports."""
    reported = {}
    for name, content in (("absent", None), ("text", b"not JSON"), ("list", b"[]")):
        package = tmp_path / name
        package.mkdir()
        if content is not None:
            (package / "descriptor.json").write_bytes(content)
        for arguments in ([], ["unexpected"]):
            stream = io.StringIO()
            exit_code = describe.main(arguments, output=stream, package=package)
            reported[json.loads(stream.getvalue())["code"]] = str(exit_code)
    page = (ROOT / "docs" / "api" / "describe.md").read_text(encoding="utf-8")
    assert dict(re.findall(r"^\| `(\w+)` \| (\d) \|", page, re.MULTILINE)) == reported


def test_the_store_reference_names_every_reason_event_and_code() -> None:
    """Keep the four tables of the store reference equal to the words of the package, in order."""
    page = (ROOT / "docs" / "api" / "store.md").read_text(encoding="utf-8")
    assert _first_column(page, "Reason") == list(REASONS)
    assert _first_column(page, "Change") == list(CHANGE_REASONS)
    assert _first_column(page, "Event") == list(EVENT_KINDS)
    assert _first_column(page, "Code") == [
        "store_unavailable",
        "store_too_large",
        *get_args(HistoryCode.__value__),
        "invalid_arguments",
    ]


def _first_column(page: str, title: str) -> list[str]:
    """Return the words in the first column of the one table whose header starts with the title."""
    [rows] = re.findall(
        rf"^\| {title} \|.*\n\|[ :|-]+\|\n((?:\| `\w+` \|.*\n)+)", page, re.MULTILINE
    )
    words: list[str] = re.findall(r"^\| `(\w+)` \|", rows, re.MULTILINE)
    return words
