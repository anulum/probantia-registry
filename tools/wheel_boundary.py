# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — installed-artefact boundary
"""Build the wheel offline, install it outside the checkout and exercise what users install.

With ``--dist DIR`` the boundary checks the release artefacts instead: exactly one wheel and
one source archive. The wheel is installed and exercised as it is, and a second wheel is built
from the unpacked source archive and exercised the same way, so both published files are
proven to install and work. The build uses the hash-locked backend already installed in the tool environment, so nothing is
fetched. The wheel goes into a fresh environment in a temporary directory outside the
checkout, without an index. The packages that it needs at run time are installed beside it from
their pinned wheels, and nothing else may be missing. Every check then runs in an isolated child
interpreter whose working directory is outside the checkout and whose environment has no
``PYTHONPATH``, and it proves that the package was imported from the installed location.
"""

from __future__ import annotations

import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import os
import posixpath
import re
import sys
import tarfile
import tempfile
import tomllib
import zipfile
import zlib
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from check_repository_metadata import CAPABILITIES
from command_runner import ChildUnavailableError, run_child
from process_exit import run_main
from project_environment import environment_executable
from repository_policy import InventoryIssue, admit_root
from runtime_dependencies import (
    Dependency,
    DependencyRefusal,
    declared_dependencies,
    locked_wheels,
    requirement,
)

GATE = "wheel_boundary"
#: A fixed build date: 1980-01-01, the earliest ZIP timestamp, never the wall clock.
SOURCE_DATE_EPOCH = 315532800
CASES = "tools/wheel_boundary_cases.json"
MAX_REPORT_BYTES = 1_048_576
_PROBE = """
import importlib, importlib.metadata as md, json, sys, sysconfig
from pathlib import Path
spec = json.loads(sys.argv[1])
package = importlib.import_module(spec["import_name"])
purelib = Path(sysconfig.get_path("purelib")).resolve()
modules = {}
for name in spec["modules"]:
    module = importlib.import_module(name)
    modules[name] = {
        "all": sorted(getattr(module, "__all__", [])),
        "installed": Path(module.__file__).resolve().is_relative_to(purelib),
    }
scripts = sorted(e.name for e in md.distribution(spec["distribution"]).entry_points if e.group == "console_scripts")
print(json.dumps({
    "installed": Path(package.__file__).resolve().is_relative_to(purelib),
    "version": getattr(package, "__version__", None),
    "metadata_version": md.version(spec["distribution"]),
    "modules": modules,
    "scripts": scripts,
}, sort_keys=True))
"""


@dataclass(frozen=True)
class BoundaryIssue:
    """Locate one boundary refusal without echoing child output.

    Parameters
    ----------
    path : str
        The wheel member, case or step concerned.
    code : str
        Fixed diagnostic identifier.
    exit_code : int
        Refusal (2), unavailable tool or input (3) or invalid invocation (4).
    """

    path: str
    code: str
    exit_code: int = 2


@dataclass(frozen=True)
class Project:
    """The packaging facts selected by ``pyproject.toml``."""

    distribution: str
    import_name: str
    version: str
    requires_python: str
    license_expression: str
    scripts: tuple[str, ...]
    dependencies: tuple[Dependency, ...] = ()


def read_project(root: Path) -> Project | BoundaryIssue:
    """Read the packaging facts the wheel must reproduce.

    Parameters
    ----------
    root : pathlib.Path
        An admitted repository root.

    Returns
    -------
    Project or BoundaryIssue
        The selected facts, or a refusal when ``pyproject.toml`` lacks them.
    """
    try:
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        project = data["project"]
        distribution = str(project["name"])
        return Project(
            distribution=distribution,
            import_name=distribution.replace("-", "_"),
            version=str(project["version"]),
            requires_python=str(project["requires-python"]),
            license_expression=str(project["license"]),
            scripts=tuple(sorted(project.get("scripts", {}))),
            dependencies=declared_dependencies(project),
        )
    except DependencyRefusal as refused:
        return BoundaryIssue(refused.path, refused.code)
    except (OSError, ValueError, RecursionError, KeyError, TypeError):
        return BoundaryIssue("pyproject.toml", "project_metadata_unavailable", 3)


