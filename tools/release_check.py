# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — release gates
"""Check that one release version is declared everywhere and that its artefacts are exactly the built ones.

A release is admitted only when ``repository-domain.json`` declares the ``release_or_deployment``
lifecycle. Its version must be equal in ``pyproject.toml``, the package ``__version__``, the first
released ``CHANGELOG.md`` section (dated with a real calendar date), ``CITATION.cff``,
``.zenodo.json`` and ``codemeta.json``, and in the tag when one is given. The tag must be annotated and name the
checked-out commit, the tracked files must be unchanged from that commit, and the commit must be an
ancestor of ``origin/main``. Inputs are read only as regular files inside an admitted root. The distribution is exactly one source archive
and one wheel named for the version; the manifest records their SHA-256, and a downloaded copy must
equal it file for file. Two independent builds must be byte-identical.
"""

from __future__ import annotations

import argparse
import datetime
import errno
import hashlib
import json
import os
import re
import stat
import sys
import tomllib
from pathlib import Path
from typing import NoReturn, TextIO

from command_runner import ChildUnavailableError, run_child
from process_exit import run_main
from repository_policy import admit_root, changelog_fragments, release_headings
from repro_build import MTIME_SHIFT_SECONDS, shift_mtimes
from wheel_boundary import SOURCE_DATE_EPOCH

PACKAGE = "probantia_registry"
RELEASE_LIFECYCLE = "release_or_deployment"
RELEASE_BUILD = ".github/workflows/release-build.yml"
PIN = re.compile(
    r"(?m)^ +uses: anulum/probantia-registry/\.github/workflows/release-build\.yml@([0-9a-f]{40})$"
)
MAX_INPUT_BYTES = 1_048_576
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
RELEASE_DATE = re.compile(r" - ([0-9]{4}-[0-9]{2}-[0-9]{2})")
GIT = "/usr/bin/git"
READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


class ReleaseRefusal(Exception):
    """Carry one controlled refusal with its located reason.

    Parameters
    ----------
    path : str
        Fixed input name the reason belongs to.
    code : str
        Authored diagnostic identifier.
    exit_code : int
        Refusal (2), unavailable input (3) or invalid invocation (4).
    """

    def __init__(self, path: str, code: str, exit_code: int = 2) -> None:
        super().__init__(path, code)
        self.path = path
        self.code = code
        self.exit_code = exit_code


def _admitted(root: Path) -> Path:
    admitted = admit_root(root)
    if not isinstance(admitted, Path):
        raise ReleaseRefusal(admitted.path, admitted.code, admitted.exit_code)
    return admitted


def read_input(path: Path, name: str, unavailable: str = "input_unavailable") -> bytes:
    """Read one bounded input as a regular file, never through a link.

    Parameters
    ----------
    path : pathlib.Path
        The input file.
    name : str
        Fixed input name for a refusal.
    unavailable : str
        The diagnostic for an input that cannot be read.

    Returns
    -------
    bytes
        At most ``MAX_INPUT_BYTES`` bytes.
    """
    try:
        descriptor = os.open(path, READ_FLAGS)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise ReleaseRefusal(name, "input_not_regular")
            with os.fdopen(descriptor, "rb") as stream:
                descriptor = -1
                data = stream.read(MAX_INPUT_BYTES + 1)
        finally:
            if descriptor >= 0:
                os.close(descriptor)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise ReleaseRefusal(name, "input_link_refused") from error
        raise ReleaseRefusal(name, unavailable, 3) from error
    if len(data) > MAX_INPUT_BYTES:
        raise ReleaseRefusal(name, "input_limit_exceeded")
    return data


def _text(root: Path, name: str) -> str:
    path = root / name
    if any(parent.is_symlink() for parent in path.parents):
        raise ReleaseRefusal(name, "input_link_refused")
    try:
        return read_input(path, name).decode("utf-8")
    except UnicodeDecodeError as error:
        raise ReleaseRefusal(name, "input_not_utf8") from error


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate member")
        result[key] = value
    return result


def _reject_constant(_value: str) -> NoReturn:
    raise ValueError("nonfinite JSON constant")


