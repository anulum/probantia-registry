# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — supported Python version tests
"""Hold the declared range of CPython versions to the versions the CI really runs."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from packaging.specifiers import SpecifierSet

from scheduled_workflow_rules import LANES
from workflow_rules import SETUP_UV_INPUTS

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
DECLARED = SpecifierSet(PROJECT["project"]["requires-python"])


def _tested() -> set[str]:
    """Return every exact CPython version that a workflow installs the project's tools into."""
    versions: set[str] = set()
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        versions |= set(re.findall(r"^\s+python-version: (\S+)$", text, re.MULTILINE))
        versions |= set(re.findall(r"uv venv --python ([^\s\"]+) \.venv$", text, re.MULTILINE))
    return versions


def test_every_declared_version_is_tested_and_no_other() -> None:
    """The minor versions the package admits are exactly those the workflows run."""
    tested = _tested()
    assert tested and all(DECLARED.contains(version) for version in tested)
    declared = {
        f"3.{minor}"
        for minor in range(100)
        if any(DECLARED.contains(f"3.{minor}.{patch}") for patch in range(100))
    }
    assert {version.rpartition(".")[0] for version in tested} == declared


def test_the_static_tools_check_the_oldest_declared_version() -> None:
    """Mypy and basedpyright judge the code for the oldest version the package admits."""
    oldest = min(_tested(), key=lambda version: [int(part) for part in version.split(".")])
    minor = oldest.rpartition(".")[0]
    assert PROJECT["tool"]["mypy"]["python_version"] == minor
    assert PROJECT["tool"]["basedpyright"]["pythonVersion"] == minor


def test_the_lowest_lane_runs_the_oldest_declared_release() -> None:
    """The lane with the lowest versions starts at the first release of the range, every other job at the selected one."""
    lanes = {lane["lane"]: lane["python-version"] for lane in LANES}
    oldest = next(
        f"3.{n}.{patch}"
        for n in range(100)
        for patch in range(100)
        if DECLARED.contains(f"3.{n}.{patch}")
    )
    assert lanes == {"lowest": oldest, "locked": SETUP_UV_INPUTS["python-version"]}
    assert _tested() == set(lanes.values())


def test_the_rejection_runtime_is_outside_the_declared_range() -> None:
    """The runtime that must be refused is one the package does not admit."""
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    refused = set(re.findall(r"uv venv --python (\S+) \.tool-cache/python-rejection", text))
    assert len(refused) == 1 and not any(DECLARED.contains(version) for version in refused)