def outside_temporary(root: Path) -> Path | BoundaryIssue:
    """Return the temporary base, refusing one inside the checkout.

    Parameters
    ----------
    root : pathlib.Path
        The admitted checkout.

    Returns
    -------
    pathlib.Path or BoundaryIssue
        The resolved temporary base, or ``temporary_inside_checkout``.
    """
    base = Path(tempfile.gettempdir()).resolve()
    if base == root or base.is_relative_to(root):
        return BoundaryIssue("TMPDIR", "temporary_inside_checkout")
    return base


def build_wheel(root: Path, source: Path, output: Path, cache: Path) -> Path | BoundaryIssue:
    """Build one wheel from ``source`` offline with the hash-locked backend.

    Parameters
    ----------
    root : pathlib.Path
        The checkout; the tool environment holds the locked uv, interpreter and backend.
    source : pathlib.Path
        The project directory to build.
    output : pathlib.Path
        An empty directory for the wheel.
    cache : pathlib.Path
        A private uv cache directory.

    Returns
    -------
    pathlib.Path or BoundaryIssue
        The single built wheel, or a refusal.
    """
    command = [
        str(root / environment_executable("uv")),
        "build",
        "--wheel",
        "--offline",
        "--no-config",
        "--no-build-isolation",
        "--python",
        str(root / environment_executable("python")),
        "--out-dir",
        str(output),
        str(source),
    ]
    environment = _environment(cache)
    environment["SOURCE_DATE_EPOCH"] = str(SOURCE_DATE_EPOCH)
    try:
        returncode, _ = run_child(command, cwd=source, timeout=300, environment=environment)
    except ChildUnavailableError:
        return BoundaryIssue("build", "build_unavailable", 3)
    wheels = sorted(output.glob("*.whl"))
    if returncode != 0 or len(wheels) != 1:
        return BoundaryIssue("build", "wheel_build_failed")
    return wheels[0]


def _environment(cache: Path) -> dict[str, str]:
    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "VIRTUAL_ENV"}
        and not key.startswith("UV_")
    }
    environment["UV_CACHE_DIR"] = str(cache)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


#: What reading a damaged archive raises: a wrong checksum, stream, name, method or length, or an encrypted member.
_DAMAGED = (
    OSError,
    EOFError,
    RuntimeError,
    UnicodeDecodeError,
    tarfile.TarError,
    zipfile.BadZipFile,
    zlib.error,
)

#: The metadata fields that ask for something that no package index has, or offer an extra.
_UNDESCRIBED_FIELDS = frozenset({"provides-extra", "requires-external"})
_NEEDED = "requires-dist"


def _wheel_members(wheel: Path) -> list[tuple[str, bytes]] | None:
    """Return name and content of every member, checked against its checksum, or None for a damaged wheel."""
    try:
        with zipfile.ZipFile(wheel) as archive:
            return [(entry.filename, archive.read(entry)) for entry in archive.infolist()]
    except _DAMAGED:
        return None


def _record_issues(members: Mapping[str, bytes], record_name: str) -> list[BoundaryIssue]:
    issues: list[BoundaryIssue] = []
    try:
        rows = list(csv.reader(io.StringIO(members[record_name].decode("utf-8"))))
    except (UnicodeDecodeError, csv.Error):
        return [BoundaryIssue(record_name, "record_malformed")]
    listed = {row[0] for row in rows if row}
    if listed != set(members):
        issues.append(BoundaryIssue(record_name, "record_incomplete"))
    for row in rows:
        if len(row) != 3:
            issues.append(BoundaryIssue(record_name, "record_malformed"))
            continue
        name, digest, size = row
        if name == record_name:
            continue
        data = members.get(name, b"")
        expected = (
            "sha256="
            + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        )
        if digest != expected or size != str(len(data)):
            issues.append(BoundaryIssue(name, "record_digest_mismatch"))
    return issues


