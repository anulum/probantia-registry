# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — asking a store from the command line
"""Ask a store about its records and print a JSON report: what became of them, and what they rest on.

Each question can be asked about the folder as it lies or, with a commit, about the store as it
stood then:

.. code-block:: text

    probantia-registry query hypothesis STORE SHA256 [COMMIT]
    probantia-registry query experiment STORE SHA256 [COMMIT]
    probantia-registry query model STORE MODEL VERSION [COMMIT]
    probantia-registry query chronology STORE FORECAST TRUST [COMMIT]
    probantia-registry query support STORE SHA256 [COMMIT]

``TRUST`` is a file of the reader, outside the store: the published heads of logs and the edition of
the events that they accept (:func:`probantia_registry.chronology.parse_trust`).

Examples
--------
>>> import tempfile
>>> with tempfile.TemporaryDirectory() as folder:
...     main(["hypothesis", folder, "9b"])
{"code": "unknown_record", "status": "refused"}
2
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import TextIO, cast

from probantia_admission.payload import RecordError

from probantia_registry._command_report import emit, invalid_invocation, report, unavailable
from probantia_registry._store_files import read_outside
from probantia_registry._strict_json import JsonValue
from probantia_registry.answers import (
    ExperimentAnswer,
    HypothesisAnswer,
    ModelVersionAnswer,
    SupportAnswer,
)
from probantia_registry.chronology import Chronology, chronology, parse_trust
from probantia_registry.findings import (
    HistoryUnavailableError,
    StoreError,
    StoreTooLargeError,
)
from probantia_registry.questions import QuestionError, Questions
from probantia_registry.records import Records, UnsoundStoreError, read_records

__all__ = ["main"]

type _Answer = HypothesisAnswer | ExperimentAnswer | ModelVersionAnswer | Chronology | SupportAnswer

_USAGE = (
    "usage: probantia-registry query hypothesis STORE SHA256 [COMMIT]\n"
    "       probantia-registry query experiment STORE SHA256 [COMMIT]\n"
    "       probantia-registry query model STORE MODEL VERSION [COMMIT]\n"
    "       probantia-registry query chronology STORE FORECAST TRUST [COMMIT]\n"
    "       probantia-registry query support STORE SHA256 [COMMIT]\n"
    "Exit 0 answered, 2 refused or findings, 3 could not be read, 4 invalid invocation.\n"
)


class _TrustUnreadableError(Exception):
    """The file of the reader cannot be read, which says nothing about the store."""


def _chronology(records: Records, about: Sequence[str]) -> Chronology:
    """Ask for the order of a forecast, with the trust that lies in a file of the reader."""
    forecast, trust = about
    try:
        data = read_outside(Path(trust))
    except OSError as error:
        raise _TrustUnreadableError from error
    return chronology(records, forecast, parse_trust(data))


#: Each question with the number of words that say what it is about.
_ASKED: dict[str, tuple[int, Callable[[Records, Sequence[str]], _Answer]]] = {
    "hypothesis": (1, lambda records, about: Questions(records).hypothesis(about[0])),
    "experiment": (1, lambda records, about: Questions(records).experiment(about[0])),
    "model": (2, lambda records, about: Questions(records).model(about[0], about[1])),
    "chronology": (2, _chronology),
    "support": (1, lambda records, about: Questions(records).support(about[0])),
}


def main(argv: Sequence[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run the query command and print one JSON report.

    Parameters
    ----------
    argv : Sequence[str] | None
        The question, the store, what the question is about, and a commit when the state at that
        commit is asked for; the process arguments when omitted. ``--help``, alone or after a
        question, prints usage.
    output : TextIO | None
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        Zero for an answer, 2 when the store holds nothing that the question is about or is not
        sound or when the file of the reader is refused, 3 when the store, its history or that file
        could not be read or the report cannot be written, and 4 for an invalid invocation. Help
        exits zero. For a store that is not sound the report
        holds the number of findings, and the ``store`` command names them.
    """
    stream = sys.stdout if output is None else output
    arguments = list(sys.argv[1:] if argv is None else argv)
    question, *given = arguments or [""]
    if arguments[-1:] in (["--help"], ["-h"]) and (
        len(arguments) == 1 or (len(arguments) == 2 and question in _ASKED)
    ):
        return emit(stream, _USAGE, 0)
    words, ask = _ASKED.get(question, (0, None))
    if ask is None or len(given) - 1 - words not in (0, 1):
        return invalid_invocation(stream)
    store, about, commit = given[0], given[1 : 1 + words], [*given[1 + words :], None][0]
    try:
        records = read_records(Path(store), commit)
        answer = ask(records, about)
    except UnsoundStoreError as error:
        found: dict[str, JsonValue] = {"findings": error.findings, "changes": error.changes}
        return report(stream, {"status": "findings", **found}, 2)
    except (QuestionError, RecordError) as error:
        return report(stream, {"status": "refused", "code": error.code}, 2)
    except StoreError as error:  # the file with the trust; the faults of a store are findings
        return report(stream, {"status": "refused", "code": error.reason}, 2)
    except _TrustUnreadableError:
        return report(stream, {"status": "unavailable", "code": "trust_unavailable"}, 3)
    except (OSError, StoreTooLargeError, HistoryUnavailableError) as error:
        return report(stream, {"status": "unavailable", "code": unavailable(error)}, 3)
    # The entries hold texts, numbers, tuples and mappings only, which JSON writes as they are.
    said = cast("dict[str, JsonValue]", asdict(answer))
    return report(stream, {"status": "answered", "commit": records.commit, "answer": said}, 0)
