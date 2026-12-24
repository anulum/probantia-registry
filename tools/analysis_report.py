# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — source-analysis verdict
"""Read the SARIF reports of the source analysis and refuse every finding and every gap.

The analysis itself ends successfully whatever it finds, and also when it could not parse a
file. This command therefore decides: a report passes only when it is complete, names every
Python file of the maintained directories as analysed, and contains no result.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, TextIO

from process_exit import run_main

__all__ = ["DIRECTORIES", "main", "verdict"]

#: The directories the analysis is configured to read, as the workflow names them.
DIRECTORIES = ("src", "tools", "tests", "benchmarks")
#: The notification the analysis writes once for each file it has taken in.
ANALYSED = "py/diagnostics/successfully-extracted-files"
#: Levels of a notification that leave an analysis whole. SARIF reads an absent level as a warning.
INFORMATIVE = frozenset({"none", "note"})
#: The exit code of each status.
EXIT_CODES = (("pass", 0), ("refused", 2), ("unavailable", 3), ("invalid", 4))
#: A report of this repository has a few megabytes; a larger file is not read.
MAX_BYTES = 67_108_864


def _read(path: Path) -> dict[str, Any]:
    """Return the document of one report, or raise ValueError with the reason."""
    try:
        if path.stat().st_size <= MAX_BYTES:
            document: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            return document
    except (OSError, ValueError, RecursionError):
        raise ValueError("report_unreadable") from None
    raise ValueError("report_too_large")


def _place(item: dict[str, Any]) -> tuple[str, int]:
    """Return the path and line of a result or notification, empty and 0 where it names none."""
    if not item.get("locations"):
        return "", 0
    where = item["locations"][0]["physicalLocation"]
    return where["artifactLocation"]["uri"], where.get("region", {}).get("startLine", 0)


def _run(run: dict[str, Any]) -> tuple[list[dict[str, object]], set[str]]:
    """Return the findings and the analysed files of one complete run, or raise ValueError."""
    invocations, results = run["invocations"], run["results"]
    if not invocations or not any(part.get("rules") for part in run["tool"]["extensions"]):
        raise ValueError("no_rule_was_run")
    analysed: set[str] = set()
    findings: list[dict[str, object]] = []
    for invocation in invocations:
        if invocation.get("executionSuccessful") is not True:
            raise ValueError("unsuccessful_run")
        for notice in invocation.get("toolExecutionNotifications", []):
            path, line = _place(notice)
            if notice["descriptor"]["id"] == ANALYSED:
                analysed.add(path)
            if notice.get("level", "warning") not in INFORMATIVE:
                findings.append({"rule": notice["descriptor"]["id"], "path": path, "line": line})
    for result in results:
        path, line = _place(result)
        findings.append({"rule": result["ruleId"], "path": path, "line": line})
    return findings, analysed


def verdict(root: Path, reports: Path) -> dict[str, object]:
    """Judge every SARIF report of a directory against the maintained Python files.

    Parameters
    ----------
    root : pathlib.Path
        The analysed checkout.
    reports : pathlib.Path
        The directory the analysis wrote its ``*.sarif`` files to.

    Returns
    -------
    dict[str, object]
        ``status`` is ``pass``, ``refused`` or ``unavailable``. ``findings`` names rule, path
        and line of each result and of each notification that a file was not read whole;
        ``not_analysed`` names the Python files no report mentions; ``reason`` tells why a
        report could not be judged. Messages of the analysis are not repeated.
    """
    findings: list[dict[str, object]] = []
    analysed: set[str] = set()
    files = sorted(reports.glob("*.sarif"))
    reason = "" if files else "no_report"
    for path in files:
        try:
            document = _read(path)
            if document["version"] != "2.1.0" or not document["runs"]:
                raise ValueError("no_run")
            for run in document["runs"]:
                found, read = _run(run)
                findings += found
                analysed |= read
        except (AttributeError, KeyError, TypeError):
            reason = "report_malformed"
        except ValueError as error:
            reason = str(error)
    if reason:
        return {"gate": "source_analysis", "status": "unavailable", "reason": reason}
    expected = {
        path.relative_to(root).as_posix()
        for name in DIRECTORIES
        for path in (root / name).rglob("*.py")
    }
    missing = sorted(expected - analysed)
    return {
        "gate": "source_analysis",
        "status": "refused" if findings or missing or not expected else "pass",
        "analysed": len(expected & analysed),
        "findings": findings,
        "not_analysed": missing,
    }


def main(argv: list[str] | None = None, *, output: TextIO | None = None) -> int:
    """Print the verdict on the source analysis as one JSON document.

    Parameters
    ----------
    argv : list[str] or None
        ``--reports DIRECTORY [--root PATH]``. Defaults to the process arguments.
    output : TextIO or None
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        0 without a finding over every maintained Python file; 2 with a finding or a file that
        was not analysed; 3 when no complete report can be read or the verdict cannot be
        written; 4 for an invalid invocation.
    """
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--reports", type=Path, required=True)
    try:
        args, unknown = parser.parse_known_args(argv)
    except argparse.ArgumentError:
        unknown = ["invalid"]
    result = (
        {"gate": "source_analysis", "status": "invalid", "reason": "arguments"}
        if unknown
        else verdict(args.root.resolve(), args.reports)
    )
    code = dict(EXIT_CODES)[str(result["status"])]
    stream = sys.stdout if output is None else output
    try:
        stream.write(json.dumps(result, sort_keys=True) + "\n")
        stream.flush()
    except (OSError, ValueError):
        return max(3, code)
    return code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
