# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — location of the tool environment
"""Name the tool environment the maintained commands run from.

The environment is ``.venv`` in the checkout unless the ``PROJECT_ENVIRONMENT`` variable names
another virtual environment. One environment may then serve several checkouts that pin the same
development lock; the dependency-alignment check still compares its installed metadata with the
lock of the checkout it is run for. The Makefile and the hooks read the same variable.
"""

from __future__ import annotations

import os
from pathlib import Path

SETTING = "PROJECT_ENVIRONMENT"
DEFAULT = ".venv"
_PREFIX = DEFAULT + "/bin/"


def environment_executable(name: str) -> Path:
    """Return the path of one executable of the selected tool environment.

    Parameters
    ----------
    name : str
        File name of the executable inside the environment's ``bin`` directory.

    Returns
    -------
    pathlib.Path
        ``.venv/bin/<name>`` when the setting is unset or empty, otherwise ``<setting>/bin/<name>``.
        A relative result is meant to be joined to the checkout root; an absolute one stands alone.
    """
    return Path(os.environ.get(SETTING) or DEFAULT) / "bin" / name


def selected_command(command: tuple[str, ...]) -> tuple[str, ...]:
    """Return ``command`` with a default-environment executable moved to the selected environment.

    Parameters
    ----------
    command : tuple of str
        Source-selected argument vector whose first element may be ``.venv/bin/<name>``.

    Returns
    -------
    tuple of str
        The same vector; its first element names the selected environment when it named the
        default one. Other vectors are returned unchanged.
    """
    first = command[0]
    if not first.startswith(_PREFIX):
        return command
    return (str(environment_executable(first.removeprefix(_PREFIX))), *command[1:])
