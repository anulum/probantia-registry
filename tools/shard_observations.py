# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — test observations of one CI shard
"""Record each test phase of a shard as one JSON line for the combine job.

Loaded with ``-p shard_observations --shard-observations=PATH``. Each line names the
node id, the file that defines the test, the phase, the outcome and the duration.
The defining file is the one pytest reports for the test function itself, so a test
re-exported into a module of the shard from another module is attributed to the
module that defines it, and the combine job refuses it as outside the batch.
Without the option the plugin records nothing.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest


class ShardRecorder:
    """Append one JSON line for every test phase report.

    Parameters
    ----------
    path : pathlib.Path
        Observation file; created empty when the recorder starts. It is held as an
        absolute path, because tests may change the working directory.
    """

    def __init__(self, path: Path) -> None:
        self.path = path.absolute()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("", encoding="utf-8")

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Write the report's node id, defining file, phase, outcome and duration.

        Parameters
        ----------
        report : pytest.TestReport
            The report of one setup, call or teardown phase.
        """
        line = json.dumps(
            {
                "nodeid": report.nodeid,
                "file": report.location[0],
                "when": report.when,
                "outcome": report.outcome,
                "duration": report.duration,
            },
            sort_keys=True,
        )
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")


def pytest_addoption(parser: pytest.Parser) -> None:
    """Declare the file that receives the shard's observations.

    Parameters
    ----------
    parser : pytest.Parser
        The session's option parser.
    """
    parser.addoption(
        "--shard-observations",
        metavar="PATH",
        default=None,
        help="Write one JSON line per test phase to PATH.",
    )


def pytest_configure(config: pytest.Config) -> None:
    """Register the recorder when an observation file is named.

    Parameters
    ----------
    config : pytest.Config
        The session's configuration.
    """
    path = config.getoption("--shard-observations")
    if path is not None:
        config.pluginmanager.register(ShardRecorder(Path(path)), "shard-recorder")
