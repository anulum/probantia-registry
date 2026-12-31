# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — snapshots of the command's reports
"""Compare every report of the command with its recorded text.

The recorded texts are in ``tests/__snapshots__``. A deliberate change of a report renews them with
``pytest tests/test_report_snapshots.py --snapshot-update``; the difference is then part of the reviewed change.
"""

from __future__ import annotations

import io

import pytest
from syrupy.assertion import SnapshotAssertion

from probantia_registry import __version__
from probantia_registry.command import main


@pytest.mark.parametrize(
    "arguments",
    [
        ["--help"],
        ["describe"],
        ["describe", "--help"],
        ["describe", "now"],
        ["graph", "--help"],
        ["graph", "check", "no-such-store", "no-such-draft.json"],
        ["store", "--help"],
        ["store", "validate", "no-such-store"],
        ["store", "validate"],
        ["unknown"],
    ],
    ids=" ".join,
)
def test_the_report_is_the_recorded_one(arguments: list[str], snapshot: SnapshotAssertion) -> None:
    """Print exactly the recorded text and exit code; the version is the one part left open."""
    stream = io.StringIO()
    code = main(arguments, output=stream)
    text = stream.getvalue().replace(f'"{__version__}"', '"VERSION"')
    assert f"exit {code}\n{text}" == snapshot
