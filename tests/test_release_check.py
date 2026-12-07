# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — release gates
"""Check one version everywhere and the annotated tag on main against real files and Git."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import release_check
from preflight_checks import run_check
from release_check import (
    ReleaseRefusal,
    check_tag,
    check_version,
    declared_lifecycle,
    declared_versions,
    main,
)

ROOT = Path(__file__).resolve().parents[1]
SURFACES = ["CHANGELOG.md", "CITATION.cff", ".zenodo.json", "repository-domain.json"]
GIT_USER = ("-c", "user.name=t", "-c", "user.email=t@invalid")


@pytest.fixture
def release(tmp_path: Path) -> Path:
    """Copy the actual release surfaces of this checkout."""
    root = tmp_path / "checkout"
    root.mkdir()
    for name in SURFACES:
        shutil.copyfile(ROOT / name, root / name)
    return root


def _git(root: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *GIT_USER, *arguments],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return result.stdout.strip()


def _committed(root: Path) -> str:
    _git(root, "init", "-q", "--initial-branch=main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "r")
    return _git(root, "rev-parse", "HEAD")


def test_actual_surfaces_declare_one_release_version(release: Path) -> None:
    """Agree on the actual version on every surface and in its tag."""
    version = check_version(release)
    assert check_version(release, "v" + version) == version
    assert declared_lifecycle(release) == "release_or_deployment"
    with pytest.raises(ReleaseRefusal) as tag:
        check_version(release, "v9.9.9")
    assert (tag.value.path, tag.value.code) == ("tag", "version_mismatch")


@pytest.mark.parametrize(
    ("content", "code", "exit_code"),
    [
        ('{"lifecycle": "public_repository"}', "release_not_admitted", 2),
        ('{"lifecycle": 1}', "lifecycle_missing", 2),
        ("[]", "lifecycle_missing", 2),
        ('{"lifecycle": "a", "lifecycle": "b"}', "descriptor_not_json", 2),
        ('{"lifecycle": NaN}', "descriptor_not_json", 2),
        ("{", "descriptor_not_json", 2),
        (None, "input_unavailable", 3),
    ],
)
def test_the_lifecycle_is_read_from_the_descriptor(
    release: Path, content: str | None, code: str, exit_code: int
) -> None:
    """Admit a release only when the checkout's own descriptor declares the release lifecycle."""
    path = release / "repository-domain.json"
    if content is None:
        path.unlink()
    else:
        path.write_text(content)
    with pytest.raises(ReleaseRefusal) as refused:
        check_version(release)
    assert (refused.value.path, refused.value.code, refused.value.exit_code) == (
        "repository-domain.json",
        code,
        exit_code,
    )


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
    "heading",
    [
        "## [0.0.1] - 2026-02-30",
        "## [0.0.1] - 2026-99-99",
        "## [9.9.9]\n\n## [0.0.1] - 2026-12-06",
        "## [9.9.9] - draft\n\n## [0.0.1] - 2026-12-06",
    ],
)
def test_the_first_released_section_needs_a_real_date(release: Path, heading: str) -> None:
    """Refuse an impossible date, and an undated section above the released one."""
    path = release / "CHANGELOG.md"
    text = path.read_text()
    current = next(line for line in text.splitlines() if line.startswith("## [0."))
    path.write_text(text.replace(current, heading, 1))
    assert declared_versions(release)["CHANGELOG.md"] is None
    with pytest.raises(ReleaseRefusal) as refused:
        check_version(release)
    assert (refused.value.path, refused.value.code) == ("CHANGELOG.md", "version_mismatch")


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
    (release / "CHANGELOG.md").write_text("## [0.0.1] - 2026-12-06\n")
    versions = declared_versions(release)
    assert versions[".zenodo.json"] is None and versions["CHANGELOG.md"] == "0.0.1"


def test_inputs_refuse_links_absence_excess_encoding_and_non_regular_files(
    release: Path,
) -> None:
    """Refuse a linked, missing, oversized, non-UTF-8 or non-regular surface."""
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
    target = release.parent / "target.cff"
    target.write_bytes(original)
    path.symlink_to(target)
    with pytest.raises(ReleaseRefusal) as linked:
        check_version(release)
    assert linked.value.code == "input_link_refused"
    path.unlink()
    os.mkfifo(path)
    with pytest.raises(ReleaseRefusal) as fifo:
        check_version(release)
    assert (fifo.value.path, fifo.value.code) == ("CITATION.cff", "input_not_regular")


def test_a_linked_root_and_an_invalid_root_are_refused(release: Path) -> None:
    """Refuse a checkout reached through a link, and a root name that cannot be a path."""
    linked = release.parent / "linked"
    linked.symlink_to(release)
    with pytest.raises(ReleaseRefusal) as root_link:
        check_version(linked)
    assert (root_link.value.path, root_link.value.code) == ("repository_root", "root_link_refused")
    with pytest.raises(ReleaseRefusal) as invalid:
        check_tag(Path("bad\0root"), "v0.0.1", "refs/tags/v0.0.1")
    assert (invalid.value.code, invalid.value.exit_code) == ("invalid_root", 4)


