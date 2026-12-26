# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — reproducible wheel behaviour
"""Build the actual wheel twice from perturbed exports, and refuse each failure mode."""

from __future__ import annotations

import importlib.metadata
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from project_environment import DEFAULT, SETTING, environment_executable
from repro_build import compare_builds, export_index, main, shift_mtimes
from temporary_directory import use_temporary_directory
from wheel_boundary import SOURCE_DATE_EPOCH, BoundaryIssue

ROOT = Path(__file__).resolve().parents[1]


def _report(arguments: list[str]) -> tuple[int, dict[str, object]]:
    stream = io.StringIO()
    code = main(arguments, output=stream)
    return code, json.loads(stream.getvalue())


def test_actual_wheel_is_reproducible() -> None:
    """Build byte-identical wheels from two perturbed exports of the actual index."""
    code, report = _report(["--root", str(ROOT), "--json"])
    assert code == 0, report
    assert report["gate"] == "repro_build"
    assert report["status"] == "pass"
    assert report["reasons"] == []
    inputs = report["inputs"]
    assert isinstance(inputs, dict)
    assert inputs["source_date_epoch"] == SOURCE_DATE_EPOCH
    assert inputs["poetry_core"] == importlib.metadata.version("poetry-core")
    assert len(str(report["wheel_sha256"])) == 64


def test_shift_mtimes(tmp_path: Path) -> None:
    """Shift every regular file and skip links."""
    (tmp_path / "a").write_text("a")
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "c").write_text("c")
    (tmp_path / "link").symlink_to(tmp_path / "a")
    files = [tmp_path / "a", tmp_path / "b" / "c"]
    before = [path.stat().st_mtime_ns for path in files]
    assert shift_mtimes(tmp_path, 3600) == 2
    assert [path.stat().st_mtime_ns - 3_600_000_000_000 for path in files] == before
    assert shift_mtimes(tmp_path / "b" / "missing-dir", 1) == 0


#: A build backend inside the project. Its wheel records the directory it was built in, so two exports differ.
BACKEND = '''"""Write a wheel that records where it was built."""

import os
import zipfile

INFO = "example-1.0.dist-info/"


def build_wheel(directory, config_settings=None, metadata_directory=None):
    """Write the wheel and return its name."""
    name = "example-1.0-py3-none-any.whl"
    with zipfile.ZipFile(os.path.join(directory, name), "w") as archive:
        archive.writestr("example/built_in.txt", os.getcwd())
        archive.writestr(INFO + "METADATA", "Metadata-Version: 2.4\\nName: example\\nVersion: 1.0\\n")
        archive.writestr(INFO + "WHEEL", "Wheel-Version: 1.0\\nTag: py3-none-any\\n")
        archive.writestr(INFO + "RECORD", "")
    return name
'''
PROJECT = """[build-system]
requires = []
build-backend = "backend"
backend-path = ["."]
[project]
name = "example"
version = "1.0"
"""


def make_repository(root: Path, files: dict[str, str | Path]) -> Path:
    """Create a repository whose index holds each text as a file and each path as a link to it.

    Its default tool environment is a link to the one this checkout uses, outside the index.
    """
    root.mkdir()
    for name, content in files.items():
        if isinstance(content, Path):
            (root / name).symlink_to(content)
        else:
            (root / name).write_text(content, encoding="utf-8")
    subprocess.run(["/usr/bin/git", "init", "-q", "-b", "main"], cwd=root, check=True, timeout=300)
    subprocess.run(["/usr/bin/git", "add", "-A"], cwd=root, check=True, timeout=300)
    (root / DEFAULT).symlink_to((ROOT / environment_executable("uv")).parent.parent)
    return root


