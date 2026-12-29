# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — packages that this one needs at run time
"""Read the packages that this one needs at run time, and the wheel that every check installs.

``pyproject.toml`` names each package with the range of versions that this one accepts.
``pylock.dev.toml`` pins one version of it with the address and the SHA-256 of its wheel. What this
package states about itself (``codemeta.json``, the SBOM, the metadata of its wheel) is held against
these two files.

One form of a dependency is described: the name as the index spells it, with its lowest version and,
if there is one, the first version that is too new (``name>=1.2,<2``), or with one version
(``name==1.2``). Everything else is refused, because those statements do not carry it: an optional
dependency, an extra, a marker, a direct address, another comparison and a version with letters. A
pinned package needs one wheel that runs on every platform.

The module uses the standard library alone, because the checks that import it also run with an
interpreter that has nothing installed.

The command prints one line for every pinned wheel, with its SHA-256, its file name and its address.
``make runtime-wheels`` downloads them by that list into ``.tool-cache/runtime-wheels``, and
:func:`locked_wheels` compares each file with its digest again before anything installs it.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from process_exit import run_main

PROJECT = "pyproject.toml"
LOCK = "pylock.dev.toml"
WHEELS = ".tool-cache/runtime-wheels"
_ADDRESS = re.compile(r"https://files\.pythonhosted\.org/packages/[0-9a-f/]+/[A-Za-z0-9_.-]+")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+)*")
#: The two forms; the metadata of a wheel may put the versions into parentheses, in either order.
_NAME = r"(?P<name>[a-z0-9]+(?:-[a-z0-9]+)*)"
_ONE = re.compile(rf"{_NAME}==(?P<only>{_VERSION.pattern})")
_RANGE = re.compile(
    rf"{_NAME}(?=.*>=(?P<lowest>{_VERSION.pattern})(?:,|$))"
    rf"(?:>={_VERSION.pattern}(?:,<(?P<after>{_VERSION.pattern}))?"
    rf"|<(?P<before>{_VERSION.pattern}),>={_VERSION.pattern})"
)


class DependencyRefusal(Exception):
    """Carry one refusal with the file that it is about.

    Parameters
    ----------
    path : str
        The name of the input.
    code : str
        Fixed diagnostic identifier.
    exit_code : int
        Refusal (2) or unavailable input (3).
    """

    def __init__(self, path: str, code: str, exit_code: int = 2) -> None:
        super().__init__(path, code, exit_code)
        self.path = path
        self.code = code
        self.exit_code = exit_code


def _numbers(version: str) -> tuple[int, ...]:
    """Return the numbers of a version without the zeros at its end, which do not distinguish it."""
    numbers = [int(part) for part in version.split(".")]
    while numbers and not numbers[-1]:
        numbers.pop()
    return tuple(numbers)


@dataclass(frozen=True)
class Dependency:
    """One package with the lowest version that this one accepts and the first that is too new."""

    name: str
    lowest: str
    before: str | None = None
    only: bool = False

    @property
    def versions(self) -> str:
        """The accepted versions in one spelling."""
        if self.only:
            return f"=={self.lowest}"
        return f">={self.lowest}" + (f",<{self.before}" if self.before else "")

    def accepts(self, version: str) -> bool:
        """Tell whether a version is one of the accepted ones.

        Parameters
        ----------
        version : str
            Numbers with dots; another text is never accepted.

        Returns
        -------
        bool
            True for a version inside the range.
        """
        if not _VERSION.fullmatch(version):
            return False
        numbers = _numbers(version)
        if self.only:
            return numbers == _numbers(self.lowest)
        above = self.before is not None and numbers >= _numbers(self.before)
        return numbers >= _numbers(self.lowest) and not above


@dataclass(frozen=True)
class LockedWheel:
    """The one wheel of a dependency that every check installs."""

    name: str
    version: str
    file: str
    address: str
    sha256: str


def requirement(text: str, path: str = PROJECT) -> Dependency:
    """Read one requirement in the only form that is described.

    Parameters
    ----------
    text : str
        A name with a range of versions, as in ``pyproject.toml`` or in the metadata of a wheel.
    path : str
        The file that a refusal names.

    Returns
    -------
    Dependency
        The name and the range.
    """
    plain = re.sub(r" ?\(([^()]*)\)", r"\1", text)
    if one := _ONE.fullmatch(plain):
        return Dependency(one["name"], one["only"], only=True)
    if found := _RANGE.fullmatch(plain):
        return Dependency(found["name"], found["lowest"], found["after"] or found["before"])
    raise DependencyRefusal(path, "runtime_dependencies_not_described")


def declared_dependencies(project: dict[str, object]) -> tuple[Dependency, ...]:
    """Return what a project table declares, in the order of the names.

    Parameters
    ----------
    project : dict
        The table ``project`` of ``pyproject.toml``.

    Returns
    -------
    tuple of Dependency
        Empty when the package needs no other one.
    """
    listed = project.get("dependencies", [])
    beside = project.get("optional-dependencies") or project.get("dynamic")
    if beside or not isinstance(listed, list) or not all(isinstance(one, str) for one in listed):
        raise DependencyRefusal(PROJECT, "runtime_dependencies_not_described")
    found = sorted(map(requirement, listed), key=lambda one: one.name)
    if len({one.name for one in found}) < len(found):
        raise DependencyRefusal(PROJECT, "runtime_dependency_repeated")
    return tuple(found)


def _locked(dependency: Dependency, packages: Sequence[object]) -> LockedWheel:
    """Return the pinned wheel of one dependency, which has to fit the declared range."""
    own = [one for one in packages if isinstance(one, dict) and one.get("name") == dependency.name]
    if len(own) != 1:
        raise DependencyRefusal(LOCK, "runtime_dependency_not_pinned_once")
    version, wheels = own[0].get("version"), own[0].get("wheels")
    if not isinstance(version, str) or not dependency.accepts(version):
        raise DependencyRefusal(LOCK, "pinned_version_outside_the_range")
    if not isinstance(wheels, list) or len(wheels) != 1:
        raise DependencyRefusal(LOCK, "pinned_wheel_not_selected")
    try:
        address, sha256 = wheels[0]["url"], wheels[0]["hashes"]["sha256"]
        matched = _ADDRESS.fullmatch(address), _SHA256.fullmatch(sha256)
    except (TypeError, KeyError) as error:
        raise DependencyRefusal(LOCK, "pinned_wheel_not_selected") from error
    file = f"{dependency.name.replace('-', '_')}-{version}-py3-none-any.whl"
    if None in matched or address.rpartition("/")[2] != file:
        raise DependencyRefusal(LOCK, "pinned_wheel_not_selected")
    return LockedWheel(dependency.name, version, file, address, sha256)


def _read(root: Path, name: str) -> dict[str, object]:
    try:
        return tomllib.loads((root / name).read_bytes().decode("utf-8"))
    except OSError as error:
        raise DependencyRefusal(name, "input_unavailable", 3) from error
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError) as error:
        raise DependencyRefusal(name, "input_not_toml") from error


def read_locked(root: Path) -> tuple[LockedWheel, ...]:
    """Return the pinned wheel of every declared dependency, in the order of the names.

    Parameters
    ----------
    root : pathlib.Path
        The checkout with ``pyproject.toml`` and, when it declares a dependency,
        ``pylock.dev.toml``.

    Returns
    -------
    tuple of LockedWheel
        Empty when the package needs no other one.
    """
    project = _read(root, PROJECT).get("project")
    if not isinstance(project, dict):
        raise DependencyRefusal(PROJECT, "input_without_its_table")
    declared = declared_dependencies(project)
    if not declared:
        return ()
    packages = _read(root, LOCK).get("packages")
    if not isinstance(packages, list):
        raise DependencyRefusal(LOCK, "input_without_its_table")
    return tuple(_locked(one, packages) for one in declared)


def locked_wheels(root: Path) -> tuple[Path, ...]:
    """Return the downloaded wheels of the checkout after comparing each with its digest.

    Parameters
    ----------
    root : pathlib.Path
        The checkout, in which ``make runtime-wheels`` has put them.

    Returns
    -------
    tuple of pathlib.Path
        One file for every declared dependency.
    """
    found: list[Path] = []
    for wheel in read_locked(root):
        path = root / WHEELS / wheel.file
        try:
            sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as error:
            raise DependencyRefusal(wheel.file, "pinned_wheel_not_downloaded", 3) from error
        if sha256 != wheel.sha256:
            raise DependencyRefusal(wheel.file, "pinned_wheel_differs")
        found.append(path)
    return tuple(found)


class _Arguments(argparse.Namespace):
    root: str


def main(argv: Sequence[str] | None = None, *, output: TextIO | None = None) -> int:
    """Print the list of the pinned wheels.

    Parameters
    ----------
    argv : sequence of str or None
        Explicit arguments, or the process arguments.
    output : text stream or None
        Destination of the list, defaulting to standard output.

    Returns
    -------
    int
        Zero for a complete list, which is empty when the package needs no other one, 2 for a
        refusal, 3 for an unavailable input and 4 for an invalid invocation. A refusal goes to
        standard error, so that it is never read as a line of the list.
    """
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    parser.add_argument("--root", default=".")
    try:
        arguments, unknown = parser.parse_known_args(argv, namespace=_Arguments())
        if unknown:
            raise DependencyRefusal("invocation", "invalid_arguments", 4)
        wheels = read_locked(Path(arguments.root))
    except argparse.ArgumentError:
        print("invocation: invalid_arguments", file=sys.stderr)
        return 4
    except DependencyRefusal as refused:
        print(f"{refused.path}: {refused.code}", file=sys.stderr)
        return refused.exit_code
    destination = sys.stdout if output is None else output
    destination.write("".join(f"{one.sha256} {one.file} {one.address}\n" for one in wheels))
    return 0


if __name__ == "__main__":
    raise SystemExit(run_main(main))
