# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the store command
"""Check stores from the command line and tell sound, faulty and unreadable ones by the exit code."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from git_repositories import Repository
from probantia_registry.store_command import main
from study_records import study

#: What the installed command does.
PROCESS = "import sys; from probantia_registry.command import run; sys.exit(run())"
INVALID = (4, {"code": "invalid_arguments", "status": "invalid_invocation"})


def run(*arguments: object) -> tuple[int, dict[str, Any]]:
    """Return the exit code and the report of the command."""
    output = io.StringIO()
    code = main([str(argument) for argument in arguments], output=output)
    assert output.getvalue().endswith("}\n") and output.getvalue().count("\n") == 1
    return code, json.loads(output.getvalue())


@pytest.fixture
def repository(tmp_path: Path) -> Repository:
    """Return a repository whose one commit holds the whole study."""
    made = Repository(tmp_path / "repository")
    study().lay(made.store)
    made.commit()
    return made


def counts() -> dict[str, int]:
    """Return what the study holds."""
    whole = study()
    return {
        "nodes": len(whole.nodes),
        "edges": len(whole.edges),
        "event_references": len(whole.events),
        "originals": 1,
        "unarchived": 5,
    }


def test_a_sound_store_with_a_sound_history_exits_zero(repository: Repository) -> None:
    """Report the counts, the commits and two empty lists."""
    files = {"counts": counts(), "findings": [], "status": "sound"}
    assert run("validate", repository.store) == (0, files)
    head = repository.head()
    history: dict[str, Any] = {"base": None, "changes": [], "commits": 1, "head": head}
    assert run("check", repository.store, "HEAD") == (0, {**files, "history": history})
    history |= {"base": head, "commits": 0}
    assert run("check", repository.store, "main", head) == (0, {**files, "history": history})


def test_findings_in_the_files_and_in_the_history_exit_two(repository: Repository) -> None:
    """List both kinds of findings with everything that they are about."""
    whole = study()
    grant = f"rights_grant/{whole.sha('grant')}.json"
    outcome = whole.sha("outcome")
    first = repository.head()
    for file in (repository.store / "outcome_ref").glob(f"{outcome}*"):
        file.unlink()
    deleted = repository.commit()
    code, report = run("validate", repository.store)
    assert (code, report["status"]) == (2, "findings")
    assert "history" not in report
    assert {"path": grant, "reason": "absent_node", "about": outcome} not in report["findings"]
    named = [one["path"] for one in report["findings"] if one["about"] == outcome]
    assert named == sorted(named) and len(named) > 5
    code, both = run("check", repository.store, "HEAD")
    assert (code, both["status"], both["findings"]) == (2, "findings", report["findings"])
    path = f"outcome_ref/{outcome}.json"
    assert both["history"]["changes"] == [
        {"commit": deleted, "path": one, "reason": "deleted", "about": None}
        for one in (path, f"{path}.sha256")
    ]
    # One of the two is enough: files with findings, or a history with a change.
    code, report = run("check", repository.store, "HEAD", "HEAD")
    assert (code, report["history"]["changes"]) == (2, [])
    repository.store.joinpath(path).parent.mkdir(exist_ok=True)
    whole.lay(repository.store)
    repository.commit()
    assert run("validate", repository.store)[0] == 0
    code, report = run("check", repository.store, "HEAD", first)
    assert (code, report["status"], report["findings"]) == (2, "findings", [])
    assert len(report["history"]["changes"]) == 2


def test_what_could_not_be_read_exits_three(repository: Repository, tmp_path: Path) -> None:
    """Never call a store sound that was not read, and keep what was found before the reading ended."""
    unavailable = {"code": "store_unavailable", "status": "unavailable"}
    for asked in (["validate", tmp_path / "missing"], ["check", tmp_path / "missing", "HEAD"]):
        assert run(*asked) == (3, unavailable)
    code, report = run("check", repository.store, "nothing")
    assert (code, report["status"], report["code"]) == (3, "unavailable", "unknown_commit")
    assert (report["counts"], report["findings"]) == (counts(), [])
    (repository.store / "stray").write_bytes(b"")
    code, report = run("check", repository.store, "nothing")
    assert (code, [one["path"] for one in report["findings"]]) == (3, ["stray"])


def test_other_arguments_are_an_invalid_invocation(tmp_path: Path) -> None:
    """Exit with four for every other form, and look at no file."""
    for arguments in (
        [],
        ["add"],
        ["add", tmp_path],
        ["add", tmp_path, "record"],
        ["add", tmp_path, "edge", tmp_path / "file"],
        ["validate"],
        ["validate", tmp_path, "HEAD"],
        ["check", tmp_path],
        ["check", tmp_path, "HEAD", "HEAD", "HEAD"],
        ["append", tmp_path],
        ["append", "--help"],
        ["validate", tmp_path, "--help"],
        [tmp_path],
    ):
        assert run(*arguments) == INVALID, arguments


@pytest.mark.parametrize(
    "arguments", [["--help"], ["-h"], ["add", "-h"], ["validate", "--help"], ["check", "-h"]]
)
def test_the_command_prints_its_usage(arguments: list[str]) -> None:
    """Name every form and the exit codes, and exit with zero."""
    output = io.StringIO()
    assert main(arguments, output=output) == 0
    for line in (
        "probantia-registry store add STORE record|event_reference|original FILE...\n",
        "probantia-registry store validate STORE\n",
        "probantia-registry store check STORE HEAD [BASE]\n",
        "Exit 0 added or sound, 2 refused or findings, 3 could not be read, 4 invalid invocation.\n",
    ):
        assert line in output.getvalue()


def test_a_report_that_cannot_be_written_is_unavailable(tmp_path: Path) -> None:
    """Exit with three when the destination of the report is closed, also for a sound store."""
    closed = io.StringIO()
    closed.close()
    assert main(["validate", str(tmp_path)], output=closed) == 3
    assert main(["--help"], output=closed) == 3
    assert main([], output=closed) == 4


def test_the_installed_command_runs_the_group(repository: Repository) -> None:
    """Check a store in a process of its own, with the variables of another repository set."""
    paths = os.pathsep.join(str(Path(path).resolve()) for path in sys.path if path)
    ended = subprocess.run(
        [sys.executable, "-c", PROCESS, "store", "check", "records", "HEAD"],
        cwd=repository.root,
        env={**os.environ, "PYTHONPATH": paths, "GIT_DIR": "x"},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert (ended.returncode, ended.stderr) == (0, "")
    assert json.loads(ended.stdout)["history"]["head"] == repository.head()


def test_the_main_function_takes_the_arguments_and_the_output_of_its_process(
    tmp_path: Path,
) -> None:
    """Call it in a real process without an argument, as the entry point of a console script does."""
    called = subprocess.run(
        [
            sys.executable,
            "-c",
            "import probantia_registry.store_command as m; raise SystemExit(m.main())",
            "validate",
            str(tmp_path),
        ],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, sys.path))},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert (called.returncode, called.stderr) == (0, "")
    assert json.loads(called.stdout)["status"] == "sound"