def declared_lifecycle(root: Path) -> str:
    """Read the lifecycle ``repository-domain.json`` declares.

    Parameters
    ----------
    root : pathlib.Path
        Admitted repository checkout.

    Returns
    -------
    str
        The declared lifecycle.
    """
    name = "repository-domain.json"
    try:
        document = json.loads(
            _text(root, name), object_pairs_hook=_unique, parse_constant=_reject_constant
        )
    except (ValueError, RecursionError) as error:
        raise ReleaseRefusal(name, "descriptor_not_json") from error
    lifecycle = document.get("lifecycle") if isinstance(document, dict) else None
    if not isinstance(lifecycle, str):
        raise ReleaseRefusal(name, "lifecycle_missing")
    return lifecycle


def _released_sections(text: str) -> list[tuple[str, str]]:
    """Return name and rest of every release section, or nothing when a heading has another form."""
    found = release_headings(text) or []
    return found[1:] if found and found[0][0] == "Unreleased" else found


def earlier_versions(root: Path, version: str) -> list[str]:
    """Return the released versions the changelog names below its newest one.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout.
    version : str
        The version :func:`check_version` returned, which is the changelog's newest.

    Returns
    -------
    list of str
        The earlier versions, newest first.
    """
    names = [name for name, _ in _released_sections(_text(_admitted(root), "CHANGELOG.md"))]
    return [name for name in names if name != version]


def _changelog_version(text: str) -> str | None:
    released = _released_sections(text)
    if not released:
        return None
    name, rest = released[0]
    dated = RELEASE_DATE.fullmatch(rest)
    if dated is None:
        return None
    try:
        datetime.date.fromisoformat(dated.group(1))
    except ValueError:
        return None
    return name


def declared_versions(root: Path) -> dict[str, str | None]:
    """Read the version every release surface declares.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout.

    Returns
    -------
    dict of str to str or None
        The version per surface; None where the surface declares none.
    """
    try:
        project = tomllib.loads(_text(root, "pyproject.toml")).get("project", {})
    except (tomllib.TOMLDecodeError, RecursionError) as error:
        raise ReleaseRefusal("pyproject.toml", "pyproject_not_toml") from error
    init = re.findall(r'(?m)^__version__ = "([^"]+)"$', _text(root, f"src/{PACKAGE}/__init__.py"))
    changelog = _changelog_version(_text(root, "CHANGELOG.md"))
    citation = re.findall(r"(?m)^version: (\S+)$", _text(root, "CITATION.cff"))
    try:
        zenodo = json.loads(
            _text(root, ".zenodo.json"), object_pairs_hook=_unique, parse_constant=_reject_constant
        )
    except (ValueError, RecursionError) as error:
        raise ReleaseRefusal(".zenodo.json", "zenodo_not_json") from error
    try:
        codemeta = json.loads(
            _text(root, "codemeta.json"), object_pairs_hook=_unique, parse_constant=_reject_constant
        )
    except (ValueError, RecursionError) as error:
        raise ReleaseRefusal("codemeta.json", "codemeta_not_json") from error
    version = project.get("version") if isinstance(project, dict) else None
    return {
        "pyproject.toml": version if isinstance(version, str) else None,
        f"src/{PACKAGE}/__init__.py": init[0] if len(init) == 1 else None,
        "CHANGELOG.md": changelog,
        "CITATION.cff": citation[0] if len(citation) == 1 else None,
        ".zenodo.json": zenodo.get("version") if isinstance(zenodo, dict) else None,
        "codemeta.json": codemeta.get("version") if isinstance(codemeta, dict) else None,
    }


def check_version(root: Path, tag: str | None = None) -> str:
    """Require one release version on every surface, and in the tag when given.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout; only a ``release_or_deployment`` lifecycle in its
        ``repository-domain.json`` admits a release.
    tag : str or None
        The release tag, ``v`` followed by the version.

    Returns
    -------
    str
        The agreed version.
    """
    root = _admitted(root)
    if declared_lifecycle(root) != RELEASE_LIFECYCLE:
        raise ReleaseRefusal("repository-domain.json", "release_not_admitted")
    versions = declared_versions(root)
    version = versions["pyproject.toml"]
    if version is None or not VERSION.fullmatch(version):
        raise ReleaseRefusal("pyproject.toml", "version_not_released_form")
    for name, value in versions.items():
        if value != version:
            raise ReleaseRefusal(name, "version_mismatch")
    if tag is not None and tag != f"v{version}":
        raise ReleaseRefusal("tag", "version_mismatch")
    return version


