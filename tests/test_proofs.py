# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2027 Miroslav Šotek. All rights reserved.
# © Code 2020–2027 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — the proofs, their page and their workflow agree
"""Hold the proofs against the page that names them, the recorded release of Lean and the commands that build them.

The proofs themselves are built by ``make proofs`` in a workflow of its own, because Lean unpacks to several gigabytes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROOFS = ROOT / "proofs/Proofs"
LEAN = json.loads((ROOT / "workflow-provenance.json").read_text(encoding="utf-8"))["lean_archive"]
SCRIPT = (ROOT / "tools/lean_proofs.sh").read_text(encoding="utf-8")


def _listed() -> list[str]:
    """Return the statements that the audit of the axioms names."""
    text = (PROOFS / "Audit.lean").read_text(encoding="utf-8")
    block = re.search(r"def statements : List Name := \[(.*?)\]", text, re.DOTALL)
    assert block is not None
    return re.findall(r"``Proofs\.([\w.]+)", block[1])


def _stated() -> list[str]:
    """Return the statements in the table of the page."""
    page = (ROOT / "docs/proofs.md").read_text(encoding="utf-8")
    return re.findall(r"^\| [^|]+ \| `([\w.]+)` \| [^|]+ \|$", page, re.MULTILINE)


def test_the_page_names_exactly_the_statements_that_are_audited() -> None:
    """Find every name once in both lists, in one order, and as a theorem in the file of its namespace."""
    listed = _listed()
    assert listed == _stated()
    assert len(set(listed)) == len(listed) == 9
    for name in listed:
        space, theorem = name.split(".")
        text = (PROOFS / f"{space}.lean").read_text(encoding="utf-8")
        assert f"\nnamespace Proofs.{space}\n" in text
        assert len(re.findall(rf"^theorem {theorem}\b", text, re.MULTILINE)) == 1


def test_every_file_of_the_proofs_is_audited_and_used() -> None:
    """Import each file in the audit and in the cases, so that none is left out of the build."""
    names = {path.stem for path in PROOFS.glob("*.lean")} - {"Audit"}
    assert names == {name.split(".")[0] for name in _listed()}
    for path in (PROOFS / "Audit.lean", ROOT / "proofs/Cases.lean"):
        text = path.read_text(encoding="utf-8")
        assert set(re.findall(r"^import Proofs\.(\w+)$", text, re.MULTILINE)) == names


def test_one_release_of_lean_is_named_everywhere() -> None:
    """Find the recorded version, commit, size and digest in the toolchain file, the script and the download."""
    version, archive = LEAN["version"], LEAN["archive"]
    assert (ROOT / "proofs/lean-toolchain").read_text() == f"leanprover/lean4:v{version}\n"
    assert archive == f"lean-{version}-linux.tar.zst"
    assert set(re.findall(r"\d+\.\d+\.\d+", SCRIPT)) == {version}
    assert f"commit {LEAN['commit']}" in SCRIPT and archive in SCRIPT
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    recipe = makefile.split(f".tool-cache/native-downloads/{archive}:\n", 1)[1].split("\n\n", 1)[0]
    address = "https://github.com/leanprover/lean4/releases/download"
    assert f"{address}/{LEAN['release_tag']}/{archive}" in recipe
    assert f"--max-filesize {LEAN['bytes']} " in recipe
    assert f"'{LEAN['github_release_digest'].removeprefix('sha256:')}'" in recipe


def test_the_workflow_builds_the_proofs() -> None:
    """Run the target that builds, checks and compares, and nothing that could take its place."""
    text = (ROOT / ".github/workflows/proofs.yml").read_text(encoding="utf-8")
    steps = yaml.safe_load(text)["jobs"]["validation"]["steps"]
    assert [step["run"] for step in steps if "run" in step] == ["make proofs"]
    commands = (
        "lake build --wfail",
        "lake env leanchecker",
        "everyListIsEmpty rests on sorryAx",
        'cmp "$WORK/cases.json"',
    )
    places = [SCRIPT.index(command) for command in commands]
    assert places == sorted(places)
    assert "set -euo pipefail" in SCRIPT
