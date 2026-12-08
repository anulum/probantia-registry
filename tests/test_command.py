# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — command line tests
"""Run the ``probantia-registry`` command through its one entry point."""

from __future__ import annotations

import io
import json
from typing import Any

from probantia_registry.command import main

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
        assert "  describe  print the declared design (architecture only)\n" in usage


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


def test_a_failing_destination_is_unavailable() -> None:
    """Return 3 or higher when the usage or report cannot be written."""
    closed = io.StringIO()
    closed.close()
    assert main(["--help"], output=closed) == 3
    assert main([], output=closed) == 4