def _git(root: Path, *arguments: str) -> tuple[int, str]:
    try:
        code, output = run_child([GIT, *arguments], cwd=root, timeout=300)
    except ChildUnavailableError as error:
        raise ReleaseRefusal("git", "git_unavailable", 3) from error
    return code, output.decode("utf-8", "replace").strip()


def repository_query(root: Path, *arguments: str) -> str:
    """Return the answer of a git command that must succeed.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout.
    *arguments : str
        The git command and its arguments.

    Returns
    -------
    str
        The command's output without the surrounding white space.
    """
    code, answer = _git(root, *arguments)
    if code:
        raise ReleaseRefusal("git", "git_query_refused", 3)
    return answer


def check_pin(root: Path) -> str:
    """Require the called release build to be the checked-out one.

    The publication calls ``release-build.yml`` at one full commit id, so a change of the file alone
    has no effect on a release. Such a change needs the pin to follow it.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout with its history.

    Returns
    -------
    str
        The pinned commit.
    """
    root = _admitted(root)
    name = ".github/workflows/publish.yml"
    called = PIN.findall(_text(root, name))
    if len(called) != 1:
        raise ReleaseRefusal(name, "release_build_not_pinned")
    found = [
        _git(root, "rev-parse", "--verify", "--quiet", f"{revision}:{RELEASE_BUILD}")
        for revision in (called[0], "HEAD")
    ]
    if any(code for code, _ in found):
        raise ReleaseRefusal(RELEASE_BUILD, "release_build_unavailable", 3)
    if found[0] != found[1]:
        raise ReleaseRefusal(RELEASE_BUILD, "release_build_pin_outdated")
    return str(called[0])


def check_tag(root: Path, tag: str, ref: str) -> str:
    """Require the run's ref to be an annotated tag naming the unchanged checked-out commit on main.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout.
    tag : str
        The release tag.
    ref : str
        The ref the workflow runs on; a dispatched run must be started on the tag itself.

    Returns
    -------
    str
        The tagged commit.
    """
    root = _admitted(root)
    version = check_version(root, tag)
    if changelog_fragments(root):
        raise ReleaseRefusal("changelog.d", "fragments_not_compiled")
    if ref != f"refs/tags/{tag}":
        raise ReleaseRefusal("ref", "ref_not_the_tag")
    code, kind = _git(root, "cat-file", "-t", f"refs/tags/{tag}")
    if code != 0:
        raise ReleaseRefusal("tag", "tag_unavailable", 3)
    if kind != "tag":
        raise ReleaseRefusal("tag", "tag_not_annotated")
    code, tagged = _git(root, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}")
    if code != 0:
        raise ReleaseRefusal("tag", "tag_not_on_a_commit")
    code, head = _git(root, "rev-parse", "--verify", "HEAD")
    if code != 0:
        raise ReleaseRefusal("git", "head_unavailable", 3)
    if tagged != head:
        raise ReleaseRefusal("tag", "tag_not_checked_out")
    code, changes = _git(root, "status", "--porcelain", "--untracked-files=no")
    if code != 0:
        raise ReleaseRefusal("git", "status_unavailable", 3)
    if changes:
        raise ReleaseRefusal("tag", "working_tree_changed")
    code, _ = _git(root, "merge-base", "--is-ancestor", tagged, "refs/remotes/origin/main")
    # A clone without its whole history cannot tell a commit beside main from one below it.
    if code == 1 and _git(root, "rev-parse", "--is-shallow-repository")[1] != "true":
        raise ReleaseRefusal("tag", "tag_not_on_main")
    if code != 0:
        raise ReleaseRefusal("git", "main_unavailable", 3)
    return f"{version} {tagged}"


def expected_files(version: str) -> list[str]:
    """Return the two distribution file names a release of ``version`` consists of.

    Parameters
    ----------
    version : str
        The release version.

    Returns
    -------
    list of str
        The source archive and the pure-Python wheel names, sorted.
    """
    return sorted([f"{PACKAGE}-{version}.tar.gz", f"{PACKAGE}-{version}-py3-none-any.whl"])


