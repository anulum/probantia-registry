# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — release gates
"""Check one version everywhere, the annotated tag on main and exact artefacts against real files and Git."""

from __future__ import annotations

import hashlib
import io
import json
import os
import resource
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from preflight_checks import run_check
from project_environment import SETTING, environment_executable
from release_check import (
    ReleaseRefusal,
    check_pin,
    check_tag,
    check_version,
    compare_builds,
    declared_lifecycle,
    declared_versions,
    expected_files,
    main,
    require_fresh,
    shift_export_mtimes,
    verify_manifest,
    write_manifest,
)
from wheel_boundary import SOURCE_DATE_EPOCH

ROOT = Path(__file__).resolve().parents[1]
SURFACES = [
    "pyproject.toml",
    "src/probantia_registry/__init__.py",
    "CHANGELOG.md",
    "CITATION.cff",
    ".zenodo.json",
    "codemeta.json",
    "repository-domain.json",
]
GIT_USER = ("-c", "user.name=t", "-c", "user.email=t@invalid")


@pytest.fixture
def release(tmp_path: Path) -> Path:
    """Copy the actual release surfaces of this checkout."""
    root = tmp_path / "checkout"
    for name in SURFACES:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    return root


def _git(root: Path, *arguments: str) -> str:
    """Run Git without the developer's own settings, which may sign every commit and tag."""
    result = subprocess.run(
        ["git", *GIT_USER, *arguments],
        cwd=root,
        env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"},
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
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
    with pytest.raises(ReleaseRefusal) as tag:
        check_version(release, "v9.9.9")
    assert (tag.value.path, tag.value.code) == ("tag", "version_mismatch")
    assert declared_lifecycle(release) == "release_or_deployment"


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
    "heading",
    [
        "## [0.1.0] - 2026-02-30",
        "## [0.1.0] - 2026-99-99",
        "## [9.9.9]\n\n## [0.1.0] - 2026-12-05",
        "## [9.9.9] - draft\n\n## [0.1.0] - 2026-12-05",
        "## 9.9.9 - 2026-12-05\n\n## [0.1.0] - 2026-12-05",
    ],
)
def test_the_first_released_section_needs_a_real_date(release: Path, heading: str) -> None:
    """Refuse an impossible date, and an undated or unbracketed section above the released one."""
    version = check_version(release)
    path = release / "CHANGELOG.md"
    text = path.read_text()
    current = next(line for line in text.splitlines() if line.startswith(f"## [{version}]"))
    path.write_text(text.replace(current, heading.replace("0.1.0", version), 1))
    assert declared_versions(release)["CHANGELOG.md"] is None
    with pytest.raises(ReleaseRefusal) as refused:
        check_version(release)
    assert (refused.value.path, refused.value.code) == ("CHANGELOG.md", "version_mismatch")


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("src/probantia_registry/__init__.py", '__version__ = "', '__version__ = "9'),
        ("CHANGELOG.md", "## [0.1.0]", "## [90.1.0]"),
        ("CITATION.cff", "\nversion: ", "\nversion: 9"),
        (".zenodo.json", '"version": "', '"version": "9'),
        ("codemeta.json", '\n  "version": "', '\n  "version": "9'),
    ],
)
def test_each_surface_mismatch_is_refused_by_name(
    release: Path, name: str, old: str, new: str
) -> None:
    """Name the surface whose version differs from the package version."""
    version = check_version(release)
    path = release / name
    old, new = (text.replace("0.1.0", version) for text in (old, new))
    path.write_text(path.read_text().replace(old, new, 1))
    with pytest.raises(ReleaseRefusal) as refused:
        check_version(release)
    assert (refused.value.path, refused.value.code) == (name, "version_mismatch")


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("pyproject.toml", '[project]\nversion = "0.1.0.dev0"\n', "version_not_released_form"),
        ("pyproject.toml", "[project]\n", "version_not_released_form"),
        ("pyproject.toml", "not = [toml", "pyproject_not_toml"),
        ("pyproject.toml", "deep = " + "[" * 100_000, "pyproject_not_toml"),
        (".zenodo.json", "{", "zenodo_not_json"),
        ("codemeta.json", "{", "codemeta_not_json"),
    ],
)
def test_malformed_version_sources_are_refused(
    release: Path, name: str, content: str, code: str
) -> None:
    """Refuse a development version, a missing version and unreadable sources."""
    (release / name).write_text(content)
    with pytest.raises(ReleaseRefusal) as refused:
        check_version(release)
    assert refused.value.code == code


