# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — development container contract tests
"""Keep the development container equal to the CI environment it reproduces."""

from __future__ import annotations

import json
import re
from pathlib import Path

from workflow_rules import (
    BASE_OPERATIONS,
    REJECTION_FIXTURE,
    SETUP_UV_INPUTS,
    UV_CHECKSUM,
    tooling_environment,
)

ROOT = Path(__file__).resolve().parents[1]
CONTAINER = ROOT / ".devcontainer/devcontainer.json"
SETUP = ROOT / ".devcontainer/setup.sh"
IMAGE = re.compile(r"mcr\.microsoft\.com/devcontainers/base:ubuntu-24\.04@sha256:[0-9a-f]{64}")


def _code() -> list[str]:
    return [
        line
        for line in SETUP.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]


def test_the_container_is_the_runner_os_pinned_by_digest_without_privilege() -> None:
    """Pin the Ubuntu 24.04 base by digest and grant no privilege, mount, feature or extension."""
    document = json.loads(CONTAINER.read_text(encoding="utf-8"))
    assert set(document) == {"name", "image", "postCreateCommand", "remoteEnv"}
    assert IMAGE.fullmatch(document["image"])
    assert document["postCreateCommand"] == "bash .devcontainer/setup.sh"
    workspace = "$" + "{{ github.workspace }}"
    tooling = {
        k: str(v).replace(workspace, "${containerWorkspaceFolder}")
        for k, v in tooling_environment().items()
    }
    assert document["remoteEnv"] == {
        **tooling,
        "UV_PYTHON_INSTALL_DIR": "${containerWorkspaceFolder}/.tool-cache/python",
        "RUNNER_TEMP": "/tmp",
        "PROBANTIA_REGISTRY_REJECTION_PYTHON": (
            "${containerWorkspaceFolder}/.tool-cache/python-rejection/bin/python"
        ),
    }


def test_setup_exports_the_container_environment() -> None:
    """Export, while setting up, the container's values except the two that only the tests read."""
    document = json.loads(CONTAINER.read_text(encoding="utf-8"))
    exported = {line for line in _code() if line.startswith("export ")}
    assert exported == {'export PATH="${TOOLS}:${PATH}"'} | {
        f'export {key}="{value}"'.replace("${containerWorkspaceFolder}", "${PWD}")
        for key, value in document["remoteEnv"].items()
        if key != "RUNNER_TEMP" and not key.endswith("_REJECTION_PYTHON")
    }


def test_setup_selects_the_ci_uv_release_and_checks_it_before_unpacking() -> None:
    """Use CI's uv version and checksum, and verify the archive before anything unpacks it."""
    code = _code()
    assert f'readonly UV_VERSION="{SETUP_UV_INPUTS["version"]}"' in code
    assert f'readonly UV_SHA256="{UV_CHECKSUM}"' in code
    check = next(i for i, line in enumerate(code) if "sha256sum --check --strict" in line)
    unpack = next(i for i, line in enumerate(code) if line.startswith("tar --extract"))
    first_uv = next(i for i, line in enumerate(code) if line.startswith("uv "))
    assert check < unpack < first_uv


def test_setup_runs_the_ci_environment_commands_verbatim() -> None:
    """Run exactly the commands CI runs to prepare its environment, in CI's order."""
    text = "\n" + "\n".join(_code()) + "\n"
    runs = [value for kind, value in BASE_OPERATIONS if kind == "run"]
    blocks = [*runs, REJECTION_FIXTURE, "make native-tools"]
    positions = [text.find("\n" + block + "\n") for block in blocks]
    assert all(position >= 0 for position in positions)
    assert positions == sorted(positions)
    assert f"--python {SETUP_UV_INPUTS['python-version']} .venv" in runs[-1]


def test_setup_is_strict_and_fetches_nothing_but_the_checked_release() -> None:
    """Fail on any error, and download nothing except the one checked uv archive."""
    lines = SETUP.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "#!/usr/bin/env bash"
    code = "\n".join(_code())
    assert "set -euo pipefail" in code.splitlines()
    assert code.count("curl ") == 1
    for forbidden in ("wget", "pip install", "apt-get", "sudo ", "--no-verify"):
        assert forbidden not in code
    assert not re.search(r"\|\s*(?:bash|sh)\b", code)