def _release_files(digests: dict[str, str]) -> list[str]:
    """Return the names of a complete release: the archive and the wheel of one version, and nothing else."""
    archives = [name for name in digests if name.endswith(".tar.gz")]
    version = archives[0].removeprefix(f"{PACKAGE}-").removesuffix(".tar.gz") if archives else ""
    if not VERSION.fullmatch(version) or sorted(digests) != expected_files(version):
        raise ReleaseRefusal("dist", "distribution_files_not_selected")
    return sorted(digests)


def _digests(directory: Path) -> dict[str, str]:
    if directory.is_symlink():
        raise ReleaseRefusal("dist", "distribution_link_refused")
    try:
        entries = sorted(directory.iterdir())
    except OSError as error:
        raise ReleaseRefusal("dist", "distribution_unavailable", 3) from error
    digests: dict[str, str] = {}
    for path in entries:
        try:
            descriptor = os.open(path, READ_FLAGS)
            try:
                if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                    raise ReleaseRefusal("dist", "distribution_entry_not_file")
                with os.fdopen(descriptor, "rb") as stream:
                    descriptor = -1
                    digests[path.name] = hashlib.file_digest(stream, "sha256").hexdigest()
            finally:
                if descriptor >= 0:
                    os.close(descriptor)
        except OSError as error:
            if error.errno == errno.ELOOP:
                raise ReleaseRefusal("dist", "distribution_entry_not_file") from error
            raise ReleaseRefusal("dist", "distribution_unavailable", 3) from error
    return digests


def write_manifest(root: Path, dist: Path, output: Path) -> list[str]:
    """Write ``SHA256SUMS`` for exactly the two release files of the agreed version.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout.
    dist : pathlib.Path
        Directory holding the built distribution.
    output : pathlib.Path
        New manifest file.

    Returns
    -------
    list of str
        The manifest lines.
    """
    version = check_version(root)
    digests = _digests(dist)
    if sorted(digests) != expected_files(version):
        raise ReleaseRefusal("dist", "distribution_files_not_selected")
    lines = [f"{digests[name]}  {name}" for name in sorted(digests)]
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")
    except OSError as error:
        raise ReleaseRefusal("manifest", "manifest_output_unavailable", 3) from error
    return lines


def read_manifest(manifest: Path) -> dict[str, str]:
    """Read a ``SHA256SUMS`` manifest: one SHA-256 and one file name per line, each name once.

    Parameters
    ----------
    manifest : pathlib.Path
        The build job's ``SHA256SUMS``.

    Returns
    -------
    dict of str to str
        The recorded SHA-256 per file name.
    """
    try:
        text = read_input(manifest, "manifest", "manifest_unavailable").decode("utf-8")
    except UnicodeDecodeError as error:
        raise ReleaseRefusal("manifest", "manifest_unavailable", 3) from error
    recorded: dict[str, str] = {}
    for line in text.splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (\S+)", line)
        if match is None or match.group(2) in recorded:
            raise ReleaseRefusal("manifest", "manifest_malformed")
        recorded[match.group(2)] = match.group(1)
    return recorded


def verify_manifest(dist: Path, manifest: Path) -> list[str]:
    """Require the distribution to equal its manifest, file for file and digest for digest.

    Parameters
    ----------
    dist : pathlib.Path
        Directory holding the downloaded distribution.
    manifest : pathlib.Path
        The build job's ``SHA256SUMS``.

    Returns
    -------
    list of str
        The verified file names.
    """
    recorded = read_manifest(manifest)
    if _digests(dist) != recorded:
        raise ReleaseRefusal("dist", "distribution_differs_from_manifest")
    return _release_files(recorded)


def compare_builds(first: Path, second: Path) -> list[str]:
    """Require two independent builds to be byte-identical.

    Parameters
    ----------
    first, second : pathlib.Path
        The two build output directories.

    Returns
    -------
    list of str
        The identical file names.
    """
    one, two = _digests(first), _digests(second)
    if one != two:
        raise ReleaseRefusal("dist", "builds_not_identical")
    return _release_files(one)


