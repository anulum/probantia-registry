# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — real inventory behaviour
"""Run actual maintained checks and ordinary missing-environment refusals."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import pytest

from preflight_checks import outside_temporary_directory, run_check
from project_environment import SETTING, environment_executable
from repository_policy import DIRECTORIES, PUBLIC_PATHS
from temporary_directory import use_temporary_directory

ROOT = Path(__file__).resolve().parents[1]


def _whole_checkout(root: Path) -> None:
    """Copy the public files; link the installed native tools and the tool environment."""
    for name in PUBLIC_PATHS - DIRECTORIES:
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, destination)
    for name in (
        ".tool-cache/native/bin/actionlint",
        ".tool-cache/native/bin/gitleaks",
        ".tool-cache/native/licences/actionlint/LICENSE.txt",
        ".tool-cache/native/licences/gitleaks/LICENSE",
        ".tool-cache/native/bin/osv-scanner",
        ".tool-cache/native/licences/osv-scanner/LICENSE",
        ".tool-cache/native/bin/shellcheck",
        ".tool-cache/native/licences/shellcheck/LICENSE.txt",
        ".tool-cache/native/bin/vale",
        ".tool-cache/native/licences/vale/LICENSE",
    ):
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        os.link(ROOT / name, destination)
    (root / ".venv").symlink_to(
        ROOT / environment_executable("python").parents[1], target_is_directory=True
    )


def test_actual_native_and_json_checks_report_their_real_exit() -> None:
    """Execute actual metadata and native Ruff with no fabricated child result."""
    for name in ("repository-metadata", "ruff"):
        result = run_check(ROOT, name)
        assert result.exit_code == 0, result
        assert result.status == "pass"
        assert result.code == "check_passed"
        assert len(str(result.stdout_sha256)) == 64


def test_real_guard_refusal_is_retained(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the actual guard with real missing source inputs."""
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(ROOT / environment_executable("python"))
    monkeypatch.delenv(SETTING, raising=False)  # this checkout has its own default environment
    (tmp_path / "tools").mkdir()
    for name in (
        "check_repository_metadata.py",
        "repository_policy.py",
        "codemeta.py",
        "runtime_dependencies.py",
        "process_exit.py",
    ):
        shutil.copyfile(ROOT / "tools" / name, tmp_path / "tools" / name)
    result = run_check(tmp_path, "repository-metadata")
    assert result.status == "unavailable"
    assert result.exit_code == 3
    assert result.code == "check_failed"
    assert result.reasons
    assert all(re.fullmatch(r"\S+: [a-z_]+", reason) for reason in result.reasons)
    assert result.as_dict()["reasons"] == list(result.reasons)
    # The same guard with entries of another form and with thirty of ours: twenty are read, and only ours are shown.
    guard = tmp_path / "tools/check_repository_metadata.py"
    source = guard.read_text(encoding="utf-8")
    assert source.count('"reasons": [') == 1
    entries = '7, {"path": 7, "code": "x"}, {"path": "x"}'
    entries += ', *({"path": f"file-{n}", "code": "planted"} for n in range(30))'
    guard.write_text(
        source.replace('"reasons": [', f'"reasons": [{entries}] or ['), encoding="utf-8"
    )
    result = run_check(tmp_path, "repository-metadata")
    assert result.code == "check_failed"
    assert result.reasons == tuple(f"file-{number}: planted" for number in range(17))


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("MAKEFLAGS", "n"),
        ("MAKEFLAGS", "i"),
        ("GNUMAKEFLAGS", "-n"),
        ("GNUMAKEFLAGS", "-i"),
        ("MAKEFILES", "ignoring.mk"),
    ],
)
def test_settings_of_make_cannot_turn_a_failing_check_into_a_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str, value: str
) -> None:
    """Run the recipe and take its failure, although the caller's make only prints or ignores errors."""
    (tmp_path / "Makefile").write_text("discipline:\n\tfalse\n", encoding="utf-8")
    (tmp_path / "ignoring.mk").write_text(".IGNORE:\n", encoding="utf-8")
    monkeypatch.setenv(setting, value)
    result = run_check(tmp_path, "discipline")
    assert (result.status, result.code) == ("refused", "check_failed")


