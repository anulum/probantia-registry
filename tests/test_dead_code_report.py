# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — dead-code report tests
"""Exercise the dead-code report with the real tool: findings never fail it, tool failures always do."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

from dead_code_report import MIN_CONFIDENCE, main, report
from project_environment import DEFAULT, SETTING, environment_executable

ROOT = Path(__file__).resolve().parents[1]
PLANTED = """def used() -> int:
    return 1


def never_called() -> int:
    return used()
"""


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Return an empty tree whose tool environment is this repository's."""
    (tmp_path / DEFAULT).symlink_to(ROOT / environment_executable("vulture").parents[1])
    for name in ("src", "tools", "tests", "benchmarks"):
        (tmp_path / name).mkdir()
    return tmp_path


def _main(root: Path) -> tuple[int, dict[str, object]]:
    stream = io.StringIO()
    code = main(["--root", str(root), "--json"], output=stream)
    document: dict[str, object] = json.loads(stream.getvalue())
    return code, document


@pytest.mark.parametrize("folder", ["src", "tools", "tests", "benchmarks"])
def test_a_planted_unused_function_is_reported_and_does_not_fail(
    checkout: Path, folder: str
) -> None:
    """Name an unused function with its path, line and confidence, and still exit zero."""
    (checkout / folder / "planted.py").write_bytes(PLANTED.encode())
    finding = {
        "path": f"{folder}/planted.py",
        "line": 5,
        "message": "unused function 'never_called'",
        "confidence": MIN_CONFIDENCE,
    }
    assert _main(checkout) == (0, {"status": "report", "count": 1, "findings": [finding]})


def test_a_clean_tree_reports_nothing(checkout: Path) -> None:
    """Report zero findings for a tree without code."""
    assert report(checkout) == {"status": "report", "count": 0, "findings": []}


@pytest.mark.parametrize(
    ("name", "text", "reason"),
    [
        ("broken.py", "def broken(:\n", "vulture did not complete"),
        ("two:parts.py", PLANTED, "unparsed vulture output"),
    ],
)
def test_a_tool_failure_exits_two(checkout: Path, name: str, text: str, reason: str) -> None:
    """Treat a module the tool cannot parse, and a line this module cannot parse, as failures."""
    (checkout / "src" / name).write_bytes(text.encode())
    assert _main(checkout) == (2, {"status": "error", "reason": reason})


def test_a_name_that_is_no_text_and_a_refused_output(checkout: Path) -> None:
    """Report a file whose name is no UTF-8, and return 3 when the report cannot be written."""
    with open(os.fsencode(checkout / "src") + b"/\xff.py", "wb") as stream:
        stream.write(PLANTED.encode())
    # In the plain C locale the tool writes the name as it is; in others it may fail, which is reported.
    code, document = _process({**os.environ, "LC_ALL": "C"}, "--root", str(checkout))
    findings = document["findings"]
    assert isinstance(findings, list)
    assert (code, [finding["path"] for finding in findings]) == (0, ["src/\ufffd.py"])
    closed = io.StringIO()
    closed.close()
    assert main(["--root", str(checkout)], output=closed) == 3


def _process(environment: Mapping[str, str], *arguments: str) -> tuple[int, dict[str, object]]:
    """Run the module as a program under coverage."""
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--parallel-mode",
            "--branch",
            "--source=tools",
            "tools/dead_code_report.py",
            *arguments,
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    document: dict[str, object] = json.loads(completed.stdout)
    return completed.returncode, document


def test_a_missing_tool_exits_two(tmp_path: Path) -> None:
    """Refuse an environment without the executable instead of reporting nothing."""
    default = {name: value for name, value in os.environ.items() if name != SETTING}
    assert _process(default, "--root", str(tmp_path)) == (
        2,
        {"status": "error", "reason": "vulture unavailable"},
    )


def test_the_command_reports_on_this_repository() -> None:
    """Run the module as the make target does, on this checkout."""
    code, document = _process(os.environ)
    findings = document["findings"]
    assert isinstance(findings, list)
    assert (code, document["status"], document["count"]) == (0, "report", len(findings))
