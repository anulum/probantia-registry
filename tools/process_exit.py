# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — end a maintained command with its documented exit code
"""Run a maintained command so that its process ends with the exit code the command documents.

A command returns 3 when standard output refuses its report. The refused text stays in the buffer, however, and the
interpreter would write it again at its end, fail and exit with 120. A closed standard output is no stream at all.
"""

from __future__ import annotations

import contextlib
import io
import os
import sys
from collections.abc import Callable
from typing import TextIO


def run_main(command: Callable[[], int]) -> int:
    """Run a command on the standard output of its process and return the exit code of the process.

    Parameters
    ----------
    command : collections.abc.Callable
        The command's ``main``, which reads the process arguments.

    Returns
    -------
    int
        The command's own exit code, and 3 or higher when standard output is closed or does not take
        the text. Help and an argument the parser refuses end with the parser's code by the same rule.
    """
    output: TextIO | None = sys.stdout
    if output is None or output.closed:
        with contextlib.redirect_stdout(io.StringIO()):
            return max(3, _code(command))
    code = _code(command)
    try:
        output.flush()
    except OSError:
        # The buffer is emptied into the null device, so that the interpreter has nothing left to write.
        nowhere = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nowhere, output.fileno())
        os.close(nowhere)
        return max(3, code)
    return code


def _code(command: Callable[[], int]) -> int:
    try:
        return command()
    except SystemExit as stopped:
        if not isinstance(stopped.code, int):
            raise
        return stopped.code