def _dependency_issues(
    fields: Sequence[tuple[str, str, str]], project: Project, path: str
) -> list[BoundaryIssue]:
    """Compare what the wheel asks for with what the project declares."""
    if any(name.lower() in _UNDESCRIBED_FIELDS for name, _, _ in fields):
        return [BoundaryIssue(path, "runtime_dependencies_not_described")]
    try:
        asked = [
            requirement(text.strip(), path) for name, _, text in fields if name.lower() == _NEEDED
        ]
    except DependencyRefusal as refused:
        return [BoundaryIssue(path, refused.code)]
    if sorted(asked, key=lambda one: one.name) != list(project.dependencies):
        return [BoundaryIssue(path, "runtime_dependencies_differ")]
    return []


def inspect_wheel(
    wheel: Path, project: Project, package_files: Mapping[str, bytes]
) -> tuple[BoundaryIssue, ...]:
    """Check wheel members, metadata and the record against the selected project.

    Parameters
    ----------
    wheel : pathlib.Path
        The built wheel.
    project : Project
        The selected packaging facts.
    package_files : mapping of str to bytes
        The files under ``src/<import_name>/`` with their content, named relative to ``src``.

    Returns
    -------
    tuple of BoundaryIssue
        Every member outside the package and its metadata, every repeated name,
        every missing, unexpected or changed package file, every metadata field that
        differs, a dependency that the project does not declare and every record entry that does not
        verify.
    """
    dist_info = f"{project.import_name}-{project.version}.dist-info/"
    entries = _wheel_members(wheel)
    if entries is None:
        return (BoundaryIssue(wheel.name, "wheel_unreadable"),)
    members = dict(entries)
    # A reader of the archive may take another one of two members with the same name.
    issues = [
        BoundaryIssue(name, "member_repeated")
        for name, count in sorted(Counter(name for name, _ in entries).items())
        if count > 1
    ]
    issues += [
        BoundaryIssue(name, "member_outside_package")
        for name in sorted(members)
        if not name.startswith((project.import_name + "/", dist_info))
        or name != posixpath.normpath(name)
        or "\\" in name
    ]
    packaged = {name for name in members if name.startswith(project.import_name + "/")}
    if packaged != set(package_files):
        issues.append(BoundaryIssue(project.import_name, "package_files_differ"))
    issues += [
        BoundaryIssue(name, "package_content_differs")
        for name in sorted(packaged & set(package_files))
        if members[name] != package_files[name]
    ]
    for required in (
        f"{project.import_name}/py.typed",
        dist_info + "licenses/LICENSES/AGPL-3.0-or-later.txt",
    ):
        if required not in members:
            issues.append(BoundaryIssue(required, "required_member_missing"))
    if dist_info + "METADATA" not in members or dist_info + "RECORD" not in members:
        return (*issues, BoundaryIssue(dist_info, "metadata_missing"))
    # A byte that is no UTF-8 stays visible as a replacement, so its field differs from the selected one.
    metadata = members[dist_info + "METADATA"].decode("utf-8", "replace").split("\n\n", 1)[0]
    fields = [line.partition(":") for line in metadata.splitlines()]
    for key, expected in (
        ("Name", project.distribution),
        ("Version", project.version),
        ("Requires-Python", project.requires_python),
        ("License-Expression", project.license_expression),
    ):
        if [value.strip() for name, _, value in fields if name.lower() == key.lower()] != [
            expected
        ]:
            issues.append(
                BoundaryIssue(dist_info + "METADATA", "metadata_" + key.lower().replace("-", "_"))
            )
    issues.extend(_dependency_issues(fields, project, dist_info + "METADATA"))
    issues.extend(_record_issues(members, dist_info + "RECORD"))
    return tuple(issues)


def _install(root: Path, wheel: Path, environment_dir: Path, cache: Path) -> Path | BoundaryIssue:
    environment = _environment(cache)
    try:
        needed = locked_wheels(root)
    except DependencyRefusal as refused:
        return BoundaryIssue(refused.path, refused.code, refused.exit_code)
    python = environment_dir / "bin" / "python"
    for command in (
        [
            str(root / environment_executable("uv")),
            "venv",
            "--offline",
            "--no-config",
            "--python",
            str(root / environment_executable("python")),
            str(environment_dir),
        ],
        [
            str(root / environment_executable("uv")),
            "pip",
            "install",
            "--offline",
            "--no-config",
            "--no-index",
            "--no-deps",
            "--python",
            str(python),
            *map(str, needed),
            str(wheel),
        ],
        [
            str(root / environment_executable("uv")),
            "pip",
            "check",
            "--offline",
            "--no-config",
            "--python",
            str(python),
        ],
    ):
        try:
            returncode, _ = run_child(
                command, cwd=environment_dir.parent, timeout=300, environment=environment
            )
        except ChildUnavailableError:
            return BoundaryIssue("install", "install_unavailable", 3)
        if returncode != 0:
            return BoundaryIssue("install", "wheel_install_failed")
    return python


