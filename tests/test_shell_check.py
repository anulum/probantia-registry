# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — the shell scripts and the steps of the workflows
"""Run the installed ShellCheck through the recipe and through the workflow linter on planted faults."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from preflight_checks import CHECKS

ROOT = Path(__file__).resolve().parents[1]
BINARIES = ".tool-cache/native/bin"
#: What a person could have set for other work: ShellCheck then leaves out the fault that the tests plant.
LENIENT = {**os.environ, "SHELLCHECK_OPTS": "--exclude=SC2086"}
WORKFLOW = """name: planted
'on': push
jobs:
  one:
    runs-on: ubuntu-24.04
    steps:
      - run: {step}
"""


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Give a new repository the real recipe file and the two real executables."""
    (tmp_path / BINARIES).mkdir(parents=True)
    for name in ("actionlint", "shellcheck"):
        shutil.copy2(ROOT / BINARIES / name, tmp_path / BINARIES / name)
    shutil.copyfile(ROOT / "Makefile", tmp_path / "Makefile")
    subprocess.run(["git", "init", "-q", "--initial-branch=main"], cwd=tmp_path, check=True)
    return tmp_path


def _shell_check(
    root: Path, script: str, environment: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    (root / "planted.sh").write_text("#!/bin/bash\nset -euo pipefail\n" + script, encoding="utf-8")
    subprocess.run(["git", "add", "--", "planted.sh"], cwd=root, check=True)
    return subprocess.run(
        ["/usr/bin/make", "shell-check"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )


@pytest.mark.parametrize(
    ("script", "code"),
    [
        ("rm -r -- $1\n", "SC2086"),
        ('echo "$(id -u)"\n', "SC2312"),
        ('echo "$UNKNOWN"\n', "SC2154"),
        ('case "$1" in a) echo a ;; esac\n', "SC2249"),
    ],
)
def test_a_planted_fault_in_a_tracked_script_is_refused(
    checkout: Path, script: str, code: str
) -> None:
    """Report an unquoted word, a lost exit status, an unassigned name and a case without default."""
    result = _shell_check(checkout, script)
    assert result.returncode == 2
    assert code in result.stdout


def test_a_correct_script_passes_and_no_setting_from_outside_hides_a_fault(checkout: Path) -> None:
    """Pass a clean script, and keep refusing a fault that a variable or a settings file asks to ignore."""
    assert _shell_check(checkout, 'rm -r -- "$1"\n').returncode == 0
    assert _shell_check(checkout, "rm -r -- $1\n", LENIENT).returncode == 2
    (checkout / ".shellcheckrc").write_text("disable=SC2086\n", encoding="utf-8")
    assert _shell_check(checkout, "rm -r -- $1\n").returncode == 2


def _plant_step(checkout: Path, step: str) -> None:
    folder = checkout / ".github/workflows"
    folder.mkdir(parents=True)
    (folder / "planted.yml").write_text(WORKFLOW.format(step=step), encoding="utf-8")


@pytest.mark.parametrize(("step", "status"), [("echo $HOME", 1), ('echo "$HOME"', 0)])
def test_the_workflow_check_reads_the_steps_as_shell(
    checkout: Path, step: str, status: int
) -> None:
    """Give the scripts of the workflow steps to ShellCheck with the preflight's own command."""
    _plant_step(checkout, step)
    command = next(check.command for check in CHECKS if check.name == "actionlint")
    result = subprocess.run(
        command, cwd=checkout, capture_output=True, text=True, check=False, timeout=300
    )
    assert result.returncode == status, result.stdout + result.stderr
    assert ("SC2086" in result.stdout) is (status == 1)


@pytest.mark.parametrize(("step", "status"), [("echo $HOME", 2), ('echo "$HOME"', 0)])
def test_the_preflight_takes_no_option_from_outside(checkout: Path, step: str, status: int) -> None:
    """Run the preflight's workflow check while a variable asks to ignore the planted fault."""
    _plant_step(checkout, step)
    command = [sys.executable, str(ROOT / "tools/preflight_checks.py"), "--root", str(checkout)]
    result = subprocess.run(
        [*command, "--check", "actionlint", "--json"],
        cwd=checkout,
        env=LENIENT,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    assert result.returncode == status, result.stdout + result.stderr
