# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — reading a git repository
"""Ask the git program about a history, without the settings of a user and without a network.

This module is the package's only process launcher. It runs one program at a fixed path with
arguments that the package chooses. What a caller gives reaches the program on its standard input,
where nothing is an option. Nothing here writes to a repository.
"""

from __future__ import annotations

import os
import subprocess  # nosec B404  # The package's single reviewed process launcher.
from pathlib import Path
from tempfile import TemporaryFile

from probantia_registry.findings import HistoryUnavailableError

GIT = "/usr/bin/git"
#: The whole environment of the program: no settings of a user or a machine, no replaced or grafted
#: commits, no object from another machine, and paths that are taken as they are written.
ENVIRONMENT = {
    "GIT_ALLOW_PROTOCOL": "",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_GRAFT_FILE": os.devnull,
    "GIT_LITERAL_PATHSPECS": "1",
    "GIT_NO_LAZY_FETCH": "1",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_TERMINAL_PROMPT": "0",
    "LC_ALL": "C",
}


class Repository:
    """The git repository around one folder; every path is told relative to that folder.

    Parameters
    ----------
    folder : Path
        A folder inside the repository.
    timeout : float
        Seconds after which one run of the program is stopped.
    max_bytes : int
        The longest answer of one run that is read.
    """

    def __init__(self, folder: Path, *, timeout: float, max_bytes: int) -> None:
        self.folder = folder
        self.timeout = timeout
        self.max_bytes = max_bytes

    def ask(self, *arguments: str, given: bytes = b"") -> str:
        """Run git once in the folder and return its answer; bytes that are no text are escaped.

        A run that fails raises :class:`HistoryUnavailableError`. What git says about the failure
        is not repeated, because it may name paths of the machine.
        """
        with TemporaryFile() as source, TemporaryFile() as answer:
            source.write(given)
            source.seek(0)
            try:
                ended = subprocess.run(  # nosec B603  # Fixed program and options; no shell.
                    [GIT, *arguments],
                    cwd=self.folder,
                    env=ENVIRONMENT,
                    stdin=source,
                    stdout=answer,
                    stderr=subprocess.DEVNULL,
                    timeout=self.timeout,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                raise HistoryUnavailableError("git_failed") from None
            if ended.returncode != 0:
                raise HistoryUnavailableError("git_failed")
            answer.seek(0)
            data = answer.read(self.max_bytes + 1)
        if len(data) > self.max_bytes:
            raise HistoryUnavailableError("history_too_large")
        return os.fsdecode(data)
