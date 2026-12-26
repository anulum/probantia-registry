# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — command line
"""Run the ``probantia-registry`` command: one entry point, one subcommand group per part.

The command carries the project's name. Its one group is ``describe``:

.. code-block:: text

    probantia-registry describe

Everything after the group name goes unchanged to the group's own entry point, here
:func:`probantia_registry.describe.main`. That entry point writes the report and chooses the
exit code.
"""

from __future__ import annotations

import io
import json
import os
import sys
from collections.abc import Sequence
from typing import Protocol, TextIO

from probantia_registry import describe

__all__ = ["main", "run"]


class _Group(Protocol):
    """The entry point of one subcommand group."""

    def __call__(self, argv: Sequence[str] | None = None, *, output: TextIO | None = None) -> int:
        """Run the group with its own arguments and return its exit code."""
        ...


_GROUPS: dict[str, _Group] = {"describe": describe.main}


def _emit(output: TextIO, text: str, code: int) -> int:
    """Write and flush the usage or the invocation report; a failing destination gives 3 or higher."""
    try:
        output.write(text)
        output.flush()
    except (OSError, ValueError):
        return max(3, code)
    return code


_USAGE = (
    "usage: probantia-registry GROUP ARGUMENTS\n"
    "groups:\n"
    "  describe  print the declared design (architecture only)\n"
    "Run 'probantia-registry GROUP --help' for a group's usage.\n"
    "Exit 0 described, 2 refused, 3 unavailable input, 4 invalid invocation.\n"
)


def main(argv: Sequence[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run one subcommand group and return its exit code.

    Parameters
    ----------
    argv : Sequence[str] | None
        The group name followed by that group's arguments, for example ``describe``.
        Defaults to the process arguments. ``--help`` prints the groups.
    output : TextIO | None
        Report destination, defaulting to standard output. It is passed on to the group.

    Returns
    -------
    int
        The group's exit code. 4, with a JSON ``invalid_invocation`` report, when no
        known group is named. Help exits zero.

    Examples
    --------
    >>> main(["unknown"])
    {"code": "invalid_arguments", "status": "invalid_invocation"}
    4
    """
    stream = sys.stdout if output is None else output
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments in (["--help"], ["-h"]):
        return _emit(stream, _USAGE, 0)
    group = _GROUPS.get(arguments[0]) if arguments else None
    if group is None:
        report = {"code": "invalid_arguments", "status": "invalid_invocation"}
        return _emit(stream, json.dumps(report, sort_keys=True, ensure_ascii=False) + "\n", 4)
    return group(arguments[1:], output=stream)


def run(argv: Sequence[str] | None = None) -> int:
    """Run the command on the standard output of its process; the installed command starts here.

    Parameters
    ----------
    argv : Sequence[str] | None
        The arguments of :func:`main`. Defaults to the process arguments.

    Returns
    -------
    int
        The exit code of :func:`main`, and 3 or higher when standard output is closed or does not
        take the report.

    Notes
    -----
    What standard output refused stays in its buffer. The interpreter would write it again at its
    end, fail and exit with 120. The buffer is therefore emptied into the null device first, and
    standard output leads there afterwards.
    """
    output: TextIO | None = sys.stdout
    if output is None or output.closed:
        return max(3, main(argv, output=io.StringIO()))
    code = main(argv, output=output)
    try:
        output.flush()
    except OSError:
        nowhere = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nowhere, output.fileno())
        os.close(nowhere)
        return max(3, code)
    return code
