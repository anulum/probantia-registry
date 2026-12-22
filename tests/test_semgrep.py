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

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "tools/semgrep_check.sh").read_text(encoding="utf-8")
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


def test_the_workflow_runs_exactly_the_make_target() -> None:
    """The Semgrep workflow and the make target run this script and nothing else."""
    document = yaml.safe_load((ROOT / ".github/workflows/semgrep.yml").read_text(encoding="utf-8"))
    steps = document["jobs"]["validation"]["steps"]
    assert [step["run"] for step in steps if "run" in step] == ["make semgrep"]
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "\nsemgrep:\n\tbash tools/semgrep_check.sh\n" in makefile