def _child(command: Sequence[str], work: Path, cache: Path) -> tuple[int, object] | BoundaryIssue:
    with tempfile.TemporaryFile() as stdout:
        try:
            returncode, _ = run_child(
                command, cwd=work, timeout=300, environment=_environment(cache), stdout=stdout
            )
        except ChildUnavailableError:
            return BoundaryIssue("child", "child_unavailable", 3)
        stdout.seek(0)
        raw = stdout.read(MAX_REPORT_BYTES + 1)
    try:
        return returncode, json.loads(raw)
    except (ValueError, RecursionError):
        return returncode, None


def _declared(entry: Mapping[str, object]) -> list[str]:
    declared = entry.get("public_entry_points")
    return sorted(str(item) for item in declared) if isinstance(declared, list) else []


def _population_issues(
    probe: tuple[int, object] | BoundaryIssue,
    project: Project,
    capabilities: Sequence[Mapping[str, object]],
) -> list[BoundaryIssue]:
    """Compare the probe's report with the project; a probe that did not start or failed has none."""
    if isinstance(probe, BoundaryIssue):
        return [probe]
    returncode, report = probe
    if returncode != 0 or not isinstance(report, dict):
        return [BoundaryIssue("probe", "probe_report_invalid")]
    issues: list[BoundaryIssue] = []
    if report.get("installed") is not True:
        issues.append(BoundaryIssue(project.import_name, "imported_outside_installation"))
    if (
        report.get("version") != project.version
        or report.get("metadata_version") != project.version
    ):
        issues.append(BoundaryIssue(project.import_name, "installed_version_differs"))
    if report.get("scripts") != list(project.scripts):
        issues.append(BoundaryIssue("console_scripts", "installed_scripts_differ"))
    modules = report.get("modules")
    modules = modules if isinstance(modules, dict) else {}
    for entry in capabilities:
        name = str(entry["module"])
        found = modules.get(name)
        if not isinstance(found, dict) or found.get("installed") is not True:
            issues.append(BoundaryIssue(name, "imported_outside_installation"))
        elif found.get("all") != _declared(entry):
            issues.append(BoundaryIssue(name, "installed_exports_differ"))
    return issues


def _case_issues(
    case: Mapping[str, object], environment_dir: Path, work: Path, cache: Path, project: Project
) -> list[BoundaryIssue]:
    name = str(case.get("name"))
    argv = case.get("argv")
    files = case.get("files")
    expected = case.get("report")
    if (
        not isinstance(argv, list)
        or not argv
        or argv[0] not in project.scripts
        or not isinstance(files, dict)
        or not isinstance(expected, dict)
        or type(case.get("exit")) is not int
    ):
        return [BoundaryIssue(name, "case_invalid", 4)]
    directory = work / name
    directory.mkdir()
    for relative, text in sorted(files.items()):
        (directory / str(relative)).write_text(str(text), encoding="utf-8")
    result = _child(
        [str(environment_dir / "bin" / str(argv[0])), *map(str, argv[1:])], directory, cache
    )
    if isinstance(result, BoundaryIssue):
        return [result]
    returncode, report = result
    if returncode != case["exit"]:
        return [BoundaryIssue(name, "case_exit_differs")]
    if not isinstance(report, dict) or any(
        report.get(key) != value for key, value in expected.items()
    ):
        return [BoundaryIssue(name, "case_report_differs")]
    return []


def _package_files(root: Path, project: Project) -> dict[str, bytes]:
    base = root / "src"
    return {
        path.relative_to(base).as_posix(): path.read_bytes()
        for path in (base / project.import_name).rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }


def _lock_names(root: Path) -> frozenset[str]:
    names: set[str] = set()
    for line in (root / "requirements-dev.txt").read_text(encoding="utf-8").splitlines():
        match = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)==", line)
        if match:
            names.add(re.sub(r"[-_.]+", "-", match.group(1)).lower())
    return frozenset(names)


def _release_files(dist: Path) -> tuple[Path, Path] | BoundaryIssue:
    """Select exactly one wheel and one source archive from a release directory, as absolute paths.

    The installs run in a working directory outside the checkout, so a relative release
    directory (as ``make dist`` passes it) must be made absolute before anything uses it.
    """
    dist = dist.absolute()
    try:
        if dist.is_symlink() or not dist.is_dir():
            return BoundaryIssue("dist", "distribution_unavailable", 3)
        entries = sorted(dist.iterdir())
    except OSError:
        return BoundaryIssue("dist", "distribution_unavailable", 3)
    wheels = [path for path in entries if path.name.endswith(".whl")]
    archives = [path for path in entries if path.name.endswith(".tar.gz")]
    if len(entries) != 2 or len(wheels) != 1 or len(archives) != 1:
        return BoundaryIssue("dist", "distribution_files_not_selected")
    if any(path.is_symlink() or not path.is_file() for path in entries):
        return BoundaryIssue("dist", "distribution_entry_not_file")
    return wheels[0], archives[0]


def unpack_source_archive(archive: Path, target: Path) -> Path | BoundaryIssue:
    """Unpack a source archive safely and return its single top-level directory.

    Parameters
    ----------
    archive : pathlib.Path
        The ``.tar.gz`` source archive.
    target : pathlib.Path
        A new directory for the unpacked files.

    Returns
    -------
    pathlib.Path or BoundaryIssue
        The project directory inside the archive, or a refusal. Members that would leave the
        target, links that point outside it and special files are refused by the ``data`` filter.
    """
    try:
        # The archive reader stops at the last member and leaves the checksum behind it unread, so the whole
        # stream is decompressed, and thereby compared with its checksum, before a member is written.
        content = io.BytesIO(gzip.decompress(archive.read_bytes()))
        with tarfile.open(fileobj=content, mode="r:") as source:
            source.extractall(target, filter="data")
    except _DAMAGED:
        return BoundaryIssue("sdist", "source_archive_unreadable")
    tops = sorted(target.iterdir())
    if len(tops) != 1 or not tops[0].is_dir():
        return BoundaryIssue("sdist", "source_archive_layout")
    return tops[0]


def _exercise(
    root: Path,
    wheel: Path,
    work: Path,
    cache: Path,
    project: Project,
    package: Mapping[str, bytes],
    cases: object,
    capabilities: Sequence[Mapping[str, object]],
) -> list[BoundaryIssue]:
    """Inspect one wheel, install it outside the checkout and run every boundary case."""
    work.mkdir()
    issues = list(inspect_wheel(wheel, project, package))
    python = _install(root, wheel, work / "environment", cache)
    if isinstance(python, BoundaryIssue):
        return [*issues, python]
    (work / "cases").mkdir()
    spec = {
        "import_name": project.import_name,
        "distribution": project.distribution,
        "modules": [str(entry["module"]) for entry in capabilities],
    }
    probe = _child([str(python), "-I", "-c", _PROBE, json.dumps(spec)], work / "cases", cache)
    issues.extend(_population_issues(probe, project, capabilities))
    if not isinstance(cases, list) or not cases:
        issues.append(BoundaryIssue(CASES, "no_boundary_cases"))
        return issues
    for case in cases:
        if isinstance(case, dict):
            issues.extend(_case_issues(case, work / "environment", work / "cases", cache, project))
        else:
            issues.append(BoundaryIssue(CASES, "case_invalid", 4))
    return issues