def test_export_failures(tmp_path: Path) -> None:
    """Refuse an export when Git fails and report it unavailable when Git cannot start."""
    subprocess.run(
        ["/usr/bin/git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True, timeout=300
    )
    (tmp_path / "existing").mkdir()
    (tmp_path / "existing" / "file").write_text("x")
    issue = export_index(tmp_path, tmp_path / "unborn-export")
    assert issue == BoundaryIssue("git", "export_failed")
    assert export_index(tmp_path / "absent", tmp_path / "x") == BoundaryIssue(
        "git", "export_unavailable", 3
    )


def test_versions_fall_back_to_unavailable(tmp_path: Path) -> None:
    """Record unavailable versions instead of guessing them.

    The project's second build removes the link to the tool environment, so neither tool can answer.
    The lock still names a backend, which is no answer.
    """
    root = tmp_path / "repository"
    leaving = (
        'if "second-export" in os.getcwd() and os.path.islink({link!r}):\n    os.unlink({link!r})\n'
    ).format(link=str(root / DEFAULT))
    files: dict[str, str | Path] = {
        "pyproject.toml": PROJECT,
        "backend.py": BACKEND + "\n\n" + leaving,
        "requirements-dev.txt": "poetry-core==0.0.1\n",
    }
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            "--parallel-mode",
            "--source=tools",
            str(ROOT / "tools" / "repro_build.py"),
            "--root",
            str(make_repository(root, files)),
            "--json",
        ],
        cwd=ROOT,
        env={name: value for name, value in os.environ.items() if name != SETTING},
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 2, result.stderr
    inputs = json.loads(result.stdout)["inputs"]
    assert (inputs["poetry_core"], inputs["uv"]) == ("unavailable", "unavailable")


def test_refusals_before_building(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse an invalid root and a temporary directory inside the checkout."""
    assert compare_builds(Path("bad\0root"))[0] == (BoundaryIssue("invocation", "invalid_root", 4),)
    use_temporary_directory(monkeypatch, ROOT / ".tool-cache")
    assert compare_builds(ROOT)[0] == (BoundaryIssue("TMPDIR", "temporary_inside_checkout"),)


def test_empty_index_export_is_refused(tmp_path: Path) -> None:
    """Refuse a comparison when the exports hold links but no file whose time could be shifted."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "pyproject.toml").write_text(PROJECT)
    (elsewhere / "backend.py").write_text(BACKEND)
    links: dict[str, str | Path] = {path.name: path for path in elsewhere.iterdir()}
    assert compare_builds(make_repository(tmp_path / "repository", links))[0] == (
        BoundaryIssue("export", "export_empty"),
    )


def test_export_and_build_failures_stop_the_comparison(tmp_path: Path) -> None:
    """Stop at the export of an empty index and at the build of a project without a valid table."""
    assert compare_builds(make_repository(tmp_path / "empty", {}))[0] == (
        BoundaryIssue("git", "export_failed"),
    )
    invalid = make_repository(tmp_path / "invalid", {"pyproject.toml": "not a table\n"})
    assert compare_builds(invalid)[0] == (BoundaryIssue("build", "wheel_build_failed"),)


def test_different_wheels_are_refused(tmp_path: Path) -> None:
    """Refuse a project whose wheel depends on the directory it is built in, and record both digests."""
    repository = make_repository(
        tmp_path / "repository",
        {"pyproject.toml": PROJECT, "backend.py": BACKEND, "requirements-dev.txt": ""},
    )
    issues, facts = compare_builds(repository)
    assert issues == (BoundaryIssue("wheel", "wheel_not_reproducible"),)
    assert facts["wheel_sha256"] != facts["second_wheel_sha256"]


@pytest.mark.parametrize(
    ("arguments", "code"),
    [(["--root"], "invalid_arguments"), (["--unknown"], "unknown_arguments")],
)
def test_invalid_invocations(arguments: list[str], code: str) -> None:
    """Report invalid and unknown arguments as invalid invocations."""
    assert _report(arguments) == (
        4,
        {
            "gate": "repro_build",
            "status": "invalid",
            "reasons": [{"path": "invocation", "code": code}],
        },
    )


def test_unwritable_output_and_a_reported_refusal(tmp_path: Path) -> None:
    """Report the refusal of an empty index, and return unavailable when that report cannot be written."""
    arguments = ["--root", str(make_repository(tmp_path / "empty", {})), "--json"]
    with Path("/dev/full").open("wb", buffering=0) as device:
        full = io.TextIOWrapper(device, encoding="utf-8", write_through=True)
        assert main(["--unknown"], output=full) == 4
        assert main(arguments, output=full) == 3
    assert _report(arguments) == (
        2,
        {
            "gate": "repro_build",
            "status": "refused",
            "reasons": [{"path": "git", "code": "export_failed"}],
        },
    )


def test_command_runs_as_a_real_process() -> None:
    """Run the tool as a script in a child process under coverage."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            "--parallel-mode",
            "--source=tools",
            str(ROOT / "tools" / "repro_build.py"),
            "--unknown",
        ],
        cwd=ROOT,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 4, result.stderr
    assert json.loads(result.stdout)["reasons"] == [
        {"path": "invocation", "code": "unknown_arguments"}
    ]
