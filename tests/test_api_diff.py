# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — public API diff contract tests
"""Compare real release tags with changed working trees, and exercise every refusal and the CLI."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

import api_diff
from api_diff import (
    MAX_ARCHIVE_BYTES,
    MAX_MEMBERS,
    announced,
    main,
    newest_release,
    release_has_package,
    unpack_release_source,
    write_source_archive,
)
from api_diff import api_diff as diff
from release_check import check_version

SOURCE = Path(__file__).resolve().parents[1]
SURFACES = (
    "pyproject.toml",
    "CHANGELOG.md",
    "CITATION.cff",
    ".zenodo.json",
    "repository-domain.json",
)
PUBLIC = "def describe("


def _git(root: Path, *arguments: str) -> None:
    """Run Git without the developer's own settings, which may sign every commit and tag."""
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@invalid", *arguments],
        cwd=root,
        env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"},
        check=True,
        capture_output=True,
        timeout=300,
    )


@pytest.fixture
def release(tmp_path: Path) -> Path:
    """Supply a repository whose working tree equals its newest release tag."""
    root = tmp_path / "release"
    for name in (*SURFACES, *("codemeta.json",) * (SOURCE / "codemeta.json").exists()):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / name, root / name)
    shutil.copytree(
        SOURCE / "src/probantia_registry",
        root / "src/probantia_registry",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    _git(root, "init", "-q", "--initial-branch=main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "release")
    for tag in ("v0.0.0", "vnext", "release-1", "v" + check_version(root)):
        _git(root, "tag", tag)
    return root


def _declare_version(root: Path, version: str) -> None:
    """Move every release surface of the working tree to another version."""
    released = check_version(root)
    for name in (*SURFACES, "codemeta.json", "src/probantia_registry/__init__.py"):
        path = root / name
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace(released, version), encoding="utf-8")
    assert check_version(root) == version


def _remove_public_function(root: Path) -> None:
    path = root / "src/probantia_registry/describe.py"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace(PUBLIC, "def _renamed("), encoding="utf-8")


def _codes(root: Path) -> tuple[int, set[str]]:
    report = diff(root)
    return report.exit_code, {issue.code for issue in report.reasons}


def _announcing(released: str) -> str:
    """Name the next version that announces a breaking change: a minor one before 1.0, a major one after."""
    major, minor, _ = (int(part) for part in released.split("."))
    return f"{major + 1}.0.0" if major else f"0.{minor + 1}.0"


def test_the_repository_hides_no_breaking_change_against_its_newest_release() -> None:
    """Compare this checkout with its own newest release tag."""
    report = diff(SOURCE)
    assert report.exit_code == 0, report.as_dict()
    assert report.release is not None and report.version is not None


def test_an_unchanged_tree_passes_against_the_newest_version_tag(release: Path) -> None:
    """Choose the newest vX.Y.Z tag, ignore other tags, and find no breaking change."""
    report = diff(release)
    version = check_version(release)
    assert report.as_dict() == {
        "gate": "api_diff",
        "scope": "public_api_against_newest_release",
        "status": "pass",
        "release": version,
        "version": version,
        "compared": True,
        "breakages": [],
        "reasons": [],
    }


def test_a_release_without_a_package_has_nothing_to_compare(release: Path) -> None:
    """Pass, and say that nothing was compared, when the newest release has no ``src`` tree."""
    version = check_version(release)
    _git(release, "rm", "-r", "-q", "--cached", "src")
    _git(release, "commit", "-q", "-m", "release without a package")
    _git(release, "tag", "-f", "v" + version)
    report = diff(release)
    assert (report.exit_code, report.release, report.compared) == (0, version, False)


def test_an_unreadable_release_tag_is_unavailable(release: Path) -> None:
    """Report a newest tag that names no commit instead of passing without a comparison."""
    blob = release / ".git/refs/tags/v9.9.9"
    digest = subprocess.run(
        ["git", "hash-object", "-w", "pyproject.toml"],
        cwd=release,
        check=True,
        capture_output=True,
        text=True,
        timeout=300,
    ).stdout
    blob.write_bytes(digest.encode())
    assert _codes(release) == (3, {"release_source_unavailable"})


def test_a_hidden_breaking_change_is_refused(release: Path) -> None:
    """Refuse a removed public function while the version stays the release's."""
    _remove_public_function(release)
    report = diff(release)
    assert (report.exit_code, {x.code for x in report.reasons}) == (
        2,
        {"breaking_change_not_announced"},
    )
    assert ("OBJECT_REMOVED", "probantia_registry.describe.describe") in report.breakages


def test_an_announced_breaking_change_passes_with_its_breakages(release: Path) -> None:
    """Admit the same change when the declared version announces it."""
    _remove_public_function(release)
    _declare_version(release, _announcing(check_version(release)))
    report = diff(release)
    assert report.exit_code == 0
    assert report.breakages


