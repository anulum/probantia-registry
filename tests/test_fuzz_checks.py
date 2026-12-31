# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — fuzzing tests
"""Run the fuzzers' checks on the documents worth keeping and hold its image to the selected releases."""

from __future__ import annotations

import cProfile
import json
import os
import re
import subprocess
import sys
import zipfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import CodeType
from typing import Any

import pytest

from check_repository_metadata import RUNTIME_DEPENDENCIES
from fuzz_checks import (
    MAX_DOCUMENT_BYTES,
    NOWHERE,
    check_graph_draft,
    check_strict_json,
    require_canonical_form,
    require_same_graph,
    write_seeds,
)
from graph_drafts import draft_of
from probantia_registry.graph_draft import resolve_draft
from scheduled_workflow_rules import FUZZ_IMAGES
from study_records import node, study
from workflow_rules import SETUP_UV_INPUTS

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / ".clusterfuzzlite/Dockerfile").read_text(encoding="utf-8")
BUILD = (ROOT / ".clusterfuzzlite/build.sh").read_text(encoding="utf-8")


def _reached(check: Callable[[bytes], None], data: bytes, comparison: CodeType) -> bool:
    """Run a check and return whether it came to a comparison."""
    profile = cProfile.Profile()
    profile.runcall(check, data)
    return any(entry.code is comparison for entry in profile.getstats())


def _compared(data: bytes) -> bool:
    """Run the check and return whether it came to the comparison of the canonical form."""
    return _reached(check_strict_json, data, require_canonical_form.__code__)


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


def _draft(**change: Any) -> dict[str, Any]:
    """Return the draft of the study without its files, with some members changed."""
    text = json.dumps({**draft_of(study()), "originals": [], **change})
    changed: dict[str, Any] = json.loads(
        text.replace('{"$file": "received/0.bin"}', json.dumps("7" * 64))
    )
    return changed


def test_a_draft_is_read_in_both_layouts() -> None:
    """Come to the comparison for a sound draft, and end before it for others."""
    comparison = require_same_graph.__code__
    assert _reached(check_graph_draft, json.dumps(_draft()).encode(), comparison)
    refused: list[Any] = [_draft(more=1), _draft(originals=["plan.md"]), _draft(nodes=[]), []]
    for draft in refused:
        assert not _reached(check_graph_draft, json.dumps(draft).encode(), comparison)
    for data in (b"", b"{", b" " * (MAX_DOCUMENT_BYTES + 1)):
        assert not _reached(check_graph_draft, data, comparison)


def test_a_draft_that_says_something_else_is_a_finding() -> None:
    """Report another record, another edge and a record that does not read back as itself."""
    graph = resolve_draft(json.dumps(_draft()).encode(), NOWHERE)
    fewer = {name: graph.nodes[name] for name in list(graph.nodes)[1:]}
    for other in (replace(graph, nodes=fewer), replace(graph, edges=graph.edges[1:])):
        with pytest.raises(AssertionError, match="changes a record"):
            require_same_graph(graph, other)
    opening: Any = graph.nodes["opening"].payload
    unsorted = node(replace(opening, outcome_sha256s=opening.outcome_sha256s[::-1]))
    turned = replace(graph, nodes={**graph.nodes, "opening": unsorted})
    with pytest.raises(AssertionError, match="read back as itself"):
        require_same_graph(turned, turned)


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


@pytest.mark.parametrize("check", ["strict_json", "graph_draft"])
def test_the_launchers_hand_over_the_tested_checks(check: str) -> None:
    """Let the image's launchers name the checks that the tests run, and nothing else."""
    loop, _, rest = BUILD.partition("<<LAUNCHER\n")
    assert "\nfor check in strict_json graph_draft; do\n" in loop
    launcher = rest.partition("LAUNCHER\n")[0].replace("$check", check)
    assert f"from fuzz_checks import check_{check}\n" in launcher
    assert launcher.endswith(f"atheris.Setup(sys.argv, check_{check})\natheris.Fuzz()\n")


def test_the_engine_starts_from_sound_documents(tmp_path: Path) -> None:
    """Write every JSON file of the wheel cases once, a draft that gives records among them."""
    archive = tmp_path / "seeds.zip"
    count = write_seeds(ROOT / "tools/wheel_boundary_cases.json", archive)
    with zipfile.ZipFile(archive) as stored:
        documents = [stored.read(name) for name in stored.namelist()]
    assert len(set(documents)) == len(documents) == count
    comparison = require_same_graph.__code__
    assert any(_reached(check_graph_draft, document, comparison) for document in documents)


def test_the_image_writes_the_starting_documents(tmp_path: Path) -> None:
    """Run the last command of the build as the image does, for every check with documents."""
    command = (
        "PYTHONPATH=src:tools python - " + BUILD.partition("PYTHONPATH=src:tools python - ")[2]
    )
    environment = {
        "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}",
        "OUT": str(tmp_path),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    subprocess.run(["/bin/bash", "-euc", command], cwd=ROOT, env=environment, check=True)
    with zipfile.ZipFile(tmp_path / "fuzz_graph_draft_seed_corpus.zip") as stored:
        assert "0.json" in stored.namelist()
