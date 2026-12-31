# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — graph command
"""Add a whole graph of records to a store from one draft, or only check it, and print a report.

``check`` makes every record of the draft, holds them together with the records of the store and
prints their digests. ``add`` does the same and then writes them:

.. code-block:: text

    probantia-registry graph check STORE DRAFT
    probantia-registry graph add STORE DRAFT

Examples
--------
>>> import tempfile
>>> with tempfile.TemporaryDirectory() as folder:
...     main(["check", folder, f"{folder}/draft.json"])
{"code": "file_unavailable", "status": "unavailable", "where": "draft"}
3
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from probantia_registry._command_report import emit, invalid_invocation, report
from probantia_registry._graph_add import take_draft

__all__ = ["main"]

_USAGE = (
    "usage: probantia-registry graph check STORE DRAFT\n"
    "       probantia-registry graph add STORE DRAFT\n"
    "Exit 0 sound or added, 2 refused or findings, 3 could not be read, 4 invalid invocation.\n"
)
_ACTIONS = ("add", "check")


def main(argv: Sequence[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run the graph command and print one JSON report.

    Parameters
    ----------
    argv : Sequence[str] | None
        ``check STORE DRAFT`` or ``add STORE DRAFT``; the process arguments when omitted.
        ``--help``, alone or after one of the two, prints usage.
    output : TextIO | None
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        Zero when the store is sound with the draft, and with ``add`` when everything lies in it.
        2 when the draft is refused or the store would have a finding, 3 when a file or the store
        could not be read or written or the report cannot be written, and 4 for an invalid
        invocation. Help exits zero.
    """
    stream = sys.stdout if output is None else output
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[-1:] in (["--help"], ["-h"]) and (
        len(arguments) == 1 or (len(arguments) == 2 and arguments[0] in _ACTIONS)
    ):
        return emit(stream, _USAGE, 0)
    if len(arguments) != 3 or arguments[0] not in _ACTIONS:
        return invalid_invocation(stream)
    action, store, draft = arguments
    return report(stream, *take_draft(Path(store), Path(draft), write=action == "add"))
