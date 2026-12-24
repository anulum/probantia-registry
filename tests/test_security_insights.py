# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — security insights structure
"""Hold SECURITY-INSIGHTS.yml to the Security Insights 2.2.0 fields it uses and to this repository's own facts."""

from __future__ import annotations

import datetime
import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "https://github.com/anulum/probantia-registry"
URL = re.compile(r"^https?://[^\s]+$")
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
STATUSES = {
    "active",
    "abandoned",
    "concept",
    "inactive",
    "moved",
    "suspended",
    "unsupported",
    "WIP",
}
TOOL_TYPES = {"fuzzing", "container", "secret", "SCA", "SAST", "other"}
#: Where each declared tool is run: the file that must name it, and the text that names it there.
TOOL_EVIDENCE = {
    "CodeQL": (".github/workflows/codeql.yml", "github/codeql-action/analyze@"),
    "Semgrep": (".github/workflows/semgrep.yml", "make semgrep"),
    "Bandit": ("Makefile", "/bin/bandit -r src tools benchmarks"),
    "Gitleaks": ("Makefile", "--check gitleaks"),
    "pip-audit": ("Makefile", "/bin/pip-audit --strict"),
    "OSV-Scanner": ("Makefile", "tools/osv_audit.py"),
    "Dependency review": (
        ".github/workflows/dependency-review.yml",
        "actions/dependency-review-action@",
    ),
    "ClusterFuzzLite": (
        ".github/workflows/fuzzing.yml",
        "gcr.io/oss-fuzz-base/clusterfuzzlite-run-fuzzers@sha256:",
    ),
    "zizmor": ("Makefile", "/bin/zizmor --offline"),
    "OpenSSF Scorecard": (".github/workflows/scorecard.yml", "ossf/scorecard-action@"),
}


def _document() -> dict[str, Any]:
    loaded = yaml.safe_load((ROOT / "SECURITY-INSIGHTS.yml").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict) and set(loaded) == {"header", "project", "repository"}
    return loaded


def _contact(value: dict[str, Any]) -> None:
    assert isinstance(value["name"], str) and value["primary"] is True
    assert EMAIL.match(value["email"])


def _links(value: object) -> list[str]:
    """Return every web address of a nested value."""
    found: list[str] = []
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
        elif isinstance(item, str) and item.startswith("http"):
            found.append(item)
    return found


def test_header_names_the_schema_the_dates_and_the_file_itself() -> None:
    """The header names schema 2.2.0, real dates in order and the file's own address."""
    header = _document()["header"]
    assert header["schema-version"] == "2.2.0"
    updated, reviewed = (
        datetime.date.fromisoformat(header[key]) for key in ("last-updated", "last-reviewed")
    )
    assert updated <= reviewed
    assert header["url"] == REPOSITORY + "/blob/main/SECURITY-INSIGHTS.yml"


def test_project_contacts_and_reporting() -> None:
    """The project names its administrator, this repository and the private reporting route."""
    project = _document()["project"]
    for contact in project["administrators"]:
        _contact(contact)
    assert [entry["url"] for entry in project["repositories"]] == [REPOSITORY]
    reporting = project["vulnerability-reporting"]
    assert reporting["reports-accepted"] is True and reporting["bug-bounty-available"] is False
    _contact(reporting["contact"])
    assert reporting["contact"]["email"] in (ROOT / "SECURITY.md").read_text(encoding="utf-8")


def test_repository_status_licence_and_release() -> None:
    """The repository status, licence and release facts use the schema's value forms."""
    repository = _document()["repository"]
    assert repository["status"] in STATUSES
    assert repository["license"] == {
        "url": REPOSITORY + "/blob/main/LICENSE",
        "expression": "AGPL-3.0-or-later",
    }
    for contact in repository["core-team"]:
        _contact(contact)
    release = repository["release"]
    points = release["distribution-points"]
    assert all(set(point) == {"uri", "comment"} for point in points)
    # SECURITY.md says whether a package is on PyPI; the two files must not disagree.
    published = "on PyPI" in (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    package = ["https://pypi.org/project/probantia-registry/"] if published else []
    assert [point["uri"] for point in points] == [*package, REPOSITORY + "/releases"]
    assert release["automated-pipeline"] is published


def test_every_repository_link_names_a_tracked_file() -> None:
    """Every address is well formed, and each one into this repository's main branch names an existing file."""
    links = _links(_document())
    prefix = REPOSITORY + "/blob/main/"
    assert links and all(URL.match(link) for link in links)
    files = [link.removeprefix(prefix) for link in links if link.startswith(prefix)]
    assert files and all((ROOT / name).is_file() for name in files)


def test_every_declared_tool_is_run_where_the_repository_says() -> None:
    """The declared tools use the schema's forms and are exactly the ones the repository runs."""
    tools = _document()["repository"]["security"]["tools"]
    assert [tool["name"] for tool in tools] == list(TOOL_EVIDENCE)
    for tool in tools:
        assert tool["type"] in TOOL_TYPES and tool["rulesets"]
        assert set(tool["integration"]) == {"adhoc", "ci", "release"}
        assert tool["results"] == {}
        name, text = TOOL_EVIDENCE[tool["name"]]
        assert text in (ROOT / name).read_text(encoding="utf-8")
