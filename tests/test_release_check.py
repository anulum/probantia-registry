# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — release gates
"""Check one version everywhere and the tag on main against real files and Git."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from release_check import ReleaseRefusal, check_tag, check_version, declared_versions, main

ROOT = Path(__file__).resolve().parents[1]
SURFACES = ["CHANGELOG.md", "CITATION.cff", ".zenodo.json"]


@pytest.fixture
def release(tmp_path: Path) -> Path:
    """Copy the actual release surfaces of this checkout."""
    for name in SURFACES:
        shutil.copyfile(ROOT / name, tmp_path / name)
    return tmp_path


def _git(root: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments], cwd=root, capture_output=True, text=True, check=True, timeout=30
    )
    return result.stdout.strip()


def test_actual_surfaces_declare_one_release_version(release: Path) -> None:
    """Agree on the actual version on every surface and in its tag."""
    version = check_version(release)
    assert check_version(release, "v" + version) == version
    with pytest.raises(ReleaseRefusal) as tag:
        check_version(release, "v9.9.9")
    assert (tag.value.path, tag.value.code) == ("tag", "version_mismatch")
    with pytest.raises(ReleaseRefusal) as lifecycle:
        check_version(release, lifecycle="public_repository")
    assert lifecycle.value.code == "release_not_admitted"


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("CHANGELOG.md", "## [0.", "## [9.0."),
        (".zenodo.json", '"version": "', '"version": "9'),
    ],
)
def test_each_surface_mismatch_is_refused_by_name(
    release: Path, name: str, old: str, new: str
) -> None:
    """Name the surface whose version differs from the citation's version."""
    path = release / name
    path.write_text(path.read_text().replace(old, new, 1))
    with pytest.raises(ReleaseRefusal) as refused:
        check_version(release)
    assert (refused.value.path, refused.value.code) == (name, "version_mismatch")


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("CITATION.cff", "version: 0.0.1.dev0\n", "version_not_released_form"),
        ("CITATION.cff", "cff-version: 1.2.0\n", "version_not_released_form"),
        (".zenodo.json", "{", "zenodo_not_json"),
    ],
)
def test_malformed_version_sources_are_refused(
    release: Path, name: str, content: str, code: str
) -> None:
    """Refuse a development version, a missing version and an unreadable source."""
    (release / name).write_text(content)
    with pytest.raises(ReleaseRefusal) as refused:
        check_version(release)
    assert refused.value.code == code


def test_surfaces_without_a_version_report_none(release: Path) -> None:
    """Report a surface that declares no version, or more than one, as absent."""
    (release / "CHANGELOG.md").write_text("## [Unreleased]\n")
    (release / "CITATION.cff").write_text("version: 1\nversion: 2\n")
    (release / ".zenodo.json").write_text('{"version": 1}')
    assert set(declared_versions(release).values()) == {None}
    (release / ".zenodo.json").write_text("[]")
    assert declared_versions(release)[".zenodo.json"] is None


def test_inputs_refuse_links_absence_excess_and_encoding(release: Path) -> None:
    """Refuse a linked, missing, oversized or non-UTF-8 surface."""
    path = release / "CITATION.cff"
    original = path.read_bytes()
    path.write_bytes(b"\xff")
    with pytest.raises(ReleaseRefusal) as encoding:
        check_version(release)
    assert encoding.value.code == "input_not_utf8"
    path.write_bytes(b" " * 1_048_577)
    with pytest.raises(ReleaseRefusal) as excess:
        check_version(release)
    assert excess.value.code == "input_limit_exceeded"
    path.unlink()
    with pytest.raises(ReleaseRefusal) as absent:
        check_version(release)
    assert (absent.value.code, absent.value.exit_code) == ("input_unavailable", 3)
    target = release / "target.cff"
    target.write_bytes(original)
    path.symlink_to(target)
    with pytest.raises(ReleaseRefusal) as linked:
        check_version(release)
    assert linked.value.code == "input_link_refused"


