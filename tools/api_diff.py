# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — public API diff against the newest release
"""Compare the public API with the newest release and refuse a breaking change the version hides.

The newest ``vX.Y.Z`` tag's ``src`` tree is read with git and unpacked into a temporary
directory; both trees are analysed statically with griffe, so no released code is imported or
run. A breaking change passes only when the declared version raises the minor version (0.x)
or the major version (1.0 and later) against that release. A release without a ``src`` tree
has no package and therefore no public API; the report then says that nothing was compared.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO, TextIO, cast

import griffe

from command_runner import ChildUnavailableError, run_child
from process_exit import run_main
from release_check import GIT, PACKAGE, VERSION, ReleaseRefusal, check_version

MAX_ARCHIVE_BYTES = 16_777_216
MAX_MEMBERS = 512
TIMEOUT_SECONDS = 300.0


@dataclass(frozen=True)
class ApiIssue:
    """Describe one failure of the API diff with fixed text.

    Parameters
    ----------
    path : str
        Fixed input name the reason belongs to.
    code : str
        Authored diagnostic identifier.
    exit_code : int
        Refusal (2), unavailable input (3) or invalid invocation (4).
    """

    path: str
    code: str
    exit_code: int = 2


@dataclass(frozen=True)
class ApiReport:
    """Report the comparison of the public API with the newest release.

    Parameters
    ----------
    reasons : tuple of ApiIssue
        Every failure found.
    release : str or None
        The newest release version compared against.
    version : str or None
        The version the checkout declares.
    breakages : tuple of tuple of str and str
        Each breaking change as its griffe kind name and the dotted path of the object.
    compared : bool
        Whether both trees were compared; False as well when the release has no package.
    """

    reasons: tuple[ApiIssue, ...]
    release: str | None = None
    version: str | None = None
    breakages: tuple[tuple[str, str], ...] = ()
    compared: bool = False

    @property
    def exit_code(self) -> int:
        """Return invocation, availability, refusal, then success precedence."""
        return max((issue.exit_code for issue in self.reasons), default=0)

    def as_dict(self) -> dict[str, object]:
        """Return a deterministic report of the comparison."""
        return {
            "gate": "api_diff",
            "scope": "public_api_against_newest_release",
            "status": {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[self.exit_code],
            "release": self.release,
            "version": self.version,
            "compared": self.compared,
            "breakages": [{"kind": kind, "object": path} for kind, path in self.breakages],
            "reasons": [{"path": issue.path, "code": issue.code} for issue in self.reasons],
        }


def _numbers(version: str) -> tuple[int, int, int]:
    major, minor, patch = (int(part) for part in version.split("."))
    return major, minor, patch


def announced(release: str, version: str) -> bool:
    """Return whether a version announces a breaking change against a release.

    Parameters
    ----------
    release : str
        The released version, ``X.Y.Z``.
    version : str
        The declared version, ``X.Y.Z``.

    Returns
    -------
    bool
        For a 0.x release, a higher major or minor version; from 1.0, a higher major version.
    """
    old, new = _numbers(release), _numbers(version)
    if old[0] == 0:
        return new[:2] > old[:2]
    return new[0] > old[0]


def newest_release(root: Path) -> str | ApiIssue:
    """Return the newest release version among the checkout's ``vX.Y.Z`` tags.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout with its tags.

    Returns
    -------
    str or ApiIssue
        The version without its ``v``; or why no release can be compared against.
    """
    try:
        status, output = run_child([GIT, "tag", "--list", "v*"], cwd=root, timeout=TIMEOUT_SECONDS)
    except ChildUnavailableError:
        return ApiIssue("git", "git_unavailable", 3)
    if status != 0:
        return ApiIssue("git", "release_tags_unavailable", 3)
    versions = [
        _numbers(line[1:])
        for line in output.decode("utf-8", "replace").splitlines()
        if line.startswith("v") and VERSION.fullmatch(line[1:])
    ]
    if not versions:
        return ApiIssue("git", "release_tag_unavailable", 3)
    return "{}.{}.{}".format(*max(versions))


def release_has_package(root: Path, release: str) -> bool | ApiIssue:
    """Return whether the tree of a release tag holds ``src``, the package that can be compared.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout with the tag.
    release : str
        The release version; its tag is ``v`` followed by it.

    Returns
    -------
    bool or ApiIssue
        False for a release of the repository's sources from before its first package; or why
        the tag cannot be read.
    """
    try:
        status, output = run_child(
            [GIT, "ls-tree", "-d", "--name-only", "v" + release, "src"],
            cwd=root,
            timeout=TIMEOUT_SECONDS,
        )
    except ChildUnavailableError:
        return ApiIssue("git", "git_unavailable", 3)
    if status != 0:
        return ApiIssue("git", "release_source_unavailable", 3)
    return output == b"src\n"


def unpack_release_source(root: Path, release: str, destination: Path) -> ApiIssue | None:
    """Write the ``src`` tree of a release tag beneath a destination directory.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout with the tag.
    release : str
        The release version; its tag is ``v`` followed by it.
    destination : pathlib.Path
        An empty directory that receives ``src``.

    Returns
    -------
    ApiIssue or None
        None when every member is a directory or regular file below ``src``; otherwise the
        refusal, and nothing outside the destination is written.
    """
    try:
        status, data = run_child(
            [GIT, "archive", "--format=tar", "v" + release, "src"],
            cwd=root,
            timeout=TIMEOUT_SECONDS,
        )
    except ChildUnavailableError:
        return ApiIssue("git", "git_unavailable", 3)
    if status != 0:
        return ApiIssue("git", "release_source_unavailable", 3)
    return write_source_archive(data, destination)


def write_source_archive(data: bytes, destination: Path) -> ApiIssue | None:
    """Write the directories and regular files of a ``src`` archive beneath a directory.

    Parameters
    ----------
    data : bytes
        The received tar archive.
    destination : pathlib.Path
        An existing directory that receives ``src``.

    Returns
    -------
    ApiIssue or None
        None when every member is a directory or regular file below ``src``; otherwise the
        refusal of an oversized or malformed archive or of a member that is a link, is absolute
        or leaves ``src``. Nothing outside the destination is written.
    """
    if len(data) > MAX_ARCHIVE_BYTES:
        return ApiIssue("git", "release_source_too_large")
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
            members = archive.getmembers()
            if len(members) > MAX_MEMBERS:
                return ApiIssue("git", "release_source_too_large")
            for member in members:
                parts = PurePosixPath(member.name).parts
                if member.name.startswith("/") or ".." in parts or parts[:1] != ("src",):
                    return ApiIssue("git", "release_source_member_refused")
                target = destination.joinpath(*parts)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(cast(BinaryIO, archive.extractfile(member)).read())
                else:
                    return ApiIssue("git", "release_source_member_refused")
    except tarfile.TarError:
        return ApiIssue("git", "release_source_not_tar")
    return None


def _load(search: Path, name: str) -> griffe.Object | griffe.Alias | ApiIssue:
    try:
        return griffe.load(
            PACKAGE,
            search_paths=[str(search)],
            try_relative_path=False,
            allow_inspection=False,
            store_source=False,
        )
    except (ImportError, OSError, SyntaxError, ValueError, griffe.GriffeError):
        return ApiIssue(name, "package_not_loadable", 3)


def api_diff(root: Path) -> ApiReport:
    """Compare the checkout's public API with the newest release.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout with its release tags.

    Returns
    -------
    ApiReport
        The release, the declared version, every breaking change, and a refusal when a
        breaking change is not announced by the version.
    """
    try:
        str(root).encode("utf-8")
        if "\0" in str(root):
            raise ValueError("invalid root")
    except ValueError:
        return ApiReport((ApiIssue("invocation", "invalid_root", 4),))
    try:
        version = check_version(root)
    except ReleaseRefusal as refusal:
        return ApiReport((ApiIssue(refusal.path, refusal.code, refusal.exit_code),))
    release = newest_release(root)
    if isinstance(release, ApiIssue):
        return ApiReport((release,), version=version)
    packaged = release_has_package(root, release)
    if isinstance(packaged, ApiIssue):
        return ApiReport((packaged,), release, version)
    if not packaged:
        return ApiReport((), release, version)
    with tempfile.TemporaryDirectory(prefix="api-diff-") as folder:
        issue = unpack_release_source(root, release, Path(folder))
        if issue is not None:
            return ApiReport((issue,), release, version)
        old = _load(Path(folder) / "src", "release")
        new = _load(root / "src", "src")
        if isinstance(old, ApiIssue) or isinstance(new, ApiIssue):
            failures = tuple(x for x in (old, new) if isinstance(x, ApiIssue))
            return ApiReport(failures, release, version)
        breakages = tuple(
            sorted(
                {(item.kind.name, item.obj.path) for item in griffe.find_breaking_changes(old, new)}
            )
        )
    reasons: tuple[ApiIssue, ...] = ()
    if breakages and not announced(release, version):
        reasons = (ApiIssue("src", "breaking_change_not_announced"),)
    return ApiReport(reasons, release, version, breakages, compared=True)


def main(argv: list[str] | None = None, *, stdout: TextIO | None = None) -> int:
    """Run the API diff with a bounded JSON or one-line report.

    Parameters
    ----------
    argv : list of str or None
        Explicit command arguments; None reads process arguments.
    stdout : typing.TextIO or None
        Caller report stream; None uses the process standard output.

    Returns
    -------
    int
        Zero when no breaking change is hidden; 2 for a refusal, 3 for an unavailable input,
        4 for an invalid invocation.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 4
    report = api_diff(args.root.absolute())
    document = report.as_dict()
    text = (
        json.dumps(document, indent=2, ensure_ascii=True)
        if args.json
        else "Public API against the newest release: " + str(document["status"])
    )
    try:
        output = sys.stdout if stdout is None else stdout
        output.write(text + "\n")
        output.flush()
    except (OSError, ValueError):
        return max(report.exit_code, 3)
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
