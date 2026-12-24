# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — recorded texts in the source check
"""Hold the files of recorded reports to the one form that may go without a source header."""

from __future__ import annotations

from pathlib import Path

import pytest

from check_source_provenance import validate_source_provenance


@pytest.mark.parametrize(
    ("name", "data", "code"),
    [
        ("tests/__snapshots__/test_one.ambr", b"# serializer version: 1\n# name: x\n", None),
        ("tests/__snapshots__/test_one.ambr", b"# written by hand\n", "recorded_texts_invalid"),
        (
            "tests/test_one.ambr",
            b"# serializer version: 1\n# name: x\n",
            "source_format_not_selected",
        ),
    ],
)
def test_only_the_file_of_the_snapshot_library_goes_without_a_header(
    tmp_path: Path, name: str, data: bytes, code: str | None
) -> None:
    """Admit recorded texts in their directory and refuse others there or elsewhere."""
    path = tmp_path / name
    path.parent.mkdir(parents=True)
    path.write_bytes(data)
    found = {
        issue.code for issue in validate_source_provenance(tmp_path).reasons if issue.path == name
    }
    assert found == ({code} if code else set())