def check_boundary(
    root: Path,
    dist: Path | None = None,
    capabilities: Sequence[Mapping[str, object]] = CAPABILITIES,
) -> tuple[tuple[BoundaryIssue, ...], dict[str, object]]:
    """Run the whole installed-artefact boundary.

    Parameters
    ----------
    root : pathlib.Path
        The caller-selected checkout.
    dist : pathlib.Path or None
        A release directory with exactly one wheel and one source archive. Without it the
        boundary builds its own wheel from the checkout.
    capabilities : sequence of mapping
        The modules the installed package must hold and the names each exports, this project's own by default.

    Returns
    -------
    tuple
        Every diagnosis, and facts about the wheels that were checked.
    """
    admitted = admit_root(root)
    if isinstance(admitted, InventoryIssue):
        return (BoundaryIssue("invocation", "invalid_root", 4),), {}
    root = admitted
    project = read_project(root)
    if isinstance(project, BoundaryIssue):
        return (project,), {}
    base = outside_temporary(root)
    if isinstance(base, BoundaryIssue):
        return (base,), {}
    try:
        cases = json.loads((root / CASES).read_text(encoding="utf-8"))["cases"]
        locked = _lock_names(root)
        package = _package_files(root, project)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return (BoundaryIssue(CASES, "boundary_inputs_unavailable", 3),), {}
    issues: list[BoundaryIssue] = []
    if project.distribution in locked or project.import_name.replace("_", "-") in locked:
        issues.append(BoundaryIssue("requirements-dev.txt", "distribution_name_collides"))
    with tempfile.TemporaryDirectory(prefix="wheel-boundary-", dir=base) as temporary:
        work = Path(temporary)
        cache = work / "uv-cache"
        (work / "dist").mkdir()
        facts: dict[str, object] = {}
        wheels: list[tuple[str, Path]] = []
        if dist is None:
            built = build_wheel(root, root, work / "dist", cache)
            if isinstance(built, BoundaryIssue):
                return (*issues, built), {}
            wheels.append(("wheel", built))
        else:
            selected = _release_files(dist)
            if isinstance(selected, BoundaryIssue):
                return (*issues, selected), {}
            release_wheel, archive = selected
            wheels.append(("release_wheel", release_wheel))
            (work / "unpacked").mkdir()
            source = unpack_source_archive(archive, work / "unpacked")
            if isinstance(source, BoundaryIssue):
                return (*issues, source), {}
            from_archive = build_wheel(root, source, work / "dist", cache)
            if isinstance(from_archive, BoundaryIssue):
                return (*issues, from_archive), {}
            wheels.append(("source_archive_wheel", from_archive))
            facts["source_archive"] = archive.name
        for label, wheel in wheels:
            facts[label] = wheel.name
            try:
                facts[label + "_sha256"] = hashlib.sha256(wheel.read_bytes()).hexdigest()
            except OSError:
                return (*issues, BoundaryIssue(wheel.name, "wheel_unavailable", 3)), {}
            issues.extend(
                _exercise(root, wheel, work / label, cache, project, package, cases, capabilities)
            )
        if isinstance(cases, list) and cases:
            facts["cases"] = len(cases)
    return tuple(issues), facts


class _Arguments(argparse.Namespace):
    root: str
    dist: str | None
    json: bool


def main(argv: list[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run the boundary and print one report.

    Parameters
    ----------
    argv : list of str or None
        Explicit arguments, or the process arguments.
    output : text stream or None
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        Zero when every check holds, 2 for a refusal, 3 for an unavailable tool
        or input and 4 for an invalid invocation.
    """
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    parser.add_argument("--root", default=".")
    parser.add_argument("--dist", default=None)
    parser.add_argument("--json", action="store_true")
    try:
        args, unknown = parser.parse_known_args(argv, namespace=_Arguments())
    except argparse.ArgumentError:
        issues: tuple[BoundaryIssue, ...] = (BoundaryIssue("invocation", "invalid_arguments", 4),)
        facts: dict[str, object] = {}
    else:
        if unknown:
            issues, facts = (BoundaryIssue("invocation", "unknown_arguments", 4),), {}
        else:
            issues, facts = check_boundary(
                Path(args.root), None if args.dist is None else Path(args.dist)
            )
    exit_code = max((issue.exit_code for issue in issues), default=0)
    document = {
        "gate": GATE,
        "scope": "installed_wheel_boundary",
        "status": {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[exit_code],
        "reasons": [{"path": issue.path, "code": issue.code} for issue in issues],
        **facts,
    }
    try:
        destination = sys.stdout if output is None else output
        destination.write(json.dumps(document, sort_keys=True, indent=2) + "\n")
        destination.flush()
    except (OSError, ValueError):
        return max(3, exit_code)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
