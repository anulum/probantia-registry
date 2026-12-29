# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — recipes that take no settings from outside
"""Run the recipe of the complete suite on a small project while two variables ask to hide its faults."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from project_environment import environment_executable

ROOT = Path(__file__).resolve().parents[1]
ENVIRONMENT = ROOT / environment_executable("python").parents[1]
SOUND = "def used() -> int:\n    return 1\n"
UNCOVERED = SOUND + "\n\ndef unused() -> int:\n    return 2\n"
PASSING = "from planted import used\n\n\ndef test_good() -> None:\n    assert used() == 1\n"
FAILING = PASSING + "\n\ndef test_bad() -> None:\n    assert used() == 2\n"


def _run_recipe(root: Path, module: str, tests: str) -> subprocess.CompletedProcess[str]:
    """Run ``make test-ci`` with the real recipe file and tools, and with both variables set."""
    shutil.copyfile(ROOT / "Makefile", root / "Makefile")
    shutil.copytree(ROOT / "tools", root / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    (root / "planted.py").write_text(module, encoding="utf-8")
    (root / "test_planted.py").write_text(tests, encoding="utf-8")
    (root / "lenient.rc").write_text("[report]\nexclude_also = def unused\n", encoding="utf-8")
    (root / "pyproject.toml").write_text(
        '[project]\ndependencies = []\n[tool.coverage.run]\nsource = ["."]\nomit = ["tools/*"]\n',
        encoding="utf-8",
    )
    return subprocess.run(
        ["/usr/bin/make", "test-ci"],
        cwd=root,
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(root),
            "PROJECT_ENVIRONMENT": str(ENVIRONMENT),
            "PYTEST_ADDOPTS": "--deselect=test_planted.py::test_bad",
            "COVERAGE_RCFILE": "lenient.rc",
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )


@pytest.mark.parametrize(
    ("module", "tests", "status", "said"),
    [
        (SOUND, PASSING, 0, "1 passed"),
        (SOUND, FAILING, 2, "1 failed, 1 passed"),
        (UNCOVERED, PASSING, 2, "less than fail-under=100"),
    ],
    ids=["sound", "failing test", "uncovered function"],
)
def test_a_setting_from_outside_hides_no_fault(
    tmp_path: Path, module: str, tests: str, status: int, said: str
) -> None:
    """Pass the sound project, and refuse a failing test and an uncovered function by their own reason."""
    result = _run_recipe(tmp_path, module, tests)
    printed = result.stdout + result.stderr
    assert result.returncode == status, printed
    assert said in printed