@pytest.mark.parametrize(
    ("bump", "breaking", "status"),
    [
        ("same", False, 0),
        ("patch", False, 0),
        ("same", True, 2),
        ("patch", True, 2),
        ("announced", True, 0),
    ],
)
def test_a_maintenance_head_passes_only_without_a_breaking_change(
    release: Path, bump: str, breaking: bool, status: int
) -> None:
    """Pass the release version or a patch bump without a break; refuse a break they carry."""
    released = check_version(release)
    major, minor, patch = (int(part) for part in released.split("."))
    declared = {
        "same": released,
        "patch": f"{major}.{minor}.{patch + 1}",
        "announced": _announcing(released),
    }[bump]
    _declare_version(release, declared)
    if breaking:
        _remove_public_function(release)
    report = diff(release)
    assert (report.exit_code, report.version, bool(report.breakages)) == (
        status,
        declared,
        breaking,
    )


@pytest.mark.parametrize(
    ("release_version", "version", "expected"),
    [
        ("0.1.1", "0.2.0", True),
        ("0.1.1", "1.0.0", True),
        ("0.1.1", "0.1.2", False),
        ("0.1.1", "0.1.1", False),
        ("1.4.0", "1.5.0", False),
        ("1.4.0", "2.0.0", True),
    ],
)
def test_the_version_rule_follows_semantic_versioning(
    release_version: str, version: str, expected: bool
) -> None:
    """Announce a break with a new minor version before 1.0 and a new major version after."""
    assert announced(release_version, version) is expected


def test_a_version_mismatch_is_reported_by_the_release_check(release: Path) -> None:
    """Pass on the release check's own refusal when the surfaces disagree."""
    path = release / "pyproject.toml"
    path.write_text(path.read_text(encoding="utf-8").replace('\nversion = "', '\nversion = "9', 1))
    assert _codes(release) == (2, {"version_mismatch"})


def test_missing_tags_and_git_failures_are_unavailable(tmp_path: Path, release: Path) -> None:
    """Report a checkout without release tags, a damaged one and a git that cannot start."""
    for tag in ("v0.0.0", "v" + check_version(release)):
        _git(release, "tag", "-d", tag)
    assert _codes(release) == (3, {"release_tag_unavailable"})
    damaged = tmp_path / "damaged"
    damaged.mkdir()
    (damaged / ".git").write_bytes(b"no repository\n")
    assert newest_release(damaged) == api_diff.ApiIssue("git", "release_tags_unavailable", 3)
    absent = tmp_path / "absent"
    unavailable = api_diff.ApiIssue("git", "git_unavailable", 3)
    assert newest_release(absent) == unavailable
    assert release_has_package(absent, "0.1.1") == unavailable
    assert unpack_release_source(absent, "0.1.1", tmp_path) == unavailable


def test_a_missing_tag_source_is_unavailable(release: Path, tmp_path: Path) -> None:
    """Report a release whose tag cannot be read or archived."""
    assert release_has_package(release, "9.9.9") == api_diff.ApiIssue(
        "git", "release_source_unavailable", 3
    )
    assert unpack_release_source(release, "9.9.9", tmp_path) == api_diff.ApiIssue(
        "git", "release_source_unavailable", 3
    )


@pytest.mark.parametrize(
    ("files", "size"), [(1, MAX_ARCHIVE_BYTES), (MAX_MEMBERS, 0)], ids=["bytes", "members"]
)
def test_an_oversized_release_source_is_refused(release: Path, files: int, size: int) -> None:
    """Refuse a tagged source tree above the byte or member bound."""
    folder = release / "src/many"
    folder.mkdir()
    for number in range(files):
        (folder / f"{number}.txt").write_bytes(bytes(size))
    _git(release, "add", "src/many")
    _git(release, "commit", "-q", "-m", "an oversized source tree")
    _git(release, "tag", "-f", "v" + check_version(release))
    assert _codes(release) == (2, {"release_source_too_large"})


def _tar(*members: tuple[str, bytes | None, bytes]) -> bytes:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, kind, data in members:
            info = tarfile.TarInfo(name)
            if kind is None:
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
            else:
                info.type = kind
                info.linkname = "elsewhere"
                archive.addfile(info)
    return stream.getvalue()


@pytest.mark.parametrize(
    "archive",
    [
        _tar(("src/../escape.py", None, b"x")),
        _tar(("/src/absolute.py", None, b"x")),
        _tar(("other/module.py", None, b"x")),
        _tar(("src/link.py", tarfile.SYMTYPE, b"")),
        b"not a tar archive" * 64,
    ],
    ids=["parent", "absolute", "outside", "link", "garbage"],
)
def test_an_unselected_archive_member_is_refused(tmp_path: Path, archive: bytes) -> None:
    """Refuse escaping, foreign, linked or malformed archive content and write nothing outside."""
    destination = tmp_path / "unpacked"
    destination.mkdir()
    issue = write_source_archive(archive, destination)
    assert issue is not None
    assert issue.code in {"release_source_member_refused", "release_source_not_tar"}
    assert not (tmp_path / "escape.py").exists()
    assert not list(destination.rglob("*.py"))


