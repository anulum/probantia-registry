# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — choice of the temporary directory in a test
"""Choose the temporary directory of a test as a user does, with the variable ``TMPDIR``."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest


def use_temporary_directory(monkeypatch: pytest.MonkeyPatch, directory: Path) -> None:
    """Set ``TMPDIR`` and let Python read it again, in this process and in every child.

    Python reads the variable once and keeps the answer in ``tempfile.tempdir``. ``None`` is the value it starts with
    and means "not read yet". A directory that does not exist would be passed over in silence, so it is refused here.
    """
    assert directory.is_dir()
    monkeypatch.setenv("TMPDIR", str(directory))
    monkeypatch.setattr(tempfile, "tempdir", None)
