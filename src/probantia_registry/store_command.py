# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — checking a store from the command line
"""Check a store, alone or together with its git history, and print one JSON report.

``validate`` looks at the files as they lie in the folder. ``check`` does the same, then checks
that every commit only added records and that the folder is the newest commit:

.. code-block:: text

    probantia-registry store validate STORE
    probantia-registry store check STORE HEAD [BASE]

Examples
--------
>>> import tempfile
>>> with tempfile.TemporaryDirectory() as folder:
...     main(["validate", folder])
{"counts": {"edges": 0, "event_references": 0, "nodes": 0, "originals": 0, "unarchived": 0}, "findings": [], "status": "sound"}
0
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from probantia_registry._command_report import emit, invalid_invocation, report
from probantia_registry._strict_json import JsonValue
from probantia_registry.findings import HistoryUnavailableError, StoreTooLargeError
from probantia_registry.history import HistoryReport, check_history
from probantia_registry.validation import StoreReport, validate_store

__all__ = ["main"]

_USAGE = (
    "usage: probantia-registry store validate STORE\n"
    "       probantia-registry store check STORE HEAD [BASE]\n"
    "Exit 0 sound, 2 findings, 3 could not be read, 4 invalid invocation.\n"
)
_ARGUMENTS = {"validate": (1,), "check": (2, 3)}


def _store_report(found: StoreReport) -> dict[str, JsonValue]:
    """Return what a report says about the files of a store."""
    return {
        "counts": {
            "nodes": found.nodes,
            "edges": found.edges,
            "event_references": found.event_references,
            "originals": found.originals,
            "unarchived": found.unarchived,
        },
        "findings": [
            {"path": one.path, "reason": one.reason, "about": one.about} for one in found.findings
        ],
    }


def _history_report(found: HistoryReport) -> dict[str, JsonValue]:
    """Return what a report says about the history of a store."""
    return {
        "head": found.head,
        "base": found.base,
        "commits": found.commits,
        "changes": [
            {
                "commit": one.commit,
                "path": one.path,
                "reason": one.reason,
                "about": one.about,
            }
            for one in found.changes
        ],
    }


def _unavailable(error: OSError | StoreTooLargeError | HistoryUnavailableError) -> str:
    """Return the code for what stopped a check, without the words of the system."""
    if isinstance(error, OSError):
        return "store_unavailable"
    return error.code


def main(argv: Sequence[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run the store command and print one JSON report.

    Parameters
    ----------
    argv : Sequence[str] | None
        ``validate STORE`` or ``check STORE HEAD [BASE]``; the process arguments when omitted.
        ``--help``, alone or after one of the two, prints usage.
    output : TextIO | None
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        Zero when nothing was found, 2 for findings, 3 when the store or its history could not be
        read or the report cannot be written, and 4 for an invalid invocation. Help exits zero.
        When only the history could not be read, the report still holds what was found in the
        files.
    """
    stream = sys.stdout if output is None else output
    arguments = list(sys.argv[1:] if argv is None else argv)
    asked, *given = arguments or [""]
    if arguments[-1:] in (["--help"], ["-h"]) and (
        len(arguments) == 1 or (len(arguments) == 2 and asked in _ARGUMENTS)
    ):
        return emit(stream, _USAGE, 0)
    if len(given) not in _ARGUMENTS.get(asked, ()):
        return invalid_invocation(stream)
    store, *commits = given
    content: dict[str, JsonValue] = {}
    try:
        files = validate_store(Path(store))
        content |= _store_report(files)
        sound = files.sound
        if commits:
            history = check_history(Path(store), *commits)
            content["history"] = _history_report(history)
            sound = sound and history.sound
    except (OSError, StoreTooLargeError, HistoryUnavailableError) as error:
        return report(stream, {**content, "status": "unavailable", "code": _unavailable(error)}, 3)
    return report(
        stream, {**content, "status": "sound" if sound else "findings"}, 0 if sound else 2
    )