def test_tag_must_be_the_checked_out_commit_on_main(release: Path) -> None:
    """Admit the tag on main and refuse another ref, a missing tag, another commit and a side branch."""
    version = check_version(release)
    tag = "v" + version
    _git(release, "init", "-q", "--initial-branch=main")
    _git(release, "-c", "user.name=t", "-c", "user.email=t@invalid", "add", "-A")
    _git(release, "-c", "user.name=t", "-c", "user.email=t@invalid", "commit", "-q", "-m", "r")
    with pytest.raises(ReleaseRefusal) as missing:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert missing.value.code == "tag_unavailable"
    _git(release, "tag", tag)
    head = _git(release, "rev-parse", "HEAD")
    with pytest.raises(ReleaseRefusal) as off_main:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert off_main.value.code == "tag_not_on_main"
    _git(release, "update-ref", "refs/remotes/origin/main", head)
    assert check_tag(release, tag, f"refs/tags/{tag}") == f"{version} {head}"
    report = io.StringIO()
    assert (
        main(
            ["tag", "--root", str(release), "--tag", tag, "--ref", f"refs/tags/{tag}"],
            output=report,
        )
        == 0
    )
    assert json.loads(report.getvalue())["commit"] == head
    with pytest.raises(ReleaseRefusal) as ref:
        check_tag(release, tag, "refs/heads/main")
    assert ref.value.code == "ref_not_the_tag"
    (release / "extra.txt").write_text("next")
    _git(release, "-c", "user.name=t", "-c", "user.email=t@invalid", "add", "-A")
    _git(release, "-c", "user.name=t", "-c", "user.email=t@invalid", "commit", "-q", "-m", "n")
    with pytest.raises(ReleaseRefusal) as moved:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert moved.value.code == "tag_not_checked_out"


def test_tag_refuses_when_git_cannot_start(release: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Report an unavailable Git executable as unavailable input, not as a passed check."""
    monkeypatch.setattr("release_check.GIT", str(release / "absent-git"))
    version = check_version(release)
    with pytest.raises(ReleaseRefusal) as unavailable:
        check_tag(release, "v" + version, "refs/tags/v" + version)
    assert (unavailable.value.code, unavailable.value.exit_code) == ("git_unavailable", 3)


def test_cli_reports_every_command(release: Path) -> None:
    """Run both commands, a refusal, invalid invocations and a closed output stream."""

    def run(*arguments: str) -> tuple[int, str]:
        stream = io.StringIO()
        return main(list(arguments), output=stream), stream.getvalue()

    version = check_version(release)
    code, text = run("version", "--root", str(release), "--tag", f"v{version}")
    assert code == 0 and json.loads(text)["version"] == version
    code, text = run("version", "--root", str(release), "--tag", "v9.9.9")
    assert code == 2 and json.loads(text)["status"] == "refused"
    _git(release, "init", "-q", "--initial-branch=main")
    code, text = run("tag", "--root", str(release), "--tag", f"v{version}", "--ref", "x")
    assert code == 2 and json.loads(text)["reasons"][0]["code"] == "ref_not_the_tag"
    code, text = run(
        "tag", "--root", str(release), "--tag", f"v{version}", "--ref", f"refs/tags/v{version}"
    )
    assert code == 3 and json.loads(text)["status"] == "unavailable"
    for arguments in (["tag"], ["unknown"], ["version", "--extra"]):
        code, text = run(*arguments)
        assert code == 4 and json.loads(text)["status"] == "invalid"
    closed = io.StringIO()
    closed.close()
    assert main(["version", "--root", str(release)], output=closed) == 3
    with pytest.raises(SystemExit) as help_exit:
        main(["--help"])
    assert help_exit.value.code == 0


def test_the_native_command_runs_as_its_own_process() -> None:
    """Run the real command line under coverage against this checkout's actual surfaces."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            "--parallel-mode",
            "--source=tools",
            str(ROOT / "tools/release_check.py"),
            "version",
            "--root",
            str(ROOT),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["status"] == "pass"
