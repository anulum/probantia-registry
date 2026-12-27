# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — source-analysis verdict tests
"""Judge what the source analysis wrote for a real tree.

The reports are those of CodeQL 2.27.7, recorded on 23 December 2026 for a small tree with one
planted finding and one file that does not parse. They are shortened to the members the command
reads, and paths to the root of the tree. The analysis itself is a download of 696 MB and runs
in its own hosted job, which ends with this command.
"""

from __future__ import annotations

import copy
import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from analysis_report import DIRECTORIES, main

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "src/a.py": "import tempfile\n\n\ndef name() -> str:\n    return tempfile.mktemp()\n",
    "tools/m_tools.py": "NUMBER = 1\n",
    "tests/b.py": "def broken(:\n",
    "benchmarks/m_benchmarks.py": "NUMBER = 1\n",
}
RESULT = {
    "ruleId": "py/insecure-temporary-file",
    "message": {"text": "Call to deprecated function tempfile.mktemp may be insecure."},
    "locations": [
        {
            "physicalLocation": {
                "artifactLocation": {"uri": "src/a.py", "uriBaseId": "%SRCROOT%", "index": 0},
                "region": {"startLine": 5, "startColumn": 12, "endColumn": 29},
            }
        }
    ],
}
UNREAD = [
    {
        "locations": [
            {
                "physicalLocation": {
                    "artifactLocation": {"uri": "tests/b.py", "uriBaseId": "%SRCROOT%", "index": 3},
                    "region": {"startLine": 1, "endColumn": 2},
                }
            }
        ],
        "message": {"text": "Extraction failed in tests/b.py with error Syntax Error"},
        "descriptor": {"id": "py/diagnostics/extraction-warnings", "index": 1},
    },
    {
        "message": {"text": "Internal telemetry for the Python extractor.\n\nNo action needed."},
        "level": "note",
        "descriptor": {"id": "py/extractor/summary", "index": 4},
    },
]
FINDING = {"rule": "py/insecure-temporary-file", "path": "src/a.py", "line": 5}
GAP = {"rule": "py/diagnostics/extraction-warnings", "path": "tests/b.py", "line": 1}


def _recorded(*, results: bool, unread: bool) -> dict[str, Any]:
    """Return the recorded report, with or without its finding and its unread file."""
    taken = [
        {
            "locations": [{"physicalLocation": {"artifactLocation": {"uri": name}}}],
            "message": {"text": ""},
            "level": "none",
            "descriptor": {"id": "py/diagnostics/successfully-extracted-files", "index": 0},
        }
        for name in FILES
    ]
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {"name": "CodeQL", "semanticVersion": "2.27.7"},
                    "extensions": [
                        {"name": "codeql/python-queries", "rules": [{"id": RESULT["ruleId"]}]},
                        {"name": "codeql/python-all"},
                    ],
                },
                "invocations": [
                    {
                        "executionSuccessful": True,
                        "toolExecutionNotifications": [*taken, *(UNREAD if unread else [])],
                    }
                ],
                "results": [RESULT] if results else [],
            }
        ],
    }


@pytest.fixture
def analysed(tmp_path: Path) -> Path:
    """Return the analysed tree with an empty directory for its reports."""
    for name, text in FILES.items():
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).write_bytes(text.encode())
    (tmp_path / "reports").mkdir()
    return tmp_path


def _judge(root: Path, *documents: object) -> tuple[int, dict[str, Any]]:
    for number, document in enumerate(documents):
        text = document if isinstance(document, str) else json.dumps(document)
        (root / f"reports/python{number}.sarif").write_bytes(text.encode())
    stream = io.StringIO()
    code = main(["--root", str(root), "--reports", str(root / "reports")], output=stream)
    document = json.loads(stream.getvalue())
    assert document.pop("gate") == "source_analysis"
    return code, document


def test_a_whole_analysis_without_a_result_passes(analysed: Path) -> None:
    """Pass when every file was taken in, nothing was left unread and nothing was found."""
    assert _judge(analysed, _recorded(results=False, unread=False)) == (
        0,
        {"status": "pass", "analysed": 4, "findings": [], "not_analysed": []},
    )


@pytest.mark.parametrize(
    ("results", "unread", "findings"),
    [(True, False, [FINDING]), (False, True, [GAP]), (True, True, [GAP, FINDING])],
)
def test_a_finding_and_an_unread_file_are_refused(
    analysed: Path, *, results: bool, unread: bool, findings: list[object]
) -> None:
    """Refuse a result, and a file the analysis could not parse although it calls itself successful."""
    code, document = _judge(analysed, _recorded(results=results, unread=unread))
    assert (code, document["status"], document["findings"]) == (2, "refused", findings)