def test_native_bootstrap_missing_input_preserves_unavailability(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Propagate the real bootstrap report and exit through the named-check boundary."""
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(ROOT / environment_executable("python"))
    monkeypatch.delenv(SETTING, raising=False)  # this checkout has its own default environment
    (tmp_path / "tools").mkdir()
    for name in ("bootstrap_native_tools.py", "process_exit.py"):
        shutil.copyfile(ROOT / "tools" / name, tmp_path / "tools" / name)
    result = run_check(tmp_path, "native-tools")
    assert result.exit_code == 3
    assert result.status == "unavailable"
    assert result.code == "check_failed"


def test_invalid_missing_and_linked_cache_are_distinct(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refuse unsupported selectors, invalid roots and real unavailable executables."""
    monkeypatch.delenv(SETTING, raising=False)  # this checkout has its own default environment
    assert run_check(ROOT, "not-a-command").exit_code == 4
    assert run_check(Path("bad\0root"), "ruff").exit_code == 4
    assert run_check(tmp_path, "ruff").code == "required_check_unavailable"
    (tmp_path / "cache").mkdir()
    (tmp_path / ".tool-cache/preflight").rmdir()
    (tmp_path / ".tool-cache").rmdir()
    (tmp_path / ".tool-cache").symlink_to(tmp_path / "cache", target_is_directory=True)
    assert run_check(tmp_path, "ruff").code == "cache_link_refused"


def test_real_broken_source_cannot_forge_a_successful_child_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reject a genuine copied guard after an adverse syntax mutation."""
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(ROOT / environment_executable("python"))
    monkeypatch.delenv(SETTING, raising=False)  # this checkout has its own default environment
    (tmp_path / "tools").mkdir()
    for name in (
        "repository_policy.py",
        "codemeta.py",
        "process_exit.py",
        "runtime_dependencies.py",
    ):
        shutil.copyfile(ROOT / "tools" / name, tmp_path / "tools" / name)
    source = (ROOT / "tools/check_repository_metadata.py").read_text()
    (tmp_path / "tools/check_repository_metadata.py").write_text(source + "\ninvalid syntax here\n")
    assert run_check(tmp_path, "repository-metadata").code == "invalid_child_report"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('"gate": "repository_metadata"', '"gate": "wrong_gate"'),
        ('"status": status', '"status": "pass"'),
        ('"reasons": [', '"reasons": [] and ['),
        ('"reasons": [', '"reasons": None and ['),
    ],
    ids=["gate", "status", "no-reasons", "no-list"],
)
def test_a_report_that_contradicts_its_exit_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old: str, new: str
) -> None:
    """Refuse the real guard's report with another gate, a status or reasons that its exit code denies."""
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(ROOT / environment_executable("python"))
    monkeypatch.delenv(SETTING, raising=False)  # this checkout has its own default environment
    (tmp_path / "tools").mkdir()
    for name in (
        "repository_policy.py",
        "codemeta.py",
        "process_exit.py",
        "runtime_dependencies.py",
    ):
        shutil.copyfile(ROOT / "tools" / name, tmp_path / "tools" / name)
    source = (ROOT / "tools/check_repository_metadata.py").read_text()
    assert source.count(old) == 1
    source = source.replace(old, new)
    (tmp_path / "tools/check_repository_metadata.py").write_text(source)
    assert run_check(tmp_path, "repository-metadata").code == "invalid_child_report"


def test_real_native_output_limit_and_nonzero_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bound actual Ruff output and retain native failures without rewriting source."""
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/ruff").symlink_to(ROOT / environment_executable("ruff"))
    monkeypatch.delenv(SETTING, raising=False)  # this checkout has its own default environment
    (tmp_path / "tools").mkdir()
    (tmp_path / "tests").mkdir()
    source = tmp_path / "tools/invalid.py"
    source.write_text("invalid syntax here\n")
    assert run_check(tmp_path, "ruff").code == "check_failed"
    source.write_text("".join(f"import unused_module_{number}\n" for number in range(15000)))
    result = run_check(tmp_path, "ruff")
    assert result.code == "child_output_limit", result
    assert "unused_module" not in str(result.as_dict())


def test_actual_secret_scanner_uses_only_public_projection(tmp_path: Path) -> None:
    """Run the real scanner on actual selected source and refuse a missing input."""
    assert run_check(ROOT, "gitleaks").exit_code == 0
    assert run_check(ROOT, "source-spdx").exit_code == 0
    result = run_check(tmp_path, "gitleaks")
    assert result.code == "source_projection_refused"
    assert result.exit_code == 3


@pytest.mark.parametrize("setting", ["UNRELATED", "GITLEAKS_CONFIG", "GITLEAKS_CONFIG_TOML"])
def test_a_planted_secret_is_found_whatever_the_caller_configures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    """Pass without a key and fail with one, although the caller names a configuration without rules."""
    _whole_checkout(tmp_path)
    configuration = tmp_path / "none.toml"
    configuration.write_text('title = "no rules"\n', encoding="utf-8")
    value = str(configuration) if setting == "GITLEAKS_CONFIG" else configuration.read_text("utf-8")
    monkeypatch.setenv(setting, value)
    assert run_check(tmp_path, "gitleaks").exit_code == 0
    with (tmp_path / "README.md").open("a", encoding="utf-8") as stream:
        stream.write("AKIA" + "QYLPMN5HHHFPZAM2\n")  # no key of anyone, in the form of one
    result = run_check(tmp_path, "gitleaks")
    assert (result.status, result.code) == ("refused", "check_failed")


def test_single_named_check_cli_and_destination_failures(tmp_path: Path) -> None:
    """Exercise actual scoped child CLI and fixed invocation/output diagnostics."""
    import io
    import json
    import subprocess
    import sys

    from preflight_checks import main

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            "--parallel-mode",
            "--source=tools",
            str(ROOT / "tools/preflight_checks.py"),
            "--root",
            str(ROOT),
            "--check",
            "repository-metadata",
            "--json",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["scope"] == "single_named_infrastructure_check"
    for arguments in (["--check"], ["--unknown"], []):
        stream = io.StringIO()
        assert main(arguments, output=stream) == 4
        assert json.loads(stream.getvalue())["status"] == "invalid"
    closed = io.StringIO()
    closed.close()
    assert main(["--root", str(tmp_path), "--check", "ruff"], output=closed) == 3
    assert main(["--unknown"], output=closed) == 4


def test_real_software_inventories_match_source_bytes_and_installed_versions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise actual Make/native SBOM producers and compare independent source facts."""
    import hashlib
    import json
    import subprocess
    from importlib.metadata import distributions

    from packaging.utils import canonicalize_name

    _whole_checkout(tmp_path)
    monkeypatch.delenv(SETTING, raising=False)  # this checkout has its own default environment
    subprocess.run(
        ["git", "init", "-q", "--initial-branch=main"], cwd=tmp_path, check=True, timeout=300
    )
    private = tmp_path / "docs/internal/nonsecret-inventory-fixture.md"
    private.parent.mkdir(parents=True)
    private.write_text("PRIVATE_BITSTREAM_SBOM_FIXTURE_20261022")
    fragment = "changelog.d/inventory-fixture.added.md"
    (tmp_path / fragment).write_text("A fixture entry.\n")
    result = run_check(tmp_path, "sbom")
    assert result.exit_code == 0, result
    text = (tmp_path / ".tool-cache/reports/source.spdx").read_text()
    records: dict[str, str] = {}
    for block in text.split("FileName: ./")[1:]:
        lines = block.splitlines()
        records[lines[0]] = next(
            x.removeprefix("FileChecksum: SHA1: ")
            for x in lines
            if x.startswith("FileChecksum: SHA1: ")
        )
    ancillary = {
        name for name in PUBLIC_PATHS if name.endswith(".license") or name.startswith("LICENSES/")
    } | {
        "LICENSE",
        "REUSE.toml",
        "vendor/axe-core-4.14.1/LICENSE",
    }  # REUSE records no licence file, vendored ones included
    # REUSE does not record empty files, such as the PEP 561 marker py.typed.
    ancillary |= {name for name in PUBLIC_PATHS - DIRECTORIES if not (ROOT / name).stat().st_size}
    assert set(records) == (PUBLIC_PATHS - DIRECTORIES - ancillary) | {fragment}
    assert all(
        records[name]
        == hashlib.sha1((tmp_path / name).read_bytes(), usedforsecurity=False).hexdigest()
        for name in records
    )
    assert not any(name.startswith("docs/internal/") for name in records)
    assert "PRIVATE_BITSTREAM_SBOM_FIXTURE_20261022" not in text
    bom = json.loads((tmp_path / ".tool-cache/reports/tooling.cdx.json").read_bytes())
    actual = {canonicalize_name(x["name"]): x["version"] for x in bom["components"]}
    expected = {canonicalize_name(x.metadata["Name"]): x.version for x in distributions()}
    assert actual == expected
    assert len(actual) == 161
    assert bom["bomFormat"] == "CycloneDX"

    target = tmp_path / ".tool-cache/reports/source.spdx"
    original = private.read_bytes()
    target.unlink()
    target.symlink_to(private)
    assert run_check(tmp_path, "source-spdx").code == "source_output_link_refused"
    assert private.read_bytes() == original
    target.unlink()
    target.mkdir()
    assert run_check(tmp_path, "source-spdx").code == "required_check_unavailable"


def test_outside_checkout_check_keeps_the_callers_temporary_directory() -> None:
    """Run a check that builds outside the checkout with the caller's temporary directory."""
    result = run_check(ROOT, "repro-build")
    assert result.exit_code == 0, result
    assert result.code == "check_passed"


def test_outside_temporary_directory_prefers_the_callers_then_the_runners(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep an outside directory, use the runner's for an inside one, and never guess otherwise."""
    outside = tmp_path / "outside"
    outside.mkdir()
    checkout = tmp_path / "checkout"
    inside = checkout / ".tool-cache" / "tmp"
    inside.mkdir(parents=True)
    monkeypatch.setenv("RUNNER_TEMP", str(outside))
    use_temporary_directory(monkeypatch, outside)
    assert outside_temporary_directory(checkout) == str(outside.resolve())
    use_temporary_directory(monkeypatch, inside)
    assert outside_temporary_directory(checkout) == str(outside)
    use_temporary_directory(monkeypatch, checkout)
    assert outside_temporary_directory(checkout) == str(outside)
    monkeypatch.setenv("RUNNER_TEMP", str(inside))
    assert outside_temporary_directory(checkout) == str(checkout.resolve())
    monkeypatch.setenv("RUNNER_TEMP", str(checkout))
    assert outside_temporary_directory(checkout) == str(checkout.resolve())
    monkeypatch.setenv("RUNNER_TEMP", "")
    assert outside_temporary_directory(checkout) == str(checkout.resolve())
    monkeypatch.delenv("RUNNER_TEMP")
    assert outside_temporary_directory(checkout) == str(checkout.resolve())
