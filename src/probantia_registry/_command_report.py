# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — one-line command reports
"""Write the one JSON report of a command, with an exit code that a failing destination raises."""

from __future__ import annotations

import json
from typing import TextIO

from probantia_registry._strict_json import JsonValue
from probantia_registry.findings import HistoryUnavailableError, StoreTooLargeError


def emit(output: TextIO, text: str, code: int) -> int:
    """Write and flush one text; a destination that fails turns the exit code into 3 or higher."""
    try:
        output.write(text)
        output.flush()
    except (OSError, ValueError):
        return max(3, code)
    return code


def report(output: TextIO, content: dict[str, JsonValue], code: int) -> int:
    """Write one report as a line of JSON."""
    return emit(
        output,
        json.dumps(content, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n",
        code,
    )


def invalid_invocation(output: TextIO) -> int:
    """Report arguments that the usage does not know."""
    return report(output, {"status": "invalid_invocation", "code": "invalid_arguments"}, 4)


def unavailable(error: OSError | StoreTooLargeError | HistoryUnavailableError) -> str:
    """Return the code for what stopped the reading of a store, without the words of the system."""
    if isinstance(error, OSError):
        return "store_unavailable"
    return error.code
