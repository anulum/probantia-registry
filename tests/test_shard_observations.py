# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — test observations of one CI shard
"""Record the phases of real pytest sessions through the shard observation plugin."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]


def test_each_phase_is_recorded_with_its_defining_file(
    pytester: pytest.Pytester, tmp_path: Path
) -> None:
    """Write one line per phase, naming the defining file, the outcome and the duration."""
    pytester.makeini("[pytest]\n")
    pytester.makepyfile(
        test_sample=(
            "import pytest\n\n\ndef test_pass():\n    pass\n\n\n"
            "@pytest.mark.skip\ndef test_skip():\n    pass\n\n\n"
            "def test_fail():\n    assert False\n"
        )
    )
    target = tmp_path / "nested/observations.jsonl"
    result = pytester.runpytest("-p", "shard_observations", f"--shard-observations={target}")
    result.assert_outcomes(passed=1, skipped=1, failed=1)
    rows = [json.loads(line) for line in target.read_text().splitlines()]
    assert {(row["nodeid"].split("::")[1], row["when"], row["outcome"]) for row in rows} >= {
        ("test_pass", "call", "passed"),
        ("test_skip", "setup", "skipped"),
        ("test_fail", "call", "failed"),
    }
    assert {row["file"] for row in rows} == {"test_sample.py"}
    assert all(row["duration"] >= 0 for row in rows)


def test_without_the_option_nothing_is_recorded(pytester: pytest.Pytester) -> None:
    """Load the plugin without an observation file and leave no observations behind."""
    pytester.makeini("[pytest]\n")
    pytester.makepyfile(test_sample="def test_pass():\n    pass\n")
    result = pytester.runpytest("-p", "shard_observations")
    result.assert_outcomes(passed=1)
    assert not list(pytester.path.rglob("*.jsonl"))


def test_a_relative_path_survives_a_test_that_changes_directory(
    pytester: pytest.Pytester, tmp_path: Path
) -> None:
    """Keep recording when a test changes the working directory after the session started."""
    pytester.makeini("[pytest]\n")
    pytester.makepyfile(
        test_moves=(
            "import os\n\n\ndef test_move(tmp_path):\n    os.chdir(tmp_path)\n\n\n"
            "def test_after():\n    pass\n"
        )
    )
    result = pytester.runpytest("-p", "shard_observations", "--shard-observations=relative.jsonl")
    result.assert_outcomes(passed=2)
    rows = (pytester.path / "relative.jsonl").read_text().splitlines()
    assert len(rows) == 6
