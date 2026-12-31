# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — command line tests
"""Run the ``probantia-registry`` command through its one entry point."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from probantia_registry.command import main, run

INVALID = {"code": "invalid_arguments", "status": "invalid_invocation"}


def _run(arguments: list[str]) -> tuple[int, dict[str, Any]]:
    """Run the command in process and return its exit code and parsed report."""
    stream = io.StringIO()
    code = main(arguments, output=stream)
    return code, json.loads(stream.getvalue())


def test_help_lists_the_groups() -> None:
    """Print the groups and exit zero for both help flags."""
    for flag in ("--help", "-h"):
        stream = io.StringIO()
        assert main([flag], output=stream) == 0
        usage = stream.getvalue()
        assert usage.startswith("usage: probantia-registry GROUP ARGUMENTS\n")
        assert "  describe  print the declared state of the project\n" in usage
        assert "  graph     add many records to a store from one draft, or check" in usage
        assert "  query     ask a store what became of its records and what they rest on\n" in usage
        assert (
            "  store     add files to a store of records, check it and its git history\n" in usage
        )


def test_a_missing_or_unknown_group_is_an_invalid_invocation() -> None:
    """Refuse with exit 4 unless the first argument names a group exactly."""
    for arguments in (
        [],
        ["admit"],
        ["Describe"],
        ["describes"],
        ["--version"],
        ["--help", "describe"],
    ):
        assert _run(arguments) == (4, INVALID)


def test_the_describe_group_receives_the_remaining_arguments() -> None:
    """Pass everything after ``describe`` to the describe command unchanged."""
    code, report = _run(["describe"])
    assert (code, report["status"], report["repository"]) == (0, "described", "PROBANTIA-REGISTRY")
    assert _run(["describe", "now"]) == (4, INVALID)


def test_the_store_group_receives_the_remaining_arguments(tmp_path: Path) -> None:
    """Pass everything after ``store`` to the store command unchanged."""
    code, report = _run(["store", "validate", str(tmp_path)])
    assert (code, report["status"]) == (0, "sound")
    assert _run(["store"]) == _run(["store", "validate"]) == (4, INVALID)


def test_the_query_group_receives_the_remaining_arguments(tmp_path: Path) -> None:
    """Pass everything after ``query`` to the query command unchanged."""
    asked = _run(["query", "hypothesis", str(tmp_path), "0" * 64])
    assert asked == (2, {"code": "unknown_record", "status": "refused"})
    assert _run(["query"]) == _run(["query", "hypothesis"]) == (4, INVALID)


def test_a_failing_destination_is_unavailable() -> None:
    """Return 3 or higher when the usage or report cannot be written."""
    closed = io.StringIO()
    closed.close()
    assert main(["--help"], output=closed) == 3
    assert main([], output=closed) == 4


PROCESS = "import sys; from probantia_registry.command import run; sys.exit(run())"
REFUSED_OUTPUT = [(["--help"], 3), (["describe", "--help"], 3), (["unknown"], 4)]


def _process(
    arguments: list[str], output: int | None, *, closed: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run the command in a process of its own, on this standard output or on a closed one."""
    command_line = [sys.executable, "-c", PROCESS, *arguments]
    return subprocess.run(
        ["/bin/sh", "-c", 'exec "$@" >&-', "sh", *command_line] if closed else command_line,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, sys.path))},
        stdout=output,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
        timeout=300,
    )


@pytest.mark.parametrize(("arguments", "code"), REFUSED_OUTPUT)
def test_a_process_whose_output_is_refused_keeps_the_documented_exit_code(
    arguments: list[str], code: int
) -> None:
    """End with 3 or higher, and without a word, on a full device, a broken pipe and a closed output."""
    with Path("/dev/full").open("wb") as full:
        results = [_process(arguments, full.fileno())]
    reader, writer = os.pipe()
    os.close(reader)
    try:
        results.append(_process(arguments, writer))
    finally:
        os.close(writer)
    results.append(_process(arguments, None, closed=True))
    assert [(result.returncode, result.stderr) for result in results] == [(code, "")] * 3


@pytest.mark.parametrize(("arguments", "code"), REFUSED_OUTPUT)
def test_run_empties_a_refused_output_and_reports_it(arguments: list[str], code: int) -> None:
    """Return 3 or higher, and leave nothing behind that a later flush would refuse again."""
    with Path("/dev/full").open("w", encoding="utf-8") as full:
        with contextlib.redirect_stdout(full):
            assert run(arguments) == code
        full.flush()
    with Path("/dev/null").open("w", encoding="utf-8") as closed:
        pass
    for absent in (None, closed):
        with contextlib.redirect_stdout(absent):
            assert run(arguments) == code


def test_run_writes_what_main_writes(tmp_path: Path) -> None:
    """Return the code of ``main`` and write the same text when the output takes it."""
    for arguments, code in ((["--help"], 0), (["describe", "--help"], 0), (["unknown"], 4)):
        path = tmp_path / "output.txt"
        with path.open("w", encoding="utf-8") as output, contextlib.redirect_stdout(output):
            assert run(arguments) == code
        expected = io.StringIO()
        assert main(arguments, output=expected) == code
        assert path.read_text(encoding="utf-8") == expected.getvalue()


def test_the_main_function_takes_the_arguments_and_the_output_of_its_process() -> None:
    """Call it in a real process without an argument, as the entry point of a console script does."""
    called = subprocess.run(
        [
            sys.executable,
            "-c",
            "import probantia_registry.command as m; raise SystemExit(m.main())",
            "-h",
        ],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, sys.path))},
        capture_output=True,
        text=True,
        check=False,
    )
    assert (called.returncode, called.stderr) == (0, "")
    assert called.stdout.startswith("usage: ")
