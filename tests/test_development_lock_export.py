# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — development lock export tests
"""Hold the PEP 735 development group and the PEP 751 lock to the hash-pinned development lock they are exported from."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN = re.compile(r"(?m)^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\]+)")


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _hashed_lock() -> dict[tuple[str, str], set[str]]:
    """Return every pinned project of requirements-dev.txt with its admitted digests."""
    text = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    parts = PIN.split(text)
    return {
        (_canonical(name), version): set(re.findall(r"--hash=sha256:([0-9a-f]{64})", hashes))
        for name, version, hashes in zip(parts[1::3], parts[2::3], parts[3::3], strict=True)
    }


def test_the_development_group_is_the_direct_input_list() -> None:
    """The dependency group ``dev`` names every pin of requirements-dev.in, in its order."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    inputs = (ROOT / "requirements-dev.in").read_text(encoding="utf-8").splitlines()
    pins = [line for line in inputs if line and not line.startswith("#")]
    assert project["dependency-groups"] == {"dev": pins}


def test_the_exported_lock_selects_exactly_the_hashed_lock() -> None:
    """The export holds the same projects and versions, and only files the hashed lock admits."""
    lock = tomllib.loads((ROOT / "pylock.dev.toml").read_text(encoding="utf-8"))
    assert (lock["lock-version"], lock["created-by"]) == ("1.0", "uv")
    admitted = _hashed_lock()
    exported: set[tuple[str, str]] = set()
    for package in lock["packages"]:
        files = [*package.get("wheels", []), *([package["sdist"]] if "sdist" in package else [])]
        project = (_canonical(package["name"]), package["version"])
        exported.add(project)
        assert files, project
        assert {file["hashes"]["sha256"] for file in files} <= admitted[project], project
        assert all(
            file["url"].startswith("https://files.pythonhosted.org/packages/") for file in files
        ), project
    assert exported == set(admitted)
    assert len(lock["packages"]) == len(admitted) > 100