def test_a_link_in_the_tagged_source_is_refused(release: Path, tmp_path: Path) -> None:
    """Refuse a symbolic link that a real release tag carries below ``src``."""
    (release / "src/link.py").symlink_to("elsewhere.py")
    _git(release, "add", "src/link.py")
    _git(release, "commit", "-q", "-m", "a linked source")
    _git(release, "tag", "v9.9.9")
    destination = tmp_path / "unpacked"
    destination.mkdir()
    assert unpack_release_source(release, "9.9.9", destination) == api_diff.ApiIssue(
        "git", "release_source_member_refused"
    )


def test_directories_and_files_of_the_tagged_source_are_written(
    release: Path, tmp_path: Path
) -> None:
    """Write exactly the package files of the release tag beneath the destination."""
    destination = tmp_path / "unpacked"
    destination.mkdir()
    assert unpack_release_source(release, check_version(release), destination) is None
    written = {
        path.relative_to(destination).as_posix(): path.read_bytes()
        for path in destination.rglob("*")
        if path.is_file()
    }
    assert written == {
        path.relative_to(release).as_posix(): path.read_bytes()
        for path in (release / "src").rglob("*")
        if path.is_file()
    }


def test_an_unloadable_package_is_unavailable(release: Path) -> None:
    """Report a release whose source tree holds no such package instead of comparing nothing."""
    version = check_version(release)
    package = release / "src/probantia_registry"
    _git(release, "mv", "src/probantia_registry", "src/another_package")
    _git(release, "commit", "-q", "-m", "a release under another package name")
    _git(release, "tag", "-f", "v" + version)
    (release / "src/another_package").rename(package)
    assert _codes(release) == (3, {"package_not_loadable"})


def test_the_newest_release_is_the_highest_version(release: Path) -> None:
    """Order the tags by their numbers; as text, 98.10.0 comes before 98.9.0."""
    for tag in ("v98.9.0", "v98.10.0", "v98.9.1"):
        _git(release, "tag", tag)
    assert newest_release(release) == "98.10.0"


def test_a_package_with_a_syntax_error_is_unavailable(release: Path) -> None:
    """Name the tree that Python cannot parse, the present one or the released one."""
    source = release / "src/probantia_registry/__init__.py"
    good = source.read_text(encoding="utf-8")
    source.write_text(good + "\ndef broken(:\n", encoding="utf-8")
    [present] = diff(release).reasons
    assert (present.path, present.code, present.exit_code) == ("src", "package_not_loadable", 3)
    _git(release, "commit", "-q", "-a", "-m", "a release that does not parse")
    _git(release, "tag", "-f", "v" + check_version(release))
    source.write_text(good, encoding="utf-8")
    [released] = diff(release).reasons
    assert (released.path, released.code) == ("release", "package_not_loadable")


def test_the_command_line_entry_point_reports_through_the_process_status(release: Path) -> None:
    """Run the tool as a script, as the preflight does, and read its status and report."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--parallel-mode",
            "--branch",
            "--source=tools",
            str(SOURCE / "tools/api_diff.py"),
            "--root",
            str(release),
            "--json",
        ],
        cwd=SOURCE,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "pass"


def test_public_cli_results_and_report_failures(release: Path, tmp_path: Path) -> None:
    """Exercise JSON and plain reports, parsing results and unusable report streams."""
    output = io.StringIO()
    assert main(["--root", str(release), "--json"], stdout=output) == 0
    assert json.loads(output.getvalue())["status"] == "pass"
    plain = io.StringIO()
    assert main(["--root", str(release)], stdout=plain) == 0
    assert plain.getvalue() == "Public API against the newest release: pass\n"
    assert main(["--help"], stdout=io.StringIO()) == 0
    assert main(["--unknown"], stdout=io.StringIO()) == 4
    closed = io.StringIO()
    closed.close()
    assert main(["--root", str(release)], stdout=closed) == 3
    file = tmp_path / "readonly"
    file.write_text("preserved")
    with file.open() as readonly:
        assert main(["--root", str(release)], stdout=readonly) == 3


@pytest.mark.parametrize("value", ["bad\0root", "\ud800"])
def test_an_invalid_root_is_refused_before_any_comparison(value: str) -> None:
    """Classify an unusable root as an invalid invocation."""
    assert diff(Path(value)).as_dict()["reasons"] == [
        {"path": "invocation", "code": "invalid_root"}
    ]
    assert main(["--root", value, "--json"], stdout=io.StringIO()) == 4
