# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tool environment location contract tests
"""Hold the tools, the Makefile and the hooks to one tool-environment setting."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from pathlib import Path

import pytest
import yaml

from project_environment import DEFAULT, SETTING, environment_executable, selected_command

ROOT = Path(__file__).resolve().parents[1]
MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")
HOOKS = [
    hook
    for repository in yaml.safe_load(
        (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    )["repos"]
    for hook in repository["hooks"]
]
LAUNCH = "bash -c 'exec \"${PROJECT_ENVIRONMENT:-.venv}/bin/"


def test_the_default_environment_is_dot_venv_in_the_checkout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Name ``.venv`` when the setting is unset or empty, as CI and a fresh checkout have it."""
    monkeypatch.delenv(SETTING, raising=False)
    assert environment_executable("uv") == Path(".venv/bin/uv")
    monkeypatch.setenv(SETTING, "")
    assert environment_executable("python") == Path(DEFAULT) / "bin" / "python"


@pytest.mark.parametrize("value", ["/shared/environment", "environments/tools"])
def test_the_setting_names_another_environment(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    """Follow an absolute or a root-relative setting; an absolute one survives joining to a root."""
    monkeypatch.setenv(SETTING, value)
    assert environment_executable("uv") == Path(value) / "bin" / "uv"
    joined = Path("/checkout") / environment_executable("uv")
    assert (
        joined
        == (Path(value) if value.startswith("/") else Path("/checkout") / value) / "bin" / "uv"
    )


def test_a_selected_command_moves_only_a_default_environment_executable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Leave the vector untouched without the setting, and move only its environment executable."""
    command = (".venv/bin/ruff", "check", ".venv/bin/ruff")
    native = (".tool-cache/native/bin/gitleaks", "git")
    monkeypatch.delenv(SETTING, raising=False)
    assert selected_command(command) == command
    monkeypatch.setenv(SETTING, "/shared/environment")
    assert selected_command(command) == ("/shared/environment/bin/ruff", "check", ".venv/bin/ruff")
    assert selected_command(native) == native


def test_the_makefile_reads_the_setting_everywhere() -> None:
    """Default the setting to ``.venv``, export it, and name no environment path directly."""
    lines = MAKEFILE.splitlines()
    start = lines.index("ifeq ($(strip $(PROJECT_ENVIRONMENT)),)")
    assert lines[start + 1 : start + 4] == [
        "PROJECT_ENVIRONMENT := .venv",
        "endif",
        "export PROJECT_ENVIRONMENT",
    ]
    named = [line for line in lines if ".venv" in line and not line.startswith("#")]
    assert named == ["PROJECT_ENVIRONMENT := .venv"]
    assert MAKEFILE.count("$(PROJECT_ENVIRONMENT)/bin/") >= 70


def test_every_substitution_of_a_recipe_stands_in_an_assignment_of_its_own() -> None:
    """Keep the exit status: in an argument, or before a command on its line, the shell drops it."""
    alone = re.compile(r'\t\w+="\$\$\((?:[^$]|\$\(\w+\))+\)";(?: |$)')
    used = [line for line in MAKEFILE.splitlines() if "$$(" in line]
    assert len(used) >= 9
    assert [line for line in used if line.count("$$(") != 1 or not alone.match(line)] == []
    for recipe, code in (("kept=$(exit 5); echo built", 5), ("KEPT=$(exit 5) echo built", 0)):
        command = ["/bin/bash", "-eu", "-o", "pipefail", "-c", recipe]
        assert subprocess.run(command, capture_output=True, check=False).returncode == code


@pytest.mark.parametrize("value", [None, "", "shared/environment", "/absolute"])
def test_make_expands_the_setting_in_a_recipe(tmp_path: Path, value: str | None) -> None:
    """Print the metadata recipe: unset or empty runs the default, a relative or absolute value its own."""
    environment = {
        key: item for key, item in os.environ.items() if key not in {SETTING, "MAKEFLAGS", "MFLAGS"}
    }
    location = str(tmp_path / "shared") if value == "/absolute" else (value or DEFAULT)
    interpreter = tmp_path / location / "bin" / "python"
    interpreter.parent.mkdir(parents=True)
    interpreter.touch()
    if value is not None:
        environment[SETTING] = location if value else ""
    result = subprocess.run(
        ["make", "--file", str(ROOT / "Makefile"), "--dry-run", "metadata"],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    command = f"{location}/bin/python tools/check_repository_metadata.py --root . --json"
    assert command in result.stdout.splitlines()


def test_every_environment_hook_reads_the_setting() -> None:
    """Launch each environment tool through the setting, with the default and the received files."""
    entries = [hook["entry"] for hook in HOOKS]
    environment = [entry for entry in entries if "PROJECT_ENVIRONMENT" in entry]
    assert len(environment) == 16
    assert all(entry.startswith(LAUNCH) and entry.endswith(' "$@"\' --') for entry in environment)
    assert [entry for entry in entries if ".venv" in entry and entry not in environment] == []


@pytest.mark.parametrize("selected", [False, True])
def test_a_hook_entry_runs_the_selected_tool_with_its_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, selected: bool
) -> None:
    """Run the lint entry as the hook runner does: its tool comes from the selected environment, the only one."""
    entry = next(hook["entry"] for hook in HOOKS if hook["id"] == "ruff")
    installed = (ROOT / environment_executable("ruff")).parent.parent
    environment = tmp_path / "shared" if selected else tmp_path / DEFAULT
    environment.symlink_to(installed)
    if selected:
        monkeypatch.setenv(SETTING, str(environment))
    else:
        monkeypatch.delenv(SETTING, raising=False)
    (tmp_path / "ruff.toml").write_text('lint.select = ["F401"]\n', encoding="utf-8")
    for name in ("one.py", "two words.py", "not received.py"):
        (tmp_path / name).write_text("import os\n", encoding="utf-8")
    result = subprocess.run(
        [*shlex.split(entry), "one.py", "two words.py"],
        cwd=tmp_path,
        env={**os.environ, "RUFF_OUTPUT_FORMAT": "json", "RUFF_NO_CACHE": "true"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1, result.stderr
    assert [(Path(x["filename"]).name, x["code"]) for x in json.loads(result.stdout)] == [
        ("one.py", "F401"),
        ("two words.py", "F401"),
    ]