def test_a_file_outside_the_analysis_is_refused(analysed: Path) -> None:
    """Name a Python file of a maintained directory that no report mentions."""
    (analysed / "benchmarks/late.py").write_bytes(b"NUMBER = 2\n")
    assert _judge(analysed, _recorded(results=False, unread=False)) == (
        2,
        {
            "status": "refused",
            "analysed": 4,
            "findings": [],
            "not_analysed": ["benchmarks/late.py"],
        },
    )


def test_a_tree_without_python_does_not_pass(tmp_path: Path) -> None:
    """Refuse a root that holds none of the maintained files, such as a wrong directory."""
    (tmp_path / "reports").mkdir()
    code, document = _judge(tmp_path, _recorded(results=False, unread=False))
    assert (code, document["status"], document["analysed"]) == (2, "refused", 0)


def _without(member: str, value: object) -> dict[str, Any]:
    """Return the clean report with one member of its run replaced."""
    document = copy.deepcopy(_recorded(results=False, unread=False))
    document["runs"][0][member] = value
    return document


@pytest.mark.parametrize(
    ("document", "reason"),
    [
        ("{", "report_unreadable"),
        ("9" * 5000, "report_unreadable"),
        ("[" * 200_000, "report_unreadable"),
        ("[]", "report_malformed"),
        ({"version": "2.1.0", "runs": []}, "no_run"),
        ({"version": "2.0.0", "runs": [{}]}, "no_run"),
        ({"version": "2.1.0", "runs": [{}]}, "report_malformed"),
        (_without("results", None), "report_malformed"),
        (_without("invocations", []), "no_rule_was_run"),
        (_without("tool", {"driver": {"name": "CodeQL"}, "extensions": [{}]}), "no_rule_was_run"),
        (_without("invocations", [{"executionSuccessful": False}]), "unsuccessful_run"),
    ],
)
def test_a_report_that_is_not_whole_never_passes(
    analysed: Path, document: object, reason: str
) -> None:
    """End with 3 for a broken or unfinished report, also beside a good one."""
    good = _recorded(results=False, unread=False)
    expected = (3, {"status": "unavailable", "reason": reason})
    assert _judge(analysed, document, good) == expected


def test_no_report_and_one_that_cannot_be_read(analysed: Path) -> None:
    """End with 3 without a report, with a directory in its place and with one that is too large."""
    assert _judge(analysed) == (3, {"status": "unavailable", "reason": "no_report"})
    place = analysed / "reports/python.sarif"
    place.mkdir()
    assert _judge(analysed) == (3, {"status": "unavailable", "reason": "report_unreadable"})
    place.rmdir()
    with place.open("wb") as stream:
        stream.truncate(67_108_865)
    assert _judge(analysed) == (3, {"status": "unavailable", "reason": "report_too_large"})


def test_an_invalid_invocation_and_a_refused_output(analysed: Path) -> None:
    """End with 4 for arguments it does not know, and with 3 when the verdict cannot be written."""
    for arguments in ([], ["--reports"], ["--reports", ".", "--other"]):
        stream = io.StringIO()
        assert main(arguments, output=stream) == 4
        assert json.loads(stream.getvalue())["status"] == "invalid"
    (analysed / "reports/python.sarif").write_text(
        json.dumps(_recorded(results=False, unread=False)), encoding="utf-8"
    )
    closed = io.StringIO()
    closed.close()
    places = ["--root", str(analysed), "--reports", str(analysed / "reports")]
    assert main(places, output=io.StringIO()) == 0
    assert main(places, output=closed) == 3


def test_the_command_runs_as_the_workflow_runs_it(analysed: Path) -> None:
    """Refuse the recorded finding as a process, by the command and the scope of the workflow."""
    workflow = (ROOT / ".github/workflows/codeql.yml").read_text(encoding="utf-8")
    command = "tools/analysis_report.py --root . --reports .tool-cache/reports/codeql"
    assert workflow.endswith(f"      run: .venv/bin/python {command}\n")
    scope = "".join(f"            - {name}\n" for name in DIRECTORIES)
    assert f"          paths:\n{scope}        ram: 4096\n" in workflow
    (analysed / "reports/python.sarif").write_text(
        json.dumps(_recorded(results=True, unread=False)), encoding="utf-8"
    )
    measured = ["-m", "coverage", "run", "--parallel-mode", "--branch", "--source=tools"]
    places = ["--root", str(analysed), "--reports", str(analysed / "reports")]
    completed = subprocess.run(
        [sys.executable, *measured, "tools/analysis_report.py", *places],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    assert (completed.returncode, completed.stderr) == (2, "")
    assert json.loads(completed.stdout)["findings"] == [FINDING]
