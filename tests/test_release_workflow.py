# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — release build workflow
"""Hold the release build to its contract, and run its comparison on real files."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from release_workflow_rules import (
    ATTEST,
    RELEASE_JOBS,
    check_release_jobs,
    check_release_workflow,
)

ROOT = Path(__file__).resolve().parents[1]
NAME = ".github/workflows/release-build.yml"


@pytest.fixture
def document() -> dict[object, Any]:
    """Read the real workflow."""
    value: dict[object, Any] = yaml.safe_load((ROOT / NAME).read_text(encoding="utf-8"))
    return value


def test_the_actual_workflow_meets_its_exact_contract(document: dict[object, Any]) -> None:
    """Admit the real workflow with exactly the selected jobs."""
    assert check_release_workflow(NAME, document) == []
    assert check_release_jobs(NAME, document["jobs"]) == []
    assert set(document["jobs"]) == set(RELEASE_JOBS)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("on", {"workflow_call": {}, "push": {}}),
        ("permissions", {"contents": "write"}),
        ("defaults", {}),
        ("env", {}),
    ],
)
def test_top_level_mutations_are_refused(
    document: dict[object, Any], field: str, value: object
) -> None:
    """Refuse another trigger, more authority or another environment."""
    document[field] = value
    assert [issue.code for issue in check_release_workflow(NAME, document)] == [
        f"release_workflow_{field}_not_selected"
    ]


def test_an_added_field_is_refused(document: dict[object, Any]) -> None:
    """Refuse a field outside the contract."""
    document["concurrency"] = {}
    assert [issue.code for issue in check_release_workflow(NAME, document)] == [
        "release_workflow_fields_not_selected"
    ]


@pytest.mark.parametrize(
    ("job", "field", "value"),
    [
        ("build", "permissions", {"contents": "read", "id-token": "write"}),
        ("rebuild", "continue-on-error", True),
        ("sign", "needs", ["build"]),
    ],
)
def test_changed_jobs_are_refused(
    document: dict[object, Any], job: str, field: str, value: object
) -> None:
    """Refuse a token in the build, a comparison that may fail unseen and a signature before it."""
    document["jobs"][job][field] = value
    assert [issue.code for issue in check_release_jobs(NAME, document["jobs"])] == [
        job + "_job_contract_changed"
    ]


def test_only_the_signing_job_has_a_token_and_it_runs_no_repository_code(
    document: dict[object, Any],
) -> None:
    """Keep the identity token away from every step that reads the repository."""
    jobs = document["jobs"]
    assert [name for name, job in jobs.items() if "id-token" in job["permissions"]] == ["sign"]
    used = [step.get("uses", "") for step in jobs["sign"]["steps"]]
    assert ATTEST in used
    assert not any("checkout" in name or "setup-uv" in name for name in used)
    commands = " ".join(step.get("run", "") for step in jobs["sign"]["steps"])
    assert "make " not in commands and "python" not in commands


@pytest.mark.parametrize(
    ("change", "same"),
    [
        (None, True),
        ("byte", False),
        ("missing", False),
        ("added", False),
    ],
)
def test_the_comparison_admits_only_the_same_files(
    document: dict[object, Any], tmp_path: Path, change: str | None, same: bool
) -> None:
    """Run the job's own command on two builds that agree or differ in one way."""
    files = {
        "probantia_registry-1.0.0-py3-none-any.whl": b"wheel",
        "probantia_registry-1.0.0.tar.gz": b"source",
    }
    first = tmp_path / ".tool-cache/release"
    (first / "manifest").mkdir(parents=True)
    lines = [f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in files.items()]
    (first / "manifest/SHA256SUMS").write_text("".join(sorted(lines, key=lambda x: x[66:])))
    second = tmp_path / ".tool-cache/rebuild/dist"
    second.mkdir(parents=True)
    for name, data in files.items():
        (second / name).write_bytes(data)
    if change == "byte":
        (second / "probantia_registry-1.0.0.tar.gz").write_bytes(b"Source")
    elif change == "missing":
        (second / "probantia_registry-1.0.0.tar.gz").unlink()
    elif change == "added":
        (second / "x.whl").write_bytes(b"x")
    command = next(x["run"] for x in document["jobs"]["rebuild"]["steps"] if x.get("id"))
    completed = subprocess.run(
        ["/usr/bin/bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", command],
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    assert (completed.returncode == 0) is same
    assert (second.parent / "SHA256SUMS").is_file()