class _Arguments(argparse.Namespace):
    command: str
    root: str
    tag: str | None
    ref: str
    dist: str
    output: str
    manifest: str
    first: str
    second: str
    directory: str


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in (
        "version",
        "tag",
        "pin",
        "manifest",
        "verify",
        "compare",
        "shift-mtimes",
        "fresh",
        "source-date-epoch",
    ):
        command = commands.add_parser(name, exit_on_error=False)
        command.add_argument("--root", default=".")
        if name == "version":
            command.add_argument("--tag", default=None)
        if name == "tag":
            command.add_argument("--tag", required=True)
            command.add_argument("--ref", required=True)
        if name in {"manifest", "verify"}:
            command.add_argument("--dist", required=True)
        if name == "manifest":
            command.add_argument("--output", required=True)
        if name == "verify":
            command.add_argument("--manifest", required=True)
        if name == "compare":
            command.add_argument("--first", required=True)
            command.add_argument("--second", required=True)
        if name in {"shift-mtimes", "fresh"}:
            command.add_argument("--directory", required=True)
    return parser


def require_fresh(directory: Path) -> str:
    """Require the release directory not to exist yet, so no earlier build can mix into this one.

    Parameters
    ----------
    directory : pathlib.Path
        The release build directory.

    Returns
    -------
    str
        The directory, which ``make dist`` then creates.
    """
    if directory.is_symlink() or directory.exists():
        raise ReleaseRefusal("release_directory", "release_directory_not_fresh")
    return str(directory)


def shift_export_mtimes(directory: Path) -> int:
    """Move every file time of the second source export, so the build cannot depend on file times.

    Parameters
    ----------
    directory : pathlib.Path
        The second export of the Git index; a link is refused.

    Returns
    -------
    int
        The number of files whose time was moved.
    """
    if directory.is_symlink() or not directory.is_dir():
        raise ReleaseRefusal("export", "export_unavailable", 3)
    count = shift_mtimes(directory, MTIME_SHIFT_SECONDS)
    if count == 0:
        raise ReleaseRefusal("export", "export_empty")
    return count


def _run(args: _Arguments) -> dict[str, object]:
    root = Path(args.root)
    if args.command == "version":
        return {"version": check_version(root, args.tag)}
    if args.command == "tag":
        version, commit = check_tag(root, str(args.tag), args.ref).split()
        return {"version": version, "commit": commit}
    if args.command == "pin":
        return {"commit": check_pin(root)}
    if args.command == "manifest":
        return {"files": write_manifest(root, Path(args.dist), Path(args.output))}
    if args.command == "verify":
        return {"files": verify_manifest(Path(args.dist), Path(args.manifest))}
    if args.command == "compare":
        return {"files": compare_builds(Path(args.first), Path(args.second))}
    if args.command == "shift-mtimes":
        return {"shifted": shift_export_mtimes(Path(args.directory))}
    if args.command == "fresh":
        return {"directory": require_fresh(Path(args.directory))}
    return {"source_date_epoch": SOURCE_DATE_EPOCH}


def main(argv: list[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run one release check and write its scoped JSON report.

    Parameters
    ----------
    argv : list of str or None
        Command arguments, or the current process arguments.
    output : text stream or None
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        Zero on success, 2 for refusal, 3 for unavailable input or output and 4 for invalid
        invocation. Help is informational. ``source-date-epoch`` prints the bare integer, the one
        value make and the reproducibility check share.
    """
    document: dict[str, object]
    try:
        args, unknown = _parser().parse_known_args(argv, namespace=_Arguments())
    except argparse.ArgumentError:
        unknown = ["invalid_arguments"]
    if unknown:
        document = {"gate": "release_check", "status": "invalid", "reasons": ["invalid_arguments"]}
        code = 4
    else:
        try:
            result = _run(args)
        except ReleaseRefusal as refusal:
            code = refusal.exit_code
            document = {
                "gate": "release_check",
                "command": args.command,
                "status": {2: "refused", 3: "unavailable", 4: "invalid"}[code],
                "reasons": [{"path": refusal.path, "code": refusal.code}],
            }
        else:
            code = 0
            document = {
                "gate": "release_check",
                "command": args.command,
                "status": "pass",
                "reasons": [],
                **result,
            }
    text = json.dumps(document, sort_keys=True, indent=2) + "\n"
    if code == 0 and document.get("command") == "source-date-epoch":
        text = f"{SOURCE_DATE_EPOCH}\n"
    destination = sys.stdout if output is None else output
    try:
        destination.write(text)
        destination.flush()
    except (OSError, ValueError):
        return max(3, code)
    return code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
