# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — external link report verdict
"""Judge the report of the external link check that runs on GitHub.

The funding page answers readers and refuses some of GitHub's machines with 403, although the
link is right. This command therefore decides about the hosted run: a 403 of exactly that page
is named as not verified, and every other link that failed is refused, as is every other
failure of that page. ``make link-check`` makes no such difference.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, TextIO

from process_exit import run_main

__all__ = ["FUNDING_PAGE", "main", "verdict"]

#: The one page whose refusal of a hosted machine is not a broken link.
FUNDING_PAGE = "https://buymeacoffee.com/anulum"
#: The one answer that counts as such a refusal.
FORBIDDEN = 403
#: The members of a report that list failed links, each with the member that counts them.
FAILURES = (("error_map", "errors"), ("timeout_map", "timeouts"))
#: The counters that together hold every link of a complete report.
OUTCOMES = ("successful", "excludes", "unsupported", "errors", "timeouts")
#: The exit code of each status.
EXIT_CODES = (("pass", 0), ("refused", 2), ("unavailable", 3), ("invalid", 4))
#: A report of this repository has a few kilobytes; a larger file is not read.
MAX_BYTES = 8_388_608


def _read(path: Path) -> dict[str, Any]:
    """Return the document of a report, or raise ValueError with the reason."""
    try:
        if path.stat().st_size <= MAX_BYTES:
            document: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            return document
    except (OSError, ValueError, RecursionError):
        raise ValueError("report_unreadable") from None
    raise ValueError("report_too_large")


def _failures(document: dict[str, Any]) -> list[dict[str, object]]:
    """Return place, address and answer of every failed link of a complete report, or raise ValueError."""
    if document["total"] - document["excludes"] - document["unsupported"] < 1:
        raise ValueError("no_link_was_checked")
    if document["total"] != sum(document[name] for name in OUTCOMES):
        raise ValueError("report_incomplete")
    failures: list[dict[str, object]] = []
    for member, counter in FAILURES:
        listed = [
            {
                "path": path,
                "line": link["span"]["line"],
                "url": link["url"],
                "answer": link["status"].get("code"),
            }
            for path, links in document[member].items()
            for link in links
        ]
        if len(listed) != document[counter]:
            raise ValueError("report_incomplete")
        failures += listed
    return failures


def verdict(report: Path) -> dict[str, object]:
    """Judge the JSON report of one external link check.

    Parameters
    ----------
    report : pathlib.Path
        The file the link checker wrote its JSON report to.

    Returns
    -------
    dict[str, object]
        ``status`` is ``pass``, ``refused`` or ``unavailable``. ``not_verified`` names path and
        line of each link to the funding page that was answered with 403; ``findings`` names
        path, line, address and answer of every other failed link, the answer being ``None``
        where the server gave none; ``reason`` tells why the report could not be judged.
    """
    try:
        document = _read(report)
        failures = _failures(document)
    except (AttributeError, KeyError, TypeError):
        return {"gate": "external_links", "status": "unavailable", "reason": "report_malformed"}
    except ValueError as error:
        return {"gate": "external_links", "status": "unavailable", "reason": str(error)}
    refusal = {"url": FUNDING_PAGE, "answer": FORBIDDEN}
    unverified = [link for link in failures if refusal.items() <= link.items()]
    findings = [link for link in failures if link not in unverified]
    return {
        "gate": "external_links",
        "status": "refused" if findings else "pass",
        "links": document["total"],
        "not_verified": unverified,
        "findings": findings,
    }


def main(argv: list[str] | None = None, *, output: TextIO | None = None) -> int:
    """Print the verdict on the external link check as one JSON document.

    Parameters
    ----------
    argv : list[str] or None
        ``--report FILE``. Defaults to the process arguments.
    output : TextIO or None
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        0 when no link failed but the funding page with 403; 2 with any other failed link; 3
        when no complete report can be read or the verdict cannot be written; 4 for an invalid
        invocation.
    """
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    parser.add_argument("--report", type=Path, required=True)
    try:
        args, unknown = parser.parse_known_args(argv)
    except argparse.ArgumentError:
        unknown = ["invalid"]
    result = (
        {"gate": "external_links", "status": "invalid", "reason": "arguments"}
        if unknown
        else verdict(args.report)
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