def test_tag_must_be_annotated_on_the_unchanged_checked_out_commit_on_main(
    release: Path,
) -> None:
    """Admit an annotated tag on main; refuse a lightweight tag, another ref, a moved or changed tree."""
    version = check_version(release)
    tag = "v" + version
    head = _committed(release)
    with pytest.raises(ReleaseRefusal) as missing:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert missing.value.code == "tag_unavailable"
    _git(release, "tag", tag)
    with pytest.raises(ReleaseRefusal) as lightweight:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert lightweight.value.code == "tag_not_annotated"
    _git(release, "tag", "-d", tag)
    _git(release, "tag", "-a", tag, _git(release, "rev-parse", "HEAD^{tree}"), "-m", "tree")
    with pytest.raises(ReleaseRefusal) as on_tree:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert on_tree.value.code == "tag_not_on_a_commit"
    _git(release, "tag", "-d", tag)
    _git(release, "tag", "-a", tag, "-m", "release")
    with pytest.raises(ReleaseRefusal) as off_main:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert off_main.value.code == "tag_not_on_main"
    _git(release, "update-ref", "refs/remotes/origin/main", head)
    assert check_tag(release, tag, f"refs/tags/{tag}") == f"{version} {head}"
    report = io.StringIO()
    arguments = ["tag", "--root", str(release), "--tag", tag, "--ref", f"refs/tags/{tag}"]
    assert main(arguments, output=report) == 0
    assert json.loads(report.getvalue())["commit"] == head
    with pytest.raises(ReleaseRefusal) as ref:
        check_tag(release, tag, "refs/heads/main")
    assert ref.value.code == "ref_not_the_tag"
    (release / "extra.txt").write_text("next")
    _git(release, "add", "-A")
    _git(release, "commit", "-q", "-m", "n")
    with pytest.raises(ReleaseRefusal) as moved:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert moved.value.code == "tag_not_checked_out"


def test_a_tag_over_changed_tracked_files_is_refused(release: Path) -> None:
    """Refuse version files edited in the working tree after the tagged commit."""
    head = _committed(release)
    _git(release, "update-ref", "refs/remotes/origin/main", head)
    for name in ("CHANGELOG.md", "CITATION.cff", ".zenodo.json"):
        path = release / name
        path.write_text(path.read_text().replace("0.0.1", "9.9.9"))
    _git(release, "tag", "-a", "v9.9.9", "-m", "release")
    assert check_version(release, "v9.9.9") == "9.9.9"
    with pytest.raises(ReleaseRefusal) as changed:
        check_tag(release, "v9.9.9", "refs/tags/v9.9.9")
    assert (changed.value.path, changed.value.code) == ("tag", "working_tree_changed")


@pytest.mark.parametrize(
    ("failing", "path", "code"),
    [
        (("rev-parse", "--verify", "HEAD"), "git", "head_unavailable"),
        (("status", "--porcelain", "--untracked-files=no"), "git", "status_unavailable"),
    ],
)
def test_git_failures_after_the_tag_are_unavailable(
    release: Path, monkeypatch: pytest.MonkeyPatch, failing: tuple[str, ...], path: str, code: str
) -> None:
    """Report a failing HEAD or status read as unavailable instead of comparing empty output."""
    head = _committed(release)
    version = check_version(release)
    tag = "v" + version
    _git(release, "tag", "-a", tag, "-m", "release")
    _git(release, "update-ref", "refs/remotes/origin/main", head)
    real = release_check._git

    def fake(root: Path, *arguments: str) -> tuple[int, str]:
        if arguments == failing:
            return 128, ""
        return real(root, *arguments)

    monkeypatch.setattr("release_check._git", fake)
    with pytest.raises(ReleaseRefusal) as unavailable:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert (unavailable.value.path, unavailable.value.code, unavailable.value.exit_code) == (
        path,
        code,
        3,
    )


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
    assert json.loads(text)["reasons"] == []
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


def test_preflight_refuses_a_version_split(tmp_path: Path) -> None:
    """Run the release-version check through the preflight boundary on a split checkout."""
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(ROOT / ".venv/bin/python")
    (tmp_path / "tools").mkdir()
    for name in ("release_check.py", "repository_policy.py", "command_runner.py"):
        shutil.copyfile(ROOT / "tools" / name, tmp_path / "tools" / name)
    for name in SURFACES:
        shutil.copyfile(ROOT / name, tmp_path / name)
    assert run_check(tmp_path, "release-version").status == "pass"
    zenodo = tmp_path / ".zenodo.json"
    zenodo.write_text(zenodo.read_text().replace('"version": "', '"version": "9'))
    result = run_check(tmp_path, "release-version")
    assert (result.status, result.exit_code, result.code) == ("refused", 2, "check_failed")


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


def test_a_directory_surface_is_not_regular(release: Path) -> None:
    """Classify a directory where a surface file is expected as not regular, never as unavailable."""
    path = release / "CITATION.cff"
    path.unlink()
    path.mkdir()
    with pytest.raises(ReleaseRefusal) as refused:
        check_version(release)
    assert (refused.value.path, refused.value.code, refused.value.exit_code) == (
        "CITATION.cff",
        "input_not_regular",
        2,
    )


@pytest.mark.parametrize(
    "text",
    [
        '{"version": "0.0.1", "version": "0.0.1"}',
        '{"version": "0.0.1", "size": NaN}',
        '{"version": "0.0.1", "size": -Infinity}',
        "[" * 100_000 + "]" * 100_000,
    ],
)
def test_the_zenodo_metadata_is_read_strictly(release: Path, text: str) -> None:
    """Refuse duplicate members, non-finite numbers and unbounded nesting in .zenodo.json."""
    (release / ".zenodo.json").write_text(text)
    with pytest.raises(ReleaseRefusal) as refused:
        declared_versions(release)
    assert (refused.value.path, refused.value.code) == (".zenodo.json", "zenodo_not_json")