def test_surfaces_without_a_version_report_none(release: Path) -> None:
    """Report a surface that declares no version, or more than one, as absent."""
    (release / "CHANGELOG.md").write_text("## [Unreleased]\n")
    (release / "CITATION.cff").write_text("version: 1\nversion: 2\n")
    (release / ".zenodo.json").write_text("[]")
    (release / "codemeta.json").write_text("[]")
    (release / "src/probantia_registry/__init__.py").write_text("")
    (release / "pyproject.toml").write_text('project = "text"\n')
    assert set(declared_versions(release).values()) == {None}


def test_inputs_refuse_links_absence_excess_encoding_and_non_regular_files(release: Path) -> None:
    """Refuse a linked, missing, oversized, non-UTF-8 or non-regular (FIFO, directory) surface."""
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
    path.unlink()
    path.mkdir()
    with pytest.raises(ReleaseRefusal) as directory:
        check_version(release)
    assert (directory.value.path, directory.value.code) == ("CITATION.cff", "input_not_regular")


def test_a_linked_root_and_an_invalid_root_are_refused(release: Path) -> None:
    """Refuse a checkout reached through a link, and a root name that cannot be a path."""
    linked = release.parent / "linked"
    linked.symlink_to(release)
    with pytest.raises(ReleaseRefusal) as root_link:
        check_version(linked)
    assert (root_link.value.path, root_link.value.code) == ("repository_root", "root_link_refused")
    with pytest.raises(ReleaseRefusal) as invalid:
        check_tag(Path("bad\0root"), "v0.1.0", "refs/tags/v0.1.0")
    assert (invalid.value.code, invalid.value.exit_code) == ("invalid_root", 4)


