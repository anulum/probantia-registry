# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — exit codes of the processes of the maintained commands
"""Run commands on accepted, full and closed standard outputs."""

from __future__ import annotations

import ast
import contextlib
import subprocess
import sys
from pathlib import Path

import pytest

from process_exit import run_main

ROOT = Path(__file__).resolve().parents[1]
START = "raise SystemExit(run_main(main))"


def _started(path: Path) -> list[str]:
    """Return the statements a module runs when it is started as a program."""
    return [
        ast.unparse(statement)
        for node in ast.parse(path.read_text(encoding="utf-8")).body
        if isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'"
        for statement in node.body
    ]


COMMANDS = sorted(path.name for path in (ROOT / "tools").glob("*.py") if _started(path))


def test_every_maintained_command_starts_in_the_one_function() -> None:
    """Leave no command that ends its process in a way of its own."""
    assert "preflight.py" in COMMANDS
    assert {name: _started(ROOT / "tools" / name) for name in COMMANDS} == dict.fromkeys(
        COMMANDS, [START]
    )


@pytest.mark.parametrize("name", COMMANDS)
def test_a_command_whose_output_is_refused_ends_with_three(name: str) -> None:
    """End the real process with 3, and without a word, on a full device and on a closed output."""
    command = [sys.executable, str(ROOT / "tools" / name), "--help"]
    with Path("/dev/full").open("wb") as full:
        results = [
            subprocess.run(
                arguments, cwd=ROOT, stdout=full, stderr=subprocess.PIPE, check=False, timeout=300
            )
            for arguments in (command, ["/bin/sh", "-c", 'exec "$@" >&-', "sh", *command])
        ]
    assert [(result.returncode, result.stderr) for result in results] == [(3, b"")] * 2


def _command(code: int, *, stops: bool) -> int:
    print("report")
    if stops:
        raise SystemExit(code)
    return code


@pytest.mark.parametrize("stops", [False, True])
@pytest.mark.parametrize(("code", "refused"), [(0, 3), (2, 3), (3, 3), (4, 4)])
def test_the_command_s_code_is_kept_and_a_refused_report_counts(
    tmp_path: Path, code: int, refused: int, stops: bool
) -> None:
    """Return the command's code, or 3 and higher when the report did not get out."""
    accepted = tmp_path / "report.txt"
    with accepted.open("w", encoding="utf-8") as output, contextlib.redirect_stdout(output):
        assert run_main(lambda: _command(code, stops=stops)) == code
    assert accepted.read_text(encoding="utf-8") == "report\n"
    with Path("/dev/full").open("w", encoding="utf-8") as full:
        with contextlib.redirect_stdout(full):
            assert run_main(lambda: _command(code, stops=stops)) == refused
        full.flush()
    with Path("/dev/null").open("w", encoding="utf-8") as closed:
        pass
    for absent in (None, closed):
        with contextlib.redirect_stdout(absent):
            assert run_main(lambda: _command(code, stops=stops)) == refused


def test_a_command_that_stops_with_a_message_keeps_it() -> None:
    """Leave a message instead of a code to the interpreter, which prints it and ends with 1."""
    with pytest.raises(SystemExit) as stopped:
        run_main(lambda: sys.exit("the reason"))
    assert stopped.value.code == "the reason"
