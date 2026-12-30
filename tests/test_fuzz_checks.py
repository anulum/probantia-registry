# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — fuzzing tests
"""Run the fuzzer's check on the documents worth keeping and hold its image to the selected releases."""

from __future__ import annotations

import cProfile
import json
import re
from pathlib import Path

import pytest

from check_repository_metadata import RUNTIME_DEPENDENCIES
from fuzz_checks import MAX_DOCUMENT_BYTES, check_strict_json, require_canonical_form
from scheduled_workflow_rules import FUZZ_IMAGES
from workflow_rules import SETUP_UV_INPUTS

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / ".clusterfuzzlite/Dockerfile").read_text(encoding="utf-8")
BUILD = (ROOT / ".clusterfuzzlite/build.sh").read_text(encoding="utf-8")


def _compared(data: bytes) -> bool:
    """Run the check and return whether it came to the comparison of the canonical form."""
    profile = cProfile.Profile()
    profile.runcall(check_strict_json, data)
    return any(entry.code is require_canonical_form.__code__ for entry in profile.getstats())


@pytest.mark.parametrize(
    "data",
    [
        b'{"b":[1,-0,true,null],"a":{"":"\\u0041\\/"}}',
        # The standard library escapes this character only in its ASCII mode, the canonical form never.
        b'"\x7f"',
        '{"é":"\U0001f600","z":"\u2028"}'.encode(),
        b" [ ] ",
    ],
)
def test_accepted_documents_keep_their_canonical_form(data: bytes) -> None:
    """Accept values of every kind and come to the comparison, which the independent encoder joins for ASCII."""
    assert _compared(data)


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\xff\xfe",
        b'{"a":1,"a":1}',
        b"1.5",
        b"9007199254740992",
        b'"\\ud800"',
        b"[" * 100_000,
        b"[" * 65 + b"]" * 65,
        b" " * (MAX_DOCUMENT_BYTES + 1),
    ],
)
def test_refused_documents_end_the_check(data: bytes) -> None:
    """Treat a named refusal as an answer, never as a finding, and compare nothing."""
    assert not _compared(data)


@pytest.mark.parametrize(
    ("claimed", "reason"),
    [
        (b'{"a": 1}', "does not read back as itself"),
        (b'{"a":2}', "differs from the independent encoder"),
    ],
)
def test_a_wrong_canonical_form_is_a_finding(claimed: bytes, reason: str) -> None:
    """Report bytes that are not in the canonical form, and those of another value."""
    with pytest.raises(AssertionError, match=reason):
        require_canonical_form({"a": 1}, claimed)


def test_the_image_installs_what_the_package_needs() -> None:
    """Pin each package of the run time in the lock of the image as the development lock pins it."""
    development, image = (
        (ROOT / name).read_text(encoding="utf-8")
        for name in ("requirements-dev.txt", "requirements-fuzz.txt")
    )
    for name in RUNTIME_DEPENDENCIES:
        pinned = re.findall(rf"^{name}==.*\n(?:    --hash=.*\n)+", development, re.MULTILINE)
        assert len(pinned) == 1
        assert f"\n{pinned[0]}" in image


def test_the_image_builds_with_the_selected_releases() -> None:
    """Pin both images by digest and use the uv release and the interpreter of the other workflows."""
    images = re.findall(r"^FROM (\S+)", DOCKERFILE, re.MULTILINE)
    assert len(images) == 2 and all(re.search(r"@sha256:[0-9a-f]{64}$", image) for image in images)
    assert f"/uv:{SETUP_UV_INPUTS['version']}@" in images[0]
    assert f"uv venv --python {SETUP_UV_INPUTS['python-version']} " in DOCKERFILE
    assert "--require-hashes --only-binary :all:" in DOCKERFILE
    receipt = json.loads((ROOT / "workflow-provenance.json").read_bytes())["fuzzing_images"]
    assert receipt["images"] == [
        *images,
        *(image.removeprefix("docker://") for image in FUZZ_IMAGES),
    ]


def test_the_launcher_hands_over_the_tested_check() -> None:
    """Let the image's launcher name the check the tests run, and hold no other statement of the package."""
    launcher = BUILD.split("<<'LAUNCHER'\n")[1].split("LAUNCHER\n")[0]
    assert "from fuzz_checks import check_strict_json\n" in launcher
    assert launcher.endswith("atheris.Setup(sys.argv, check_strict_json)\natheris.Fuzz()\n")
