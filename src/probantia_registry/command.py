# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — command line
"""Run the ``probantia-registry`` command: one entry point, one subcommand group per part.

The command carries the project's name. Its groups are ``describe``, ``graph``, ``query`` and
``store``:

.. code-block:: text

    probantia-registry describe
    probantia-registry graph check STORE DRAFT
    probantia-registry graph add STORE DRAFT
    probantia-registry query hypothesis STORE SHA256 [COMMIT]
    probantia-registry query experiment STORE SHA256 [COMMIT]
    probantia-registry query model STORE MODEL VERSION [COMMIT]
    probantia-registry query chronology STORE FORECAST TRUST [COMMIT]
    probantia-registry query support STORE SHA256 [COMMIT]
    probantia-registry store add STORE record|event_reference|original FILE...
    probantia-registry store validate STORE
    probantia-registry store check STORE HEAD [BASE]

Everything after the group name goes unchanged to the group's own entry point,
:func:`probantia_registry.describe.main`, :func:`probantia_registry.graph_command.main`,
:func:`probantia_registry.query_command.main` or :func:`probantia_registry.store_command.main`.
That entry point writes the report and chooses the exit code.
"""

from __future__ import annotations

import io
import os
import sys
from collections.abc import Sequence
from typing import Protocol, TextIO

from probantia_registry import describe, graph_command, query_command, store_command
from probantia_registry._command_report import emit, invalid_invocation

__all__ = ["main", "run"]


class _Group(Protocol):
    """The entry point of one subcommand group."""

    def __call__(self, argv: Sequence[str] | None = None, *, output: TextIO | None = None) -> int:
        """Run the group with its own arguments and return its exit code."""
        ...


_GROUPS: dict[str, _Group] = {
    "describe": describe.main,
    "graph": graph_command.main,
    "query": query_command.main,
    "store": store_command.main,
}

_USAGE = (
    "usage: probantia-registry GROUP ARGUMENTS\n"
    "groups:\n"
    "  describe  print the declared state of the project\n"
    "  graph     add many records to a store from one draft, or check them first\n"
    "  query     ask a store what became of its records and what they rest on\n"
    "  store     add files to a store of records, check it and its git history\n"
    "Run 'probantia-registry GROUP --help' for a group's usage.\n"
    "Exit 0 done, answered, added or sound, 2 refused or findings, 3 could not be read, 4 invalid invocation.\n"
)


def main(argv: Sequence[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run one subcommand group and return its exit code.

    Parameters
    ----------
    argv : Sequence[str] | None
        The group name followed by that group's arguments, for example ``store validate STORE``.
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
        return emit(stream, _USAGE, 0)
    group = _GROUPS.get(arguments[0]) if arguments else None
    if group is None:
        return invalid_invocation(stream)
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
