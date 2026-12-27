# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — Semgrep contract
"""Hold the Semgrep run to its pinned, offline contract and every local rule to a planted violation.

The rules run in ``make semgrep``, the Semgrep workflow's only command. It tests each rule on the planted code before it
applies the rules, so this module needs no container.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "tools/semgrep_check.sh").read_text(encoding="utf-8")
RECORD = json.loads((ROOT / "workflow-provenance.json").read_text(encoding="utf-8"))[
    "semgrep_image"
]
RULE_IDS = {
    "no-shell-true",
    "no-eval-or-exec",
    "no-unsafe-yaml-load",
    "no-pickle",
    "no-insecure-temp-name",
    "no-os-system",
}


def test_the_container_is_pinned_offline_and_read_only() -> None:
    """The image is selected by digest; the container has no network and mounts the source read-only."""
    assert re.search(r"(?m)^IMAGE=semgrep/semgrep@sha256:[0-9a-f]{64}$", SCRIPT)
    assert SCRIPT.count("docker run ") == 1
    recipe = SCRIPT.split("docker run ", 1)[1].split("\n}", 1)[0]
    assert "--network none --read-only" in recipe
    assert re.findall(r'-v "([^"]+)"', recipe) == ["$ROOT:/src:ro"]


def test_the_recorded_image_is_the_one_that_runs() -> None:
    """The workflow record names the image and the digest that the script selects."""
    assert f"\nIMAGE={RECORD['image']}@{RECORD['digest']}\n" in SCRIPT


@pytest.mark.parametrize(
    ("version", "scanned", "errors", "refusal"),
    [
        (RECORD["version"], ["a.py", "b.py"], [], ""),
        ("0.0.1", ["a.py", "b.py"], [], f"records {RECORD['version']}"),
        (RECORD["version"], ["a.py"], [], "scanned 1 of 2 files with 0 errors"),
        (RECORD["version"], ["a.py", "b.py"], ["x"], "scanned 2 of 2 files with 1 errors"),
    ],
    ids=["sound", "other-version", "file-left-out", "scan-error"],
)
def test_the_report_must_match_the_record_and_the_files(
    tmp_path: Path, version: str, scanned: list[str], errors: list[str], refusal: str
) -> None:
    """The script's own judgement refuses another version, a file left out and a scan error."""
    judgement = SCRIPT.split("<<'COUNT'\n", 1)[1].split("\nCOUNT\n", 1)[0]
    report = tmp_path / "findings.json"
    report.write_text(
        json.dumps({"version": version, "paths": {"scanned": scanned}, "errors": errors})
    )
    result = subprocess.run(
        [sys.executable, "-I", "-", str(report), "2", str(ROOT / "workflow-provenance.json")],
        input=judgement,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert (result.returncode == 0) is (refusal == "")
    assert refusal in result.stderr


def test_the_rules_are_local_and_blocking() -> None:
    """Every rule is local, for Python and at error severity, and a finding fails the run."""
    rules = yaml.safe_load((ROOT / ".semgrep.yml").read_text(encoding="utf-8"))["rules"]
    assert {rule["id"] for rule in rules} == RULE_IDS
    assert all(rule["severity"] == "ERROR" and rule["languages"] == ["python"] for rule in rules)
    assert re.findall(r"--config (\S+)", SCRIPT) == [".semgrep.yml", ".semgrep.yml"]
    assert "--error" in SCRIPT and "set -euo pipefail" in SCRIPT


def test_every_rule_has_a_planted_violation_that_runs_first() -> None:
    """The planted code names every rule, and its test precedes the scan of the maintained files."""
    planted = SCRIPT.split("<<'PLANTED'\n", 1)[1].split("\nPLANTED\n", 1)[0]
    compile(planted, "planted", "exec")
    assert set(re.findall(r"(?m)^# ruleid: (\S+)$", planted)) == RULE_IDS
    assert SCRIPT.index("semgrep scan --test") < SCRIPT.index("semgrep scan --oss-only")


def test_the_scan_list_is_every_tracked_python_file() -> None:
    """The list comes from Git, wherever the files lie; the script itself counts what was scanned."""
    assert re.findall(r"(?m)^git ls-files (.+)$", SCRIPT) == ["-z -- '*.py' > \"$WORK/files\""]


def test_the_workflow_runs_the_make_target_before_the_recipe_check() -> None:
    """The Semgrep workflow runs this target first and one other; the target runs this script and nothing else."""
    document = yaml.safe_load((ROOT / ".github/workflows/semgrep.yml").read_text(encoding="utf-8"))
    steps = document["jobs"]["validation"]["steps"]
    assert [step["run"] for step in steps if "run" in step] == [
        "make semgrep",
        "make container-recipe",
    ]
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "\nsemgrep:\n\tbash tools/semgrep_check.sh\n" in makefile