def test_tag_must_be_annotated_on_the_unchanged_checked_out_commit_on_main(
    release: Path,
) -> None:
    """Admit an annotated tag on main; refuse a lightweight or tree tag, another ref, a moved tree."""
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
    assert (off_main.value.code, off_main.value.exit_code) == ("main_unavailable", 3)
    unrelated = _git(release, "commit-tree", "HEAD^{tree}", "-m", "unrelated")
    _git(release, "update-ref", "refs/remotes/origin/main", unrelated)
    with pytest.raises(ReleaseRefusal) as beside_main:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert (beside_main.value.code, beside_main.value.exit_code) == ("tag_not_on_main", 2)
    ahead = _git(release, "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "ahead")
    _git(release, "update-ref", "refs/heads/ahead", ahead)
    short = release.parent / "short"
    options = ("--depth=1", "--no-single-branch", f"--branch={tag}")
    _git(release.parent, "clone", "-q", *options, release.as_uri(), str(short))
    _git(short, "update-ref", "refs/remotes/origin/main", ahead)
    with pytest.raises(ReleaseRefusal) as shallow:
        check_tag(short, tag, f"refs/tags/{tag}")
    assert (shallow.value.code, shallow.value.exit_code) == ("main_unavailable", 3)
    _git(release, "update-ref", "refs/remotes/origin/main", head)
    assert check_tag(release, tag, f"refs/tags/{tag}") == f"{version} {head}"
    fragment = release / "changelog.d/left-over.added.md"
    fragment.parent.mkdir()
    fragment.write_text("An entry no release section has.\n")
    with pytest.raises(ReleaseRefusal) as left_over:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert (left_over.value.path, left_over.value.code) == ("changelog.d", "fragments_not_compiled")
    fragment.unlink()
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
    version = check_version(release)
    head = _committed(release)
    _git(release, "update-ref", "refs/remotes/origin/main", head)
    for name in SURFACES[:6]:
        path = release / name
        path.write_text(path.read_text().replace(version, "9.9.9"))
    _git(release, "tag", "-a", "v9.9.9", "-m", "release")
    assert check_version(release, "v9.9.9") == "9.9.9"
    with pytest.raises(ReleaseRefusal) as changed:
        check_tag(release, "v9.9.9", "refs/tags/v9.9.9")
    assert (changed.value.path, changed.value.code) == ("tag", "working_tree_changed")


@pytest.mark.parametrize(
    ("damaged", "code"), [("HEAD", "head_unavailable"), ("index", "status_unavailable")]
)
def test_git_failures_after_the_tag_are_unavailable(release: Path, damaged: str, code: str) -> None:
    """Report an unborn HEAD or a damaged index as unavailable instead of comparing empty output."""
    head = _committed(release)
    tag = "v" + check_version(release)
    _git(release, "tag", "-a", tag, "-m", "release")
    _git(release, "update-ref", "refs/remotes/origin/main", head)
    assert check_tag(release, tag, f"refs/tags/{tag}")
    content = b"ref: refs/heads/unborn\n" if damaged == "HEAD" else b"not an index"
    (release / ".git" / damaged).write_bytes(content)
    with pytest.raises(ReleaseRefusal) as unavailable:
        check_tag(release, tag, f"refs/tags/{tag}")
    assert (unavailable.value.path, unavailable.value.code, unavailable.value.exit_code) == (
        "git",
        code,
        3,
    )


def test_tag_refuses_when_git_cannot_start(release: Path) -> None:
    """Report Git as unavailable, not as a passed check, when this user may start no further process."""
    version = check_version(release)
    limits = resource.getrlimit(resource.RLIMIT_NPROC)
    resource.setrlimit(resource.RLIMIT_NPROC, (0, limits[1]))
    try:
        with pytest.raises(ReleaseRefusal) as unavailable:
            check_tag(release, "v" + version, "refs/tags/v" + version)
    finally:
        resource.setrlimit(resource.RLIMIT_NPROC, limits)
    assert (unavailable.value.code, unavailable.value.exit_code) == ("git_unavailable", 3)


def _dist(directory: Path, names: list[str]) -> Path:
    directory.mkdir(parents=True)
    for name in names:
        (directory / name).write_bytes(name.encode())
    return directory


def test_manifest_records_exactly_the_two_release_files(release: Path, tmp_path: Path) -> None:
    """Write the manifest for exactly the sdist and wheel, then verify a faithful copy."""
    names = expected_files(check_version(release))
    dist = _dist(tmp_path / "dist", names)
    manifest = tmp_path / "manifest/SHA256SUMS"
    lines = write_manifest(release, dist, manifest)
    assert [line.split("  ")[1] for line in lines] == names
    copy = tmp_path / "copy"
    shutil.copytree(dist, copy)
    assert verify_manifest(copy, manifest) == names
    with pytest.raises(ReleaseRefusal) as exists:
        write_manifest(release, dist, manifest)
    assert exists.value.code == "manifest_output_unavailable"
    extra = _dist(tmp_path / "extra", [*names, ".gitignore"])
    with pytest.raises(ReleaseRefusal) as files:
        write_manifest(release, extra, tmp_path / "other/SHA256SUMS")
    assert files.value.code == "distribution_files_not_selected"


def test_verify_refuses_changed_missing_extra_and_malformed(release: Path, tmp_path: Path) -> None:
    """Refuse a changed, missing or extra file, a malformed manifest and unavailable inputs."""
    names = expected_files(check_version(release))
    dist = _dist(tmp_path / "dist", names)
    manifest = tmp_path / "manifest/SHA256SUMS"
    write_manifest(release, dist, manifest)
    (dist / names[0]).write_bytes(b"changed")
    with pytest.raises(ReleaseRefusal) as changed:
        verify_manifest(dist, manifest)
    assert changed.value.code == "distribution_differs_from_manifest"
    for label, present in (("missing", names[1:]), ("extra", [*names, "extra.txt"])):
        with pytest.raises(ReleaseRefusal) as population:
            verify_manifest(_dist(tmp_path / label, present), manifest)
        assert population.value.code == "distribution_differs_from_manifest"
    for text in ("not a manifest\n", manifest.read_text() * 2):
        bad = tmp_path / "bad"
        bad.write_text(text)
        with pytest.raises(ReleaseRefusal) as malformed:
            verify_manifest(dist, bad)
        assert malformed.value.code == "manifest_malformed"
    with pytest.raises(ReleaseRefusal) as no_manifest:
        verify_manifest(dist, tmp_path / "absent")
    assert no_manifest.value.code == "manifest_unavailable"
    with pytest.raises(ReleaseRefusal) as no_dist:
        verify_manifest(tmp_path / "absent", manifest)
    assert no_dist.value.code == "distribution_unavailable"
    (dist / "nested").mkdir()
    with pytest.raises(ReleaseRefusal) as entry:
        verify_manifest(dist, manifest)
    assert entry.value.code == "distribution_entry_not_file"


def test_two_builds_must_be_identical(tmp_path: Path) -> None:
    """Admit identical builds and refuse builds that differ in any byte."""
    names = expected_files("1.0.0")
    first = _dist(tmp_path / "a", names)
    second = _dist(tmp_path / "b", names)
    assert compare_builds(first, second) == names
    (second / names[0]).write_bytes(b"other")
    with pytest.raises(ReleaseRefusal) as differ:
        compare_builds(first, second)
    assert differ.value.code == "builds_not_identical"


@pytest.mark.parametrize(
    "names",
    [
        [],
        expected_files("1.0.0")[:1],
        expected_files("1.0.0")[1:],
        [expected_files("1.0.0")[0], expected_files("2.0.0")[1]],
        [*expected_files("1.0.0"), "other.txt"],
        expected_files(""),
    ],
    ids=["nothing", "wheel", "archive", "two-versions", "one-more", "no-version"],
)
def test_anything_but_one_whole_release_is_refused(tmp_path: Path, names: list[str]) -> None:
    """Refuse a population that agrees with its manifest and with a second build, but is no release."""
    directory = _dist(tmp_path / "dist", names)
    manifest = tmp_path / "SHA256SUMS"
    manifest.write_text(
        "".join(f"{hashlib.sha256(name.encode()).hexdigest()}  {name}\n" for name in names)
    )
    with pytest.raises(ReleaseRefusal) as verified:
        verify_manifest(directory, manifest)
    with pytest.raises(ReleaseRefusal) as compared:
        compare_builds(directory, directory)
    assert {verified.value.code, compared.value.code} == {"distribution_files_not_selected"}


def test_a_surface_below_a_linked_folder_is_refused(release: Path) -> None:
    """Refuse the package folder of another tree although the file itself is no link."""
    (release / "src").rename(release.parent / "elsewhere")
    (release / "src").symlink_to(release.parent / "elsewhere")
    with pytest.raises(ReleaseRefusal) as refused:
        check_version(release)
    assert (refused.value.path, refused.value.code) == (SURFACES[1], "input_link_refused")


def test_a_dispatched_tag_is_never_run_by_the_shell() -> None:
    """Hand the whole text of a dispatched tag to the check, whatever a shell would make of it."""
    environment = {name: value for name, value in os.environ.items() if name != "MAKEFLAGS"}
    result = subprocess.run(
        ["make", "release-tag"],
        cwd=ROOT,
        env={**environment, "RELEASE_TAG": 'v0" || true #', "RELEASE_REF": "refs/heads/none"},
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode != 0
    assert '"code": "version_mismatch"' in result.stdout, result.stdout + result.stderr


def test_cli_reports_every_command(release: Path, tmp_path: Path) -> None:
    """Run every command, a refusal, invalid invocations and a closed output stream."""

    def run(*arguments: str) -> tuple[int, str]:
        stream = io.StringIO()
        return main(list(arguments), output=stream), stream.getvalue()

    version = check_version(release)
    code, text = run("version", "--root", str(release), "--tag", f"v{version}")
    assert code == 0 and json.loads(text)["version"] == version
    code, text = run("version", "--root", str(release), "--tag", "v0.0.0")
    assert code == 2 and json.loads(text)["status"] == "refused"
    names = expected_files(version)
    dist = _dist(tmp_path / "dist", names)
    manifest = tmp_path / "manifest/SHA256SUMS"
    out = ("--dist", str(dist), "--output", str(manifest))
    assert run("manifest", "--root", str(release), *out)[0] == 0
    assert run("verify", "--dist", str(dist), "--manifest", str(manifest))[0] == 0
    assert run("compare", "--first", str(dist), "--second", str(dist))[0] == 0
    code, text = run("fresh", "--directory", str(tmp_path / "release"))
    assert code == 0 and json.loads(text)["reasons"] == []
    assert run("fresh", "--directory", str(dist))[0] == 2
    assert run("shift-mtimes", "--directory", str(dist))[0] == 0
    assert run("source-date-epoch") == (0, f"{SOURCE_DATE_EPOCH}\n")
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
        timeout=300,
        check=False,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["status"] == "pass"


def test_digests_refuse_a_linked_directory_a_linked_entry_and_unreadable_entries(
    tmp_path: Path,
) -> None:
    """Hash only regular files of a real directory, streaming each file."""
    dist = _dist(tmp_path / "dist", ["a.whl"])
    linked = tmp_path / "linked"
    linked.symlink_to(dist)
    with pytest.raises(ReleaseRefusal) as directory:
        compare_builds(linked, dist)
    assert directory.value.code == "distribution_link_refused"
    (dist / "b.whl").symlink_to(dist / "a.whl")
    with pytest.raises(ReleaseRefusal) as entry:
        compare_builds(dist, dist)
    assert entry.value.code == "distribution_entry_not_file"
    (dist / "b.whl").unlink()
    (dist / "a.whl").chmod(0)
    with pytest.raises(ReleaseRefusal) as unreadable:
        compare_builds(dist, dist)
    assert (unreadable.value.code, unreadable.value.exit_code) == ("distribution_unavailable", 3)


def test_the_manifest_is_read_bounded_and_never_through_a_link(
    release: Path, tmp_path: Path
) -> None:
    """Refuse a linked, oversized or undecodable manifest."""
    names = expected_files(check_version(release))
    dist = _dist(tmp_path / "dist", names)
    manifest = tmp_path / "manifest/SHA256SUMS"
    write_manifest(release, dist, manifest)
    linked = tmp_path / "linked-SHA256SUMS"
    linked.symlink_to(manifest)
    with pytest.raises(ReleaseRefusal) as link:
        verify_manifest(dist, linked)
    assert link.value.code == "input_link_refused"
    large = tmp_path / "large"
    large.write_bytes(b"0" * 1_048_577)
    with pytest.raises(ReleaseRefusal) as excess:
        verify_manifest(dist, large)
    assert excess.value.code == "input_limit_exceeded"
    undecodable = tmp_path / "undecodable"
    undecodable.write_bytes(b"\xff")
    with pytest.raises(ReleaseRefusal) as encoding:
        verify_manifest(dist, undecodable)
    assert (encoding.value.code, encoding.value.exit_code) == ("manifest_unavailable", 3)


def test_the_release_directory_must_be_fresh(tmp_path: Path) -> None:
    """Admit an absent release directory and refuse an existing or linked one."""
    assert require_fresh(tmp_path / "release") == str(tmp_path / "release")
    existing = tmp_path / "existing"
    existing.mkdir()
    linked = tmp_path / "dangling"
    linked.symlink_to(tmp_path / "absent")
    for directory in (existing, linked):
        with pytest.raises(ReleaseRefusal) as refused:
            require_fresh(directory)
        assert refused.value.code == "release_directory_not_fresh"


def test_the_second_export_has_every_file_time_moved(tmp_path: Path) -> None:
    """Move every file time of a real export and refuse an empty, absent or linked one."""
    export = tmp_path / "export"
    (export / "src").mkdir(parents=True)
    (export / "src/a.py").write_text("a")
    (export / "b.txt").write_text("b")
    before = (export / "b.txt").stat().st_mtime_ns
    assert shift_export_mtimes(export) == 2
    assert (export / "b.txt").stat().st_mtime_ns > before
    (tmp_path / "empty").mkdir()
    with pytest.raises(ReleaseRefusal) as empty:
        shift_export_mtimes(tmp_path / "empty")
    assert empty.value.code == "export_empty"
    linked = tmp_path / "linked"
    linked.symlink_to(export)
    for directory in (tmp_path / "absent", linked):
        with pytest.raises(ReleaseRefusal) as unavailable:
            shift_export_mtimes(directory)
        assert (unavailable.value.code, unavailable.value.exit_code) == ("export_unavailable", 3)


def test_preflight_refuses_a_version_split(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the release-version check through the preflight boundary on a split checkout."""
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(ROOT / environment_executable("python"))
    monkeypatch.delenv(SETTING, raising=False)  # this checkout has its own default environment
    (tmp_path / "tools").mkdir()
    for name in (
        "release_check.py",
        "repository_policy.py",
        "command_runner.py",
        "process_exit.py",
        "repro_build.py",
        "wheel_boundary.py",
        "project_environment.py",
        "check_repository_metadata.py",
        "codemeta.py",
        "runtime_dependencies.py",
    ):
        shutil.copyfile(ROOT / "tools" / name, tmp_path / "tools" / name)
    for name in SURFACES:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, tmp_path / name)
    assert run_check(tmp_path, "release-version").status == "pass"
    zenodo = tmp_path / ".zenodo.json"
    zenodo.write_text(zenodo.read_text().replace('"version": "', '"version": "9'))
    result = run_check(tmp_path, "release-version")
    assert (result.status, result.exit_code, result.code) == ("refused", 2, "check_failed")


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


@pytest.mark.parametrize(
    "text",
    [
        '{"version": "0.0.1", "version": "0.0.1"}',
        '{"version": "0.0.1", "size": NaN}',
        "[" * 100_000 + "]" * 100_000,
    ],
)
def test_the_codemeta_document_is_read_strictly(release: Path, text: str) -> None:
    """Refuse duplicate members, non-finite numbers and unbounded nesting in codemeta.json."""
    (release / "codemeta.json").write_text(text)
    with pytest.raises(ReleaseRefusal) as refused:
        declared_versions(release)
    assert (refused.value.path, refused.value.code) == ("codemeta.json", "codemeta_not_json")


def test_the_called_release_build_is_the_checked_out_one(release: Path) -> None:
    """Admit the pin of the present file, and refuse one that a later change left behind."""
    build = release / ".github/workflows/release-build.yml"
    build.parent.mkdir(parents=True)
    build.write_text("name: one\n", encoding="utf-8")
    pin = _committed(release)
    call = f"    uses: anulum/probantia-registry/.github/workflows/release-build.yml@{pin}\n"
    publish = release / ".github/workflows/publish.yml"
    publish.write_text(call, encoding="utf-8")
    _git(release, "add", "-A")
    _git(release, "commit", "-q", "-m", "call")
    assert check_pin(release) == pin
    build.write_text("name: two\n", encoding="utf-8")
    _git(release, "commit", "-q", "-a", "-m", "change")
    stream = io.StringIO()
    assert main(["pin", "--root", str(release)], output=stream) == 2
    assert "release_build_pin_outdated" in stream.getvalue()
    for text, code, exit_code in (
        (call.replace(pin, "main"), "release_build_not_pinned", 2),
        (call * 2, "release_build_not_pinned", 2),
        (call.replace(pin, "0" * 40), "release_build_unavailable", 3),
        (f"    uses: 'other'\n    # {call.strip()}\n", "release_build_not_pinned", 2),
    ):
        publish.write_text(text, encoding="utf-8")
        with pytest.raises(ReleaseRefusal) as refused:
            check_pin(release)
        assert (refused.value.code, refused.value.exit_code) == (code, exit_code)


def test_the_pin_command_reports_the_commit(release: Path) -> None:
    """Report the pinned commit of a checkout whose pin is current."""
    build = release / ".github/workflows/release-build.yml"
    build.parent.mkdir(parents=True)
    build.write_text("name: one\n", encoding="utf-8")
    pin = _committed(release)
    call = f"    uses: anulum/probantia-registry/.github/workflows/release-build.yml@{pin}\n"
    (release / ".github/workflows/publish.yml").write_text(call, encoding="utf-8")
    stream = io.StringIO()
    assert main(["pin", "--root", str(release)], output=stream) == 0
    assert pin in stream.getvalue()
