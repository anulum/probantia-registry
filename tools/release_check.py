# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — release gates
"""Check that one release version is declared everywhere and that the release tag names it.

A release is admitted only when ``repository-domain.json`` declares the ``release_or_deployment``
lifecycle. The repository releases a source archive and no package, so its version must be equal in
the first released ``CHANGELOG.md`` section (dated with a real calendar date), ``CITATION.cff`` and
``.zenodo.json``, and in the tag when one is given. The tag must be annotated and name the
checked-out commit, the tracked files must be unchanged from that commit, and the commit must be an
ancestor of ``origin/main``. Inputs are read only as regular files inside an admitted root.
"""

from __future__ import annotations

import argparse
import datetime
import errno
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import NoReturn, TextIO

from command_runner import ChildUnavailableError, run_child
from repository_policy import admit_root

RELEASE_LIFECYCLE = "release_or_deployment"
MAX_INPUT_BYTES = 1_048_576
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
HEADING = re.compile(r"(?m)^## \[([^\]]*)\](.*)$")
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


def _text(root: Path, name: str) -> str:
    try:
        descriptor = os.open(root / name, READ_FLAGS)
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
        raise ReleaseRefusal(name, "input_unavailable", 3) from error
    if len(data) > MAX_INPUT_BYTES:
        raise ReleaseRefusal(name, "input_limit_exceeded")
    try:
        return data.decode("utf-8")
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


def _changelog_version(text: str) -> str | None:
    headings = HEADING.findall(text)
    released = headings[1:] if headings and headings[0][0] == "Unreleased" else headings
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
    return str(name)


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
    changelog = _changelog_version(_text(root, "CHANGELOG.md"))
    citation = re.findall(r"(?m)^version: (\S+)$", _text(root, "CITATION.cff"))
    try:
        zenodo = json.loads(
            _text(root, ".zenodo.json"), object_pairs_hook=_unique, parse_constant=_reject_constant
        )
    except (ValueError, RecursionError) as error:
        raise ReleaseRefusal(".zenodo.json", "zenodo_not_json") from error
    version = zenodo.get("version") if isinstance(zenodo, dict) else None
    return {
        "CITATION.cff": citation[0] if len(citation) == 1 else None,
        "CHANGELOG.md": changelog,
        ".zenodo.json": version if isinstance(version, str) else None,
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
        The agreed version, the one ``CITATION.cff`` declares.
    """
    root = _admitted(root)
    if declared_lifecycle(root) != RELEASE_LIFECYCLE:
        raise ReleaseRefusal("repository-domain.json", "release_not_admitted")
    versions = declared_versions(root)
    version = versions["CITATION.cff"]
    if version is None or not VERSION.fullmatch(version):
        raise ReleaseRefusal("CITATION.cff", "version_not_released_form")
    for name, value in versions.items():
        if value != version:
            raise ReleaseRefusal(name, "version_mismatch")
    if tag is not None and tag != f"v{version}":
        raise ReleaseRefusal("tag", "version_mismatch")
    return version


def _git(root: Path, *arguments: str) -> tuple[int, str]:
    try:
        code, output = run_child([GIT, *arguments], cwd=root, timeout=30)
    except ChildUnavailableError as error:
        raise ReleaseRefusal("git", "git_unavailable", 3) from error
    return code, output.decode("utf-8", "replace").strip()


def check_tag(root: Path, tag: str, ref: str) -> str:
    """Require the ref to be an annotated tag naming the unchanged checked-out commit on ``origin/main``.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout.
    tag : str
        The release tag.
    ref : str
        The ref the check runs on; it must be the tag itself.

    Returns
    -------
    str
        The version and the tagged commit, separated by a space.
    """
    root = _admitted(root)
    version = check_version(root, tag)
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
    if code != 0:
        raise ReleaseRefusal("tag", "tag_not_on_main")
    return f"{version} {tagged}"


class _Arguments(argparse.Namespace):
    command: str
    root: str
    tag: str | None
    ref: str


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    commands = parser.add_subparsers(dest="command", required=True)
    version = commands.add_parser("version", exit_on_error=False)
    version.add_argument("--root", default=".")
    version.add_argument("--tag", default=None)
    tag = commands.add_parser("tag", exit_on_error=False)
    tag.add_argument("--root", default=".")
    tag.add_argument("--tag", required=True)
    tag.add_argument("--ref", required=True)
    return parser


def _run(args: _Arguments) -> dict[str, object]:
    root = Path(args.root)
    if args.command == "version":
        return {"version": check_version(root, args.tag)}
    version, commit = check_tag(root, str(args.tag), args.ref).split()
    return {"version": version, "commit": commit}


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
        invocation. Help is informational.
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
    destination = sys.stdout if output is None else output
    try:
        destination.write(text)
        destination.flush()
    except (OSError, ValueError):
        return max(3, code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
