# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the query command
"""Ask a store from the command line, now and at a commit, and tell the answers by the exit code."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest

from campaign_records import campaign
from git_repositories import Repository, outside
from order_records import EDITION, in_a_log, trusting
from probantia_registry.chronology import chronology
from probantia_registry.query_command import main
from probantia_registry.questions import Questions
from probantia_registry.records import read_records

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
    """Return a repository with an empty first commit and the whole campaign in the second."""
    made = Repository(tmp_path / "repository")
    made.commit()
    campaign().lay(made.store)
    made.commit()
    return made


def test_each_question_prints_the_whole_answer(repository: Repository) -> None:
    """Print what the module answers, for the folder and for a commit, and exit with zero."""
    made = campaign()
    idea, frame = made.sha("first idea"), made.sha("second frame")
    questions = Questions(read_records(repository.store))
    for asked, answer in (
        (("hypothesis", [idea]), questions.hypothesis(idea)),
        (("experiment", [frame]), questions.experiment(frame)),
        (("model", ["surrogate", "0.3.1"]), questions.model("surrogate", "0.3.1")),
        (("support", [frame]), questions.support(frame)),
    ):
        question, about = asked
        said = json.loads(json.dumps(asdict(answer)))
        expected = {"answer": said, "commit": None, "status": "answered"}
        assert run(question, repository.store, *about) == (0, expected)
        then = {**expected, "commit": repository.head()}
        assert run(question, repository.store, *about, "HEAD") == (0, then)


def test_the_order_of_a_forecast_needs_the_trust_of_the_reader(tmp_path: Path) -> None:
    """Print the answer of the module, and tell a refused file of the reader from a missing one."""
    made, covering, _ = in_a_log()
    made.lay(tmp_path)
    forecast, trust = made.sha("forecast"), tmp_path.with_name("trust.json")
    heads = [{**asdict(covering), "tier": "external_independent"}]
    trust.write_text(json.dumps({"heads": heads, "event_edition": EDITION}, indent=2))
    records = read_records(tmp_path)
    answer = asdict(chronology(records, forecast, trusting(covering)))
    said = json.loads(json.dumps(answer))
    expected = {"answer": said, "commit": None, "status": "answered"}
    assert run("chronology", tmp_path, forecast, trust) == (0, expected)
    assert said["opening"] == "sealed_until_after_registration"
    refused = {"code": "unknown_record", "status": "refused"}
    assert run("chronology", tmp_path, "9b", trust) == (2, refused)
    trust.write_text("{}")
    refused = {"code": "missing_field", "status": "refused"}
    assert run("chronology", tmp_path, forecast, trust) == (2, refused)
    trust.unlink()
    os.mkfifo(trust)
    refused = {"code": "not_regular_file", "status": "refused"}
    assert run("chronology", tmp_path, forecast, trust) == (2, refused)
    trust.unlink()
    unread = {"code": "trust_unavailable", "status": "unavailable"}
    assert run("chronology", tmp_path, forecast, trust) == (3, unread)


def test_a_question_that_the_store_cannot_answer_exits_two(repository: Repository) -> None:
    """Refuse what the store does not hold, now or at the asked commit, each by its code."""
    made = campaign()
    idea, frame = made.sha("first idea"), made.sha("first frame")
    for arguments, code in (
        (("hypothesis", repository.store, "0" * 64), "unknown_record"),
        (("hypothesis", repository.store, frame), "other_node_kind"),
        (("experiment", repository.store, idea, "HEAD"), "other_node_kind"),
        (("hypothesis", repository.store, idea, "HEAD~1"), "unknown_record"),
        (("model", repository.store, "surrogate", "0.4.0"), "unknown_model"),
        (("model", repository.store, "surrogate", "0.3.0", "HEAD~1"), "unknown_model"),
    ):
        assert run(*arguments) == (2, {"code": code, "status": "refused"}), arguments


def test_a_store_with_a_fault_answers_nothing(repository: Repository) -> None:
    """Give the number of findings or of changes instead of an answer that may lack a failure.

    Without the verdict its edge, its withdrawal and its restoration name what is absent.
    """
    made = campaign()
    idea = made.sha("first idea")
    path = f"verdict_ref/{made.sha('against it')}.json"
    for name in (path, f"{path}.sha256"):
        (repository.store / name).unlink()
    code, report = run("hypothesis", repository.store, idea)
    assert (code, report) == (2, {"changes": 0, "findings": 3, "status": "findings"})
    code, report = run("hypothesis", repository.store, idea, "HEAD")
    assert (code, report) == (2, {"changes": 2, "findings": 0, "status": "findings"})


def test_what_could_not_be_read_exits_three(repository: Repository, tmp_path: Path) -> None:
    """Tell a missing store from a commit that nobody knows."""
    for arguments, code in (
        (("hypothesis", tmp_path / "missing", "0" * 64), "store_unavailable"),
        (("hypothesis", repository.store, "0" * 64, "nothing"), "unknown_commit"),
        (("model", outside(tmp_path / "alone"), "surrogate", "0.3.0", "HEAD"), "git_failed"),
    ):
        assert run(*arguments) == (3, {"code": code, "status": "unavailable"}), arguments


def test_other_arguments_are_an_invalid_invocation(tmp_path: Path) -> None:
    """Exit with four for every other form, and look at no file."""
    for arguments in (
        [],
        ["hypothesis"],
        ["hypothesis", tmp_path],
        ["hypothesis", tmp_path, "0", "HEAD", "HEAD"],
        ["model", tmp_path, "surrogate"],
        ["model", tmp_path, "surrogate", "1", "HEAD", "HEAD"],
        ["chronology", tmp_path, "0"],
        ["attempt", tmp_path, "0"],
        ["attempt", "--help"],
        ["hypothesis", tmp_path, "--help"],
        [tmp_path],
    ):
        if arguments == ["hypothesis", tmp_path, "--help"]:
            assert run(*arguments) == (2, {"code": "unknown_record", "status": "refused"})
        else:
            assert run(*arguments) == INVALID, arguments


@pytest.mark.parametrize(
    "arguments", [["--help"], ["-h"], ["model", "--help"], ["experiment", "-h"]]
)
def test_the_command_prints_its_usage(arguments: list[str]) -> None:
    """Name the four questions and the exit codes, and exit with zero."""
    output = io.StringIO()
    assert main(arguments, output=output) == 0
    for line in (
        "probantia-registry query hypothesis STORE SHA256 [COMMIT]\n",
        "probantia-registry query experiment STORE SHA256 [COMMIT]\n",
        "probantia-registry query model STORE MODEL VERSION [COMMIT]\n",
        "probantia-registry query chronology STORE FORECAST TRUST [COMMIT]\n",
        "Exit 0 answered, 2 refused or findings, 3 could not be read, 4 invalid invocation.\n",
    ):
        assert line in output.getvalue()


def test_a_report_that_cannot_be_written_is_unavailable(repository: Repository) -> None:
    """Exit with three when the destination of the report is closed, also for an answer."""
    closed = io.StringIO()
    closed.close()
    idea = campaign().sha("first idea")
    assert main(["hypothesis", str(repository.store), idea], output=closed) == 3
    assert main(["--help"], output=closed) == 3
    assert main([], output=closed) == 4


def process(code: str, *arguments: str, folder: Path) -> tuple[int, str, dict[str, Any]]:
    """Run code in a process of its own, with the variables of another repository set."""
    paths = os.pathsep.join(str(Path(path).resolve()) for path in sys.path if path)
    ended = subprocess.run(
        [sys.executable, "-c", code, *arguments],
        cwd=folder,
        env={**os.environ, "PYTHONPATH": paths, "GIT_DIR": "x"},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    return ended.returncode, ended.stderr, json.loads(ended.stdout)


def test_the_installed_command_runs_the_group(repository: Repository) -> None:
    """Ask about a commit in a process of its own, through the command and through the group."""
    frame = campaign().sha("first frame")
    asked = ("experiment", "records", frame, "HEAD")
    module = "import probantia_registry.query_command as m; raise SystemExit(m.main())"
    for code, arguments in ((PROCESS, ("query", *asked)), (module, asked)):
        ended, error, report = process(code, *arguments, folder=repository.root)
        assert (ended, error, report["commit"]) == (0, "", repository.head())
        assert report["answer"]["counts"]["attempts"] == 5
