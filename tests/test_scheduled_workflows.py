# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — exact contracts of the compatibility and benchmark workflows
"""Hold the compatibility, benchmark and fuzzing workflows to their contracts and to the Makefile."""

from __future__ import annotations

import ast
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

from runtime_dependencies import declared_dependencies
from scheduled_workflow_rules import (
    FUZZ_IMAGES,
    LANES,
    SCHEDULED_JOBS,
    check_scheduled_jobs,
    check_scheduled_workflow,
)
from workflow_rules import tooling_environment

ROOT = Path(__file__).resolve().parents[1]
MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")
COMPATIBILITY = ".github/workflows/compatibility.yml"
BENCHMARKS = ".github/workflows/benchmarks.yml"
FUZZING = ".github/workflows/fuzzing.yml"


def _document(name: str) -> dict[object, Any]:
    document: dict[object, Any] = yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))
    return document


@pytest.mark.parametrize("name", [COMPATIBILITY, BENCHMARKS, FUZZING])
def test_the_actual_workflows_meet_their_exact_contracts(name: str) -> None:
    """Admit every real workflow with exactly the selected jobs."""
    document = _document(name)
    assert check_scheduled_workflow(name, document) == []
    assert check_scheduled_jobs(name, document["jobs"]) == []
    assert set(document["jobs"]) == set(SCHEDULED_JOBS[Path(name).name])


@pytest.mark.parametrize("name", [COMPATIBILITY, BENCHMARKS])
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("on", {"push": {}}),
        ("permissions", {"contents": "write"}),
        ("concurrency", {}),
        ("defaults", {}),
        ("env", {}),
    ],
)
def test_top_level_mutations_are_refused(name: str, field: str, value: object) -> None:
    """Refuse another trigger, more authority or another environment."""
    document = _document(name)
    document[field] = value
    assert [issue.code for issue in check_scheduled_workflow(name, document)] == [
        f"scheduled_workflow_{field}_not_selected"
    ]


def test_an_added_field_and_a_changed_job_are_refused() -> None:
    """Refuse a field outside the contract and a canary that could fail unseen."""
    document = _document(COMPATIBILITY)
    document["run-name"] = "x"
    assert [issue.code for issue in check_scheduled_workflow(COMPATIBILITY, document)] == [
        "scheduled_workflow_fields_not_selected"
    ]
    document["jobs"]["canary"]["continue-on-error"] = True
    assert [issue.code for issue in check_scheduled_jobs(COMPATIBILITY, document["jobs"])] == [
        "canary_job_contract_changed"
    ]


def test_the_fuzzing_job_takes_no_directory_of_the_runner_and_only_pinned_images() -> None:
    """Refuse the tooling environment in the containers and an image named by a moving tag."""
    document = _document(FUZZING)
    document["env"] = tooling_environment()
    assert [issue.code for issue in check_scheduled_workflow(FUZZING, document)] == [
        "scheduled_workflow_fields_not_selected"
    ]
    document["jobs"]["validation"]["steps"][2]["uses"] = FUZZ_IMAGES[1].partition("@")[0] + ":v1"
    assert [issue.code for issue in check_scheduled_jobs(FUZZING, document["jobs"])] == [
        "validation_job_contract_changed"
    ]


def _imports(path: Path) -> set[str]:
    """Return the first name of every module a test file imports, outside the standard library."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {name.name.partition(".")[0] for name in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            found.add(node.module.partition(".")[0])
    return found - sys.stdlib_module_names


def test_the_lanes_run_every_test_that_needs_only_the_package() -> None:
    """Leave out no test file that imports the package and neither a program of the repository nor another tool."""
    [package] = [path.name for path in (ROOT / "src").iterdir() if path.is_dir()]
    [selected] = re.findall(r"^PACKAGE_TESTS := (.+)$", MAKEFILE, re.MULTILINE)
    [installed] = re.findall(
        r"\$\(PACKAGE_OPTIONS_\$\(PACKAGE_LANE\)\) ([a-z ]+) \.tool-cache", MAKEFILE
    )
    helpers = {name for name in selected.split() if not name.startswith("test_")}
    offered = {package, *installed.split(), *(name.removesuffix(".py") for name in helpers)}
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    offered |= {one.name.replace("-", "_") for one in declared_dependencies(project)}
    fitting = {
        path.name
        for path in (ROOT / "tests").glob("test_*.py")
        if (needed := _imports(path)) <= offered and needed & offered - set(installed.split())
    }
    assert fitting and set(selected.split()) == fitting | helpers


def test_every_lane_is_defined_in_the_makefile() -> None:
    """Run only lanes the Makefile defines, one of them on ARM64."""
    defined = set(re.findall(r"^PACKAGE_OPTIONS_(\w+) :=", MAKEFILE, re.MULTILINE))
    assert defined == {lane["lane"] for lane in LANES} | {"newest"}
    assert {lane["architecture"] for lane in LANES} == {"x86_64", "aarch64"}
    assert len({lane["uv-checksum"] for lane in LANES}) == 2


def test_an_unknown_lane_is_refused_before_anything_is_built() -> None:
    """Stop make at once when the lane has no options."""
    completed = subprocess.run(
        ["/usr/bin/make", "package-tests", "PACKAGE_LANE=unknown"],
        cwd=ROOT,
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    assert completed.returncode == 2
    assert "no such lane: unknown" in completed.stderr
    assert "uv" not in completed.stdout
