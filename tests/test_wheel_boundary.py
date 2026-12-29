# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — installed-artefact boundary behaviour
"""Run the actual boundary, and refuse each wheel, install, probe and case failure."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from project_environment import DEFAULT, SETTING, environment_executable
from repro_build import export_index
from runtime_dependencies import LOCK, WHEELS
from temporary_directory import use_temporary_directory
from wheel_boundary import (
    CASES,
    SOURCE_DATE_EPOCH,
    BoundaryIssue,
    Project,
    build_wheel,
    check_boundary,
    inspect_wheel,
    main,
    outside_temporary,
    read_project,
    unpack_source_archive,
)

ROOT = Path(__file__).resolve().parents[1]
#: The tool environment of this checkout, read before a test removes the setting that names it.
ENVIRONMENT = (ROOT / environment_executable("uv")).parent.parent
#: The project table, read independently of the tool under test.
SELECTED: dict[str, Any] = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]
PROJECT = Project("example-pkg", "example_pkg", "1.0", ">=3.13", "AGPL-3.0-or-later", ("example",))
DIST = "example_pkg-1.0.dist-info/"
DEPENDENCY = "runtime_dependencies_not_described"
PACKAGE = {"example_pkg/__init__.py": b"", "example_pkg/py.typed": b""}


def _metadata(**changes: str) -> bytes:
    fields = {
        "Metadata-Version": "2.4",
        "Name": "example-pkg",
        "Version": "1.0",
        "Requires-Python": ">=3.13",
        "License-Expression": "AGPL-3.0-or-later",
        **changes,
    }
    return (
        "\n".join(f"{key}: {value}" for key, value in fields.items()) + "\n\nBody: not a field\n"
    ).encode()


def make_wheel(
    path: Path, members: dict[str, bytes] | None = None, *, rows: list[list[str]] | None = None
) -> Path:
    """Write a wheel whose record verifies unless ``rows`` replaces it."""
    if members is None:
        members = {
            "example_pkg/__init__.py": b"",
            "example_pkg/py.typed": b"",
            DIST + "METADATA": _metadata(),
            DIST + "licenses/LICENSES/AGPL-3.0-or-later.txt": b"licence",
        }
    if rows is None:
        rows = [
            [
                name,
                "sha256="
                + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode(),
                str(len(data)),
            ]
            for name, data in members.items()
        ]
        rows.append([DIST + "RECORD", "", ""])
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
        archive.writestr(DIST + "RECORD", "".join(",".join(row) + "\n" for row in rows))
    return path


@pytest.fixture
def outside_base(monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Use a temporary base outside the checkout, even when pytest's own base lies inside it."""
    base = Path(tempfile.mkdtemp(prefix="wheel-boundary-tests-")).resolve()
    assert not base.is_relative_to(ROOT), "TMPDIR must lie outside the checkout"
    use_temporary_directory(monkeypatch, base)
    yield base
    shutil.rmtree(base, ignore_errors=True)


def _codes(issues: tuple[BoundaryIssue, ...]) -> set[str]:
    return {issue.code for issue in issues}


def _report(arguments: list[str]) -> tuple[int, dict[str, Any]]:
    stream = io.StringIO()
    code = main(arguments, output=stream)
    return code, json.loads(stream.getvalue())


def test_actual_boundary_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Build, install and exercise the actual wheel outside the checkout, also with a search path that hides it."""
    hiding = f"{SELECTED['name'].replace('-', '_')}.py"
    (tmp_path / hiding).write_text("raise SystemExit(9)\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    code, report = _report(["--root", str(ROOT), "--json"])
    assert code == 0, report
    assert report["gate"] == "wheel_boundary"
    assert report["reasons"] == []
    assert report["cases"] == len(json.loads((ROOT / CASES).read_text())["cases"])
    assert (
        report["wheel"]
        == f"{SELECTED['name'].replace('-', '_')}-{SELECTED['version']}-py3-none-any.whl"
    )


def test_read_project(tmp_path: Path) -> None:
    """Read the selected facts and refuse a project without them."""
    project = read_project(ROOT)
    assert isinstance(project, Project)
    assert (project.distribution, project.import_name) == (
        SELECTED["name"],
        SELECTED["name"].replace("-", "_"),
    )
    assert project.scripts == tuple(sorted(SELECTED["scripts"]))
    assert read_project(tmp_path) == BoundaryIssue(
        "pyproject.toml", "project_metadata_unavailable", 3
    )
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\n')
    assert read_project(tmp_path) == BoundaryIssue(
        "pyproject.toml", "project_metadata_unavailable", 3
    )
    table = '[project]\nname = "x-y"\nversion = "1"\nrequires-python = ">=3"\nlicense = "MIT"\n'
    (tmp_path / "pyproject.toml").write_text(table)
    plain = read_project(tmp_path)
    assert isinstance(plain, Project)
    assert (plain.scripts, plain.dependencies) == ((), ())
    (tmp_path / "pyproject.toml").write_text(table + 'dynamic = ["dependencies"]\n')
    assert read_project(tmp_path) == BoundaryIssue(
        "pyproject.toml", "runtime_dependencies_not_described"
    )


def test_outside_temporary(outside_base: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Accept a base outside the checkout and refuse the checkout or a directory inside it."""
    assert outside_temporary(ROOT) == outside_base
    for inside in (ROOT, ROOT / ".tool-cache"):
        use_temporary_directory(monkeypatch, inside)
        assert outside_temporary(ROOT) == BoundaryIssue("TMPDIR", "temporary_inside_checkout")


def test_valid_and_unreadable_wheels(tmp_path: Path) -> None:
    """Accept a consistent wheel and refuse a file that is not one."""
    assert inspect_wheel(make_wheel(tmp_path / "ok.whl"), PROJECT, PACKAGE) == ()
    bad = tmp_path / "bad.whl"
    bad.write_bytes(b"not a zip")
    assert _codes(inspect_wheel(bad, PROJECT, PACKAGE)) == {"wheel_unreadable"}


def test_wheel_member_and_metadata_refusals(tmp_path: Path) -> None:
    """Refuse stray members, missing files and each differing field of the metadata."""
    members = {
        "example_pkg/__init__.py": b"",
        "tools/leak.py": b"",
        DIST + "METADATA": _metadata(
            Name="other", Version="2", **{"Requires-Python": ">=3.12", "License-Expression": "MIT"}
        ),
    }
    codes = _codes(inspect_wheel(make_wheel(tmp_path / "a.whl", members), PROJECT, PACKAGE))
    assert {
        "member_outside_package",
        "package_files_differ",
        "required_member_missing",
        "metadata_name",
        "metadata_version",
        "metadata_requires_python",
        "metadata_license_expression",
    } <= codes


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("example_pkg/py.typed", "required_member_missing"),
        (DIST + "licenses/LICENSES/AGPL-3.0-or-later.txt", "required_member_missing"),
        (DIST + "METADATA", "metadata_missing"),
        (DIST + "RECORD", "metadata_missing"),
    ],
)
def test_a_wheel_without_one_of_its_files_is_refused(
    tmp_path: Path, name: str, expected: str
) -> None:
    """Refuse a wheel that lacks one of the files every wheel must hold."""
    wheel = tmp_path / "less.whl"
    with (
        zipfile.ZipFile(make_wheel(tmp_path / "ok.whl")) as whole,
        zipfile.ZipFile(wheel, "w") as less,
    ):
        for member in sorted(set(whole.namelist()) - {name}):
            less.writestr(member, whole.read(member))
    place = DIST if expected == "metadata_missing" else name
    assert BoundaryIssue(place, expected) in inspect_wheel(wheel, PROJECT, PACKAGE)


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({DIST + "METADATA": _metadata(**{"Requires-Dist": "requests"})}, DEPENDENCY),
        (
            {DIST + "METADATA": _metadata(**{"Requires-Dist": "requests (>=2)"})},
            "runtime_dependencies_differ",
        ),
        ({DIST + "METADATA": _metadata(**{"requires-external": "C"})}, DEPENDENCY),
        ({DIST + "METADATA": _metadata(**{"Provides-Extra": "fast"})}, DEPENDENCY),
        (
            {DIST + "METADATA": _metadata().replace(b"\n\n", b"\nVersion: 2\n\n")},
            "metadata_version",
        ),
        ({DIST + "../evil.pth": b"import os"}, "member_outside_package"),
        ({DIST + "..\\evil.pth": b"import os"}, "member_outside_package"),
        ({"example_pkg/__init__.py": b"print('other')"}, "package_content_differs"),
    ],
)
def test_a_wheel_that_is_not_the_project_s_is_refused(
    tmp_path: Path, changes: dict[str, bytes], code: str
) -> None:
    """Refuse a dependency, a second value, a name that leaves its folder and changed package bytes."""
    whole = {
        **PACKAGE,
        DIST + "METADATA": _metadata(),
        DIST + "licenses/LICENSES/AGPL-3.0-or-later.txt": b"licence",
    }
    wheel = make_wheel(tmp_path / "changed.whl", whole | changes)
    assert _codes(inspect_wheel(wheel, PROJECT, PACKAGE)) == {code}


@pytest.mark.parametrize("data", [b"\xff", b"deep = " + b"[" * 100_000], ids=["bytes", "depth"])
def test_a_project_file_that_cannot_be_read_is_unavailable(tmp_path: Path, data: bytes) -> None:
    """Report a project file that is no UTF-8 or nested without end, not an interpreter error."""
    (tmp_path / "pyproject.toml").write_bytes(data)
    expected = BoundaryIssue("pyproject.toml", "project_metadata_unavailable", 3)
    assert read_project(tmp_path) == expected


def test_a_repeated_member_is_refused(tmp_path: Path) -> None:
    """Refuse a second member of one name, of which an installer may take either."""
    wheel = make_wheel(tmp_path / "ok.whl")
    with zipfile.ZipFile(wheel, "a") as archive, pytest.warns(UserWarning, match="Duplicate name"):
        archive.writestr("example_pkg/__init__.py", b"")
    issues = inspect_wheel(wheel, PROJECT, PACKAGE)
    assert issues == (BoundaryIssue("example_pkg/__init__.py", "member_repeated"),)


def test_no_changed_byte_of_a_wheel_ends_the_check_or_changes_a_member_unseen(
    tmp_path: Path,
) -> None:
    """Change every byte in two ways: each wheel is refused, or still holds the same members."""

    def members(path: Path) -> dict[str, bytes]:
        with zipfile.ZipFile(path) as archive:
            return {name: archive.read(name) for name in archive.namelist()}

    wheel = make_wheel(tmp_path / "ok.whl")
    original, expected = wheel.read_bytes(), members(wheel)
    refused = 0
    for place in range(len(original)):
        for bit in (0x01, 0x80):
            changed = bytearray(original)
            changed[place] ^= bit
            wheel.write_bytes(changed)
            if inspect_wheel(wheel, PROJECT, PACKAGE):
                refused += 1
            else:
                assert members(wheel) == expected
    assert refused > len(original)


def test_a_wheel_with_unreadable_text_is_refused(tmp_path: Path) -> None:
    """Refuse a member name, metadata or a record that is no UTF-8, and a record that is no table."""
    named = make_wheel(tmp_path / "name.whl", {"example_pkg/é.py": b""})
    named.write_bytes(named.read_bytes().replace("é".encode(), b"\xff\xff"))
    assert _codes(inspect_wheel(named, PROJECT, PACKAGE)) == {"wheel_unreadable"}
    broken = _metadata(Name="?").replace(b"?", b"\xff")
    members = {"example_pkg/__init__.py": b"", DIST + "METADATA": broken}
    unreadable = make_wheel(tmp_path / "metadata.whl", members)
    assert "metadata_name" in _codes(inspect_wheel(unreadable, PROJECT, PACKAGE))
    for name, record in (("bytes", b"\xff"), ("table", b"a\rb")):
        path = tmp_path / f"{name}.whl"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(DIST + "METADATA", _metadata())
            archive.writestr(DIST + "RECORD", record)
        assert "record_malformed" in _codes(inspect_wheel(path, PROJECT, PACKAGE))


def test_record_refusals(tmp_path: Path) -> None:
    """Refuse an incomplete, malformed or wrong record."""
    members = {
        "example_pkg/__init__.py": b"x",
        "example_pkg/py.typed": b"",
        DIST + "METADATA": _metadata(),
        DIST + "licenses/LICENSES/AGPL-3.0-or-later.txt": b"licence",
    }
    rows = [
        ["example_pkg/__init__.py", "sha256=wrong", "1"],
        ["example_pkg/py.typed", "only-two"],
        ["example_pkg/absent.py", "sha256=", "0"],
        [DIST + "RECORD", "", ""],
        [],
    ]
    codes = _codes(
        inspect_wheel(make_wheel(tmp_path / "r.whl", members, rows=rows), PROJECT, PACKAGE)
    )
    assert {"record_incomplete", "record_malformed", "record_digest_mismatch"} <= codes
    whole = {**members, **PACKAGE}
    digests = {
        name: base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        for name, data in whole.items()
    }
    rows = [[name, "sha256=" + digests[name], str(len(whole[name]))] for name in whole]
    rows[0][2] = "7"
    sized = make_wheel(tmp_path / "s.whl", whole, rows=[*rows, [DIST + "RECORD", "", ""]])
    assert inspect_wheel(sized, PROJECT, PACKAGE) == (
        BoundaryIssue(rows[0][0], "record_digest_mismatch"),
    )


def test_boundary_refusals_before_building(
    tmp_path: Path, outside_base: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refuse an invalid root, a missing project, an inside temporary base and unreadable or missing cases."""
    assert check_boundary(Path("bad\0root")) == (
        (BoundaryIssue("invocation", "invalid_root", 4),),
        {},
    )
    assert check_boundary(tmp_path)[0] == (
        BoundaryIssue("pyproject.toml", "project_metadata_unavailable", 3),
    )
    use_temporary_directory(monkeypatch, ROOT / ".tool-cache")
    assert check_boundary(ROOT)[0] == (BoundaryIssue("TMPDIR", "temporary_inside_checkout"),)
    use_temporary_directory(monkeypatch, outside_base)
    project = make_project(tmp_path / "project")
    unread = (BoundaryIssue(CASES, "boundary_inputs_unavailable", 3),)
    (project / CASES).write_text("[" * 100_000, encoding="utf-8")
    assert check_boundary(project)[0] == unread
    (project / CASES).unlink()
    assert check_boundary(project)[0] == unread


#: A package that lets the probe print its report and then fails the process.
FAILING = """import atexit
import os
import sys


def _fail() -> None:
    sys.stdout.flush()
    os._exit(1)


atexit.register(_fail)
"""
#: A package whose import, which only the probe does, removes one of its installed programs.
REMOVING = """import sys
from pathlib import Path

Path(sys.executable).with_name("{program}").unlink()
"""
#: A package that names another version and another place, and whose import removes its entry points.
DIFFERING = """from pathlib import Path

Path(__file__).parents[1].joinpath("example_pkg-1.0.dist-info/entry_points.txt").unlink()
__version__ = "2.0"
__file__ = "/elsewhere/__init__.py"
"""
#: A package that ends the probe with a report of its own, whose modules are a list.
ANSWERING = """import json
import os

print(json.dumps({"installed": True, "version": "1.0", "metadata_version": "1.0", "scripts": [], "modules": []}), flush=True)
os._exit(0)
"""
#: A program that writes its first argument and ends with its second.
PROGRAM = """import sys

__version__ = "1.0"


def run() -> int:
    print(sys.argv[1])
    return int(sys.argv[2])
"""
#: A build backend that makes the wheel and then takes the project's tool environment away.
WITHDRAWING = """from pathlib import Path

from poetry.core.masonry import api


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    name = api.build_wheel(wheel_directory, config_settings, metadata_directory)
    Path(".venv").unlink()
    return name
"""


def make_project(
    root: Path,
    *,
    module: str = '__version__ = "1.0"\n',
    requires: str = ">=3.13",
    scripts: str = "",
    dependencies: str = "[]",
    backend: str = "poetry.core.masonry.api",
    cases: Sequence[object] = (),
    locked: str = "",
    files: Mapping[str, str] | None = None,
) -> Path:
    """Write a small real project for the locked backend, with its boundary cases and its lock.

    Its default tool environment is a link to the one this checkout uses.
    """
    licence = "LICENSES/AGPL-3.0-or-later.txt"
    written = {
        "pyproject.toml": (
            f'[build-system]\nrequires = ["poetry-core"]\nbuild-backend = "{backend}"\nbackend-path = ["."]\n'
            f'[project]\nname = "example-pkg"\nversion = "1.0"\nrequires-python = "{requires}"\n'
            f'license = "AGPL-3.0-or-later"\nlicense-files = ["{licence}"]\ndependencies = {dependencies}\n[project.scripts]\n{scripts}'
            '[tool.poetry]\npackages = [{ include = "example_pkg", from = "src" }]\n'
        ),
        licence: (ROOT / licence).read_text(encoding="utf-8"),
        "src/example_pkg/__init__.py": module,
        "src/example_pkg/py.typed": "",
        CASES: json.dumps({"cases": list(cases)}),
        "requirements-dev.txt": locked,
        **(files or {}),
    }
    for name, text in written.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (root / DEFAULT).symlink_to(ENVIRONMENT)
    return root


@pytest.fixture
def default_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let every project use its own default tool environment, whatever this checkout uses."""
    monkeypatch.delenv(SETTING, raising=False)


@pytest.mark.usefixtures("outside_base")
def test_boundary_stops_at_build_and_install(tmp_path: Path) -> None:
    """Keep a name collision, and stop at a failed build or a failed installation."""
    unbuildable = make_project(
        tmp_path / "unbuildable", backend="absent_backend", locked="Example_Pkg==1.0\n"
    )
    assert check_boundary(unbuildable)[0] == (
        BoundaryIssue("requirements-dev.txt", "distribution_name_collides"),
        BoundaryIssue("build", "wheel_build_failed"),
    )
    issues, facts = check_boundary(make_project(tmp_path / "later-python", requires=">=3.99"))
    assert issues == (BoundaryIssue("install", "wheel_install_failed"),)
    assert facts["wheel"] == "example_pkg-1.0-py3-none-any.whl"


def _with_a_needed_package(root: Path, imports: str, requires: str = "") -> Path:
    """Write a project that needs another package, with the pinned wheel of that one."""
    project = make_project(
        root,
        module=f'import {imports}\n\n__version__ = "1.0"\n',
        dependencies='["example-needed>=1,<2"]',
        cases=[{"name": "none", "argv": ["absent"]}],
    )
    info = "example_needed-1.2.dist-info/"
    members = {
        "example_needed.py": b"",
        info
        + "METADATA": f"Metadata-Version: 2.4\nName: example-needed\nVersion: 1.2\n{requires}\n".encode(),
        info
        + "WHEEL": b"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    wheel = project / WHEELS / "example_needed-1.2-py3-none-any.whl"
    wheel.parent.mkdir(parents=True)
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
        archive.writestr(
            info + "RECORD", "".join(f"{name},,\n" for name in (*members, info + "RECORD"))
        )
    (project / LOCK).write_text(
        '[[packages]]\nname = "example-needed"\nversion = "1.2"\n'
        f'wheels = [{{ url = "https://files.pythonhosted.org/packages/0a/{wheel.name}", '
        f'hashes = {{ sha256 = "{hashlib.sha256(wheel.read_bytes()).hexdigest()}" }} }}]\n',
        encoding="utf-8",
    )
    return project


@pytest.mark.usefixtures("outside_base")
def test_a_needed_package_is_installed_from_its_pinned_wheel(tmp_path: Path) -> None:
    """Install the package beside the one that it needs, and refuse one that would lack something.

    The projects have no program, so a boundary that comes to its cases names the one it cannot run.
    """
    reached = (BoundaryIssue("none", "case_invalid", 4),)
    sound = _with_a_needed_package(tmp_path / "sound", "example_needed")
    issues, facts = check_boundary(sound, capabilities=[{"module": "example_pkg"}])
    assert (issues, facts["wheel"]) == (reached, "example_pkg-1.0-py3-none-any.whl")
    # Without the needed package the import fails, so the check above has really installed it.
    other = _with_a_needed_package(tmp_path / "other", "another_needed")
    assert BoundaryIssue("probe", "probe_report_invalid") in check_boundary(other)[0]
    lacking = _with_a_needed_package(
        tmp_path / "lacking", "example_needed", "Requires-Dist: another-needed>=1\n"
    )
    assert check_boundary(lacking)[0] == (BoundaryIssue("install", "wheel_install_failed"),)
    wheel = "example_needed-1.2-py3-none-any.whl"
    (sound / WHEELS / wheel).write_bytes(b"other bytes")
    assert check_boundary(sound)[0] == (BoundaryIssue(wheel, "pinned_wheel_differs"),)
    (sound / WHEELS / wheel).unlink()
    assert check_boundary(sound)[0] == (BoundaryIssue(wheel, "pinned_wheel_not_downloaded", 3),)


@pytest.mark.usefixtures("outside_base", "default_environment")
def test_an_absent_tool_environment_is_unavailable(tmp_path: Path) -> None:
    """Report a builder that is not there, and an installer the build itself took away."""
    unprepared = make_project(tmp_path / "unprepared")
    (unprepared / DEFAULT).unlink()
    assert check_boundary(unprepared)[0] == (BoundaryIssue("build", "build_unavailable", 3),)
    withdrawing = make_project(
        tmp_path / "withdrawing", backend="withdrawing", files={"withdrawing.py": WITHDRAWING}
    )
    assert check_boundary(withdrawing)[0] == (BoundaryIssue("install", "install_unavailable", 3),)


def test_a_build_must_leave_exactly_one_wheel(tmp_path: Path) -> None:
    """Refuse a finished build beside whose wheel another one lies."""
    project = make_project(tmp_path / "project")
    output = tmp_path / "dist"
    output.mkdir()
    built = build_wheel(ROOT, project, output, tmp_path / "cache")
    assert built == output / "example_pkg-1.0-py3-none-any.whl"
    make_wheel(output / "other-1.0-py3-none-any.whl")
    assert build_wheel(ROOT, project, output, tmp_path / "cache") == BoundaryIssue(
        "build", "wheel_build_failed"
    )


@pytest.mark.usefixtures("outside_base")
def test_the_installed_population_is_compared_with_the_declared_one(tmp_path: Path) -> None:
    """Accept a package that holds what it declares, and name every difference of one that does not."""
    program = 'example = "example_pkg:run"\n'
    names = '__all__ = ["main", "describe"]\n'
    declared: list[dict[str, object]] = [
        {"module": "example_pkg.describe", "public_entry_points": ["describe", "main"]},
        {"module": "example_pkg.plain"},
    ]
    case = {"name": "ends", "argv": ["example", "{}", "0"], "files": {}, "report": {}, "exit": 0}
    sound = make_project(
        tmp_path / "sound",
        module=PROGRAM,
        scripts=program,
        cases=[case],
        files={"src/example_pkg/describe.py": names, "src/example_pkg/plain.py": ""},
    )
    issues, facts = check_boundary(sound, capabilities=declared)
    assert (issues, facts["cases"]) == ((), 1)
    differing = make_project(
        tmp_path / "differing",
        module=DIFFERING,
        scripts=program,
        files={
            "src/example_pkg/describe.py": '__all__ = ["main"]\n',
            "src/example_pkg/plain.py": '__file__ = "/elsewhere/plain.py"\n',
        },
    )
    assert check_boundary(differing, capabilities=declared)[0] == (
        BoundaryIssue("example_pkg", "imported_outside_installation"),
        BoundaryIssue("example_pkg", "installed_version_differs"),
        BoundaryIssue("console_scripts", "installed_scripts_differ"),
        BoundaryIssue("example_pkg.describe", "installed_exports_differ"),
        BoundaryIssue("example_pkg.plain", "imported_outside_installation"),
        BoundaryIssue(CASES, "no_boundary_cases"),
    )


@pytest.mark.usefixtures("outside_base")
def test_a_probe_without_a_usable_report_is_refused(tmp_path: Path) -> None:
    """Report a probe that failed, one that names no module and one that could not be started."""
    issues, facts = check_boundary(make_project(tmp_path / "failing", module=FAILING, cases=[1]))
    assert issues == (
        BoundaryIssue("probe", "probe_report_invalid"),
        BoundaryIssue(CASES, "case_invalid", 4),
    )
    assert facts["cases"] == 1
    no_case = BoundaryIssue(CASES, "no_boundary_cases")
    answering = make_project(tmp_path / "answering", module=ANSWERING)
    assert check_boundary(answering, capabilities=[{"module": "example_pkg.absent"}])[0] == (
        BoundaryIssue("example_pkg.absent", "imported_outside_installation"),
        no_case,
    )
    # The kernel starts no program with an argument this long.
    assert check_boundary(answering, capabilities=[{"module": "m" * 200_000}])[0] == (
        BoundaryIssue("child", "child_unavailable", 3),
        no_case,
    )


@pytest.mark.usefixtures("outside_base")
def test_every_case_is_compared_with_its_expectation(tmp_path: Path) -> None:
    """Refuse malformed cases, a differing exit and every report that is not the expected one."""
    good = {
        "name": "good",
        "argv": ["example", '{"status": "verified", "rows": 1}', "0"],
        "files": {"c.json": "{}"},
        "exit": 0,
        "report": {"status": "verified"},
    }
    cases = [
        good,
        {**good, "name": "no-command", "argv": []},
        {**good, "name": "other-command", "argv": ["other"]},
        {**good, "name": "files", "files": []},
        {**good, "name": "report", "report": []},
        {**good, "name": "exit", "exit": "0"},
        {**good, "name": "ends-otherwise", "exit": 2},
        {**good, "name": "reports-otherwise", "report": {"rows": 2}},
        {**good, "name": "no-json", "argv": ["example", "plain", "0"]},
        {**good, "name": "no-object", "argv": ["example", "5", "0"]},
    ]
    project = make_project(
        tmp_path / "project", module=PROGRAM, scripts='example = "example_pkg:run"\n', cases=cases
    )
    issues, facts = check_boundary(project, capabilities=())
    assert facts["cases"] == len(cases)
    assert issues == (
        *(
            BoundaryIssue(name, "case_invalid", 4)
            for name in ("no-command", "other-command", "files", "report", "exit")
        ),
        BoundaryIssue("ends-otherwise", "case_exit_differs"),
        *(
            BoundaryIssue(name, "case_report_differs")
            for name in ("reports-otherwise", "no-json", "no-object")
        ),
    )


@pytest.mark.usefixtures("outside_base")
def test_a_removed_program_and_a_report_beyond_every_stack_are_reported(tmp_path: Path) -> None:
    """Report a package that removes its program, and a report nested deeper than a reader can follow."""
    case = {"name": "gone", "argv": ["example"], "files": {}, "report": {}, "exit": 0}
    for name, module, code in (
        ("without-command", REMOVING.format(program="example"), "child_unavailable"),
        ("deep", "def run() -> None:\n    print('[' * 200_000)\n", "case_report_differs"),
    ):
        project = make_project(
            tmp_path / name, module=module, scripts='example = "example_pkg:run"\n', cases=[case]
        )
        assert code in _codes(check_boundary(project, capabilities=())[0])


@pytest.mark.parametrize(
    ("arguments", "code"), [(["--root"], "invalid_arguments"), (["--unknown"], "unknown_arguments")]
)
def test_invalid_invocations(arguments: list[str], code: str) -> None:
    """Report invalid and unknown arguments as invalid invocations."""
    assert _report(arguments) == (
        4,
        {
            "gate": "wheel_boundary",
            "scope": "installed_wheel_boundary",
            "status": "invalid",
            "reasons": [{"path": "invocation", "code": code}],
        },
    )


def test_unwritable_output_and_an_absent_project(tmp_path: Path, outside_base: Path) -> None:
    """Return unavailable when the report of a refusal cannot be written or the root holds no project."""
    refused = ["--root", str(ROOT), "--dist", str(outside_base), "--json"]
    code, report = _report(refused)
    assert (code, report["reasons"]) == (
        2,
        [{"path": "dist", "code": "distribution_files_not_selected"}],
    )
    with Path("/dev/full").open("wb", buffering=0) as device:
        full = io.TextIOWrapper(device, encoding="utf-8", write_through=True)
        assert main(["--unknown"], output=full) == 4
        assert main(refused, output=full) == 3
    assert _report(["--root", str(tmp_path), "--json"]) == (
        3,
        {
            "gate": "wheel_boundary",
            "scope": "installed_wheel_boundary",
            "status": "unavailable",
            "reasons": [{"path": "pyproject.toml", "code": "project_metadata_unavailable"}],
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
            str(ROOT / "tools" / "wheel_boundary.py"),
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
    assert json.loads(result.stdout)["status"] == "invalid"


@pytest.fixture(scope="module")
def release_dist(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the actual source archive and wheel once, offline, the way ``make dist`` does."""
    work = tmp_path_factory.mktemp("release")
    assert export_index(ROOT, work / "source") is None
    environment = {key: value for key, value in os.environ.items() if not key.startswith("UV_")}
    environment |= {
        "UV_CACHE_DIR": str(work / "uv-cache"),
        "SOURCE_DATE_EPOCH": str(SOURCE_DATE_EPOCH),
    }
    subprocess.run(
        [
            str(ROOT / environment_executable("uv")),
            "build",
            "--sdist",
            "--wheel",
            "--offline",
            "--no-config",
            "--no-build-isolation",
            "--no-create-gitignore",
            "--python",
            str(ROOT / environment_executable("python")),
            "--out-dir",
            str(work / "dist"),
            str(work / "source"),
        ],
        cwd=work,
        env=environment,
        capture_output=True,
        check=True,
        timeout=600,
    )
    return work / "dist"


def test_the_release_artefacts_install_and_work(
    release_dist: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Install and exercise the release wheel and a wheel rebuilt from the unpacked source archive.

    The directory is named relatively, as ``make dist`` names it, although the installs run in another one.
    """
    monkeypatch.chdir(release_dist.parent)
    code, report = _report(["--root", str(ROOT), "--dist", release_dist.name, "--json"])
    assert code == 0, report
    assert report["reasons"] == []
    assert report["release_wheel"].endswith("-py3-none-any.whl")
    assert report["source_archive"].endswith(".tar.gz")
    assert report["source_archive_wheel"] == report["release_wheel"]
    assert report["cases"] == len(json.loads((ROOT / CASES).read_text())["cases"])


def test_a_release_wheel_that_does_not_work_is_refused(release_dist: Path, tmp_path: Path) -> None:
    """Inspect, install and exercise the release wheel itself, not only the one built from its source archive."""
    copy = tmp_path / "dist"
    shutil.copytree(release_dist, copy)
    [wheel] = copy.glob("*.whl")
    module = f"{SELECTED['name'].replace('-', '_')}/__init__.py"
    with zipfile.ZipFile(wheel) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, b"raise SystemExit(9)\n" if name == module else data)
    issues, _ = check_boundary(ROOT, copy)
    cases = {case["name"] for case in json.loads((ROOT / CASES).read_text())["cases"]}
    assert {issue.path for issue in issues if issue.code == "case_exit_differs"} == cases
    assert {"package_content_differs", "record_digest_mismatch"} <= _codes(issues)


def test_a_release_wheel_that_cannot_be_read_is_unavailable(
    release_dist: Path, tmp_path: Path
) -> None:
    """Report the unreadable wheel beside a good source archive as unavailable."""
    copy = tmp_path / "dist"
    shutil.copytree(release_dist, copy)
    [wheel] = copy.glob("*.whl")
    wheel.chmod(0)
    issues, facts = check_boundary(ROOT, copy)
    assert (issues, facts) == ((BoundaryIssue(wheel.name, "wheel_unavailable", 3),), {})


def test_the_release_directory_must_hold_one_wheel_and_one_archive(tmp_path: Path) -> None:
    """Refuse a missing, linked or unreadable directory and any other population."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "x.whl").write_bytes(b"w")

    def code(directory: Path) -> tuple[str, int]:
        issues, _ = check_boundary(ROOT, directory)
        return issues[-1].code, issues[-1].exit_code

    assert code(dist) == ("distribution_files_not_selected", 2)
    (dist / "x.tar.gz").write_bytes(b"s")
    (dist / "y.tar.gz").write_bytes(b"s")
    assert code(dist) == ("distribution_files_not_selected", 2)
    (dist / "y.tar.gz").unlink()
    (dist / "x.whl").unlink()
    (dist / "x.whl").symlink_to(dist / "x.tar.gz")
    assert code(dist) == ("distribution_entry_not_file", 2)
    linked = tmp_path / "linked"
    linked.symlink_to(dist)
    assert code(linked) == ("distribution_unavailable", 3)
    assert code(tmp_path / "absent") == ("distribution_unavailable", 3)
    dist.chmod(0)
    try:
        assert code(dist) == ("distribution_unavailable", 3)
    finally:
        dist.chmod(0o755)


def _archive(path: Path, members: dict[str, bytes]) -> Path:
    with tarfile.open(path, "w:gz") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return path


def test_the_source_archive_is_unpacked_safely(tmp_path: Path) -> None:
    """Refuse a corrupt archive, a member or link that leaves the target and any layout but one project directory."""
    corrupt = tmp_path / "corrupt.tar.gz"
    corrupt.write_bytes(b"not a gzip stream")
    escape = _archive(tmp_path / "escape.tar.gz", {"../evil.txt": b"x"})
    outward = tmp_path / "outward.tar.gz"
    with tarfile.open(outward, "w:gz") as archive:
        link = tarfile.TarInfo("project/x.txt")
        link.type, link.linkname = tarfile.SYMTYPE, "../../evil.txt"
        archive.addfile(link)
    two = _archive(tmp_path / "two.tar.gz", {"a/x.txt": b"x", "b/y.txt": b"y"})
    flat = _archive(tmp_path / "flat.tar.gz", {"x.txt": b"x"})
    good = _archive(tmp_path / "good.tar.gz", {"project/x.txt": b"x"})
    for index, (refused, expected) in enumerate(
        [
            (corrupt, "source_archive_unreadable"),
            (escape, "source_archive_unreadable"),
            (outward, "source_archive_unreadable"),
            (two, "source_archive_layout"),
            (flat, "source_archive_layout"),
        ]
    ):
        target = tmp_path / f"target-{index}"
        target.mkdir()
        result = unpack_source_archive(refused, target)
        assert isinstance(result, BoundaryIssue) and result.code == expected
    (tmp_path / "target-good").mkdir()
    assert unpack_source_archive(good, tmp_path / "target-good") == tmp_path / "target-good/project"


def test_no_damaged_source_archive_is_unpacked(tmp_path: Path) -> None:
    """Refuse a cut archive, a wrong checksum and other content before a member is written."""
    content = (ROOT / "tools/wheel_boundary.py").read_bytes()
    good = _archive(tmp_path / "good.tar.gz", {"project/x.py": content}).read_bytes()
    damaged = [good[: len(good) // 2], good[:-1]]
    # The content starts behind the name of the archive and ends before its checksum and length.
    start, end = good.index(0, 10) + 1, len(good) - 8
    for place in (*range(start, end, len(good) // 40), *range(end, len(good))):
        changed = bytearray(good)
        changed[place] ^= 0x01
        damaged.append(bytes(changed))
    target = tmp_path / "target"
    target.mkdir()
    for data in damaged:
        (tmp_path / "damaged.tar.gz").write_bytes(data)
        result = unpack_source_archive(tmp_path / "damaged.tar.gz", target)
        assert result == BoundaryIssue("sdist", "source_archive_unreadable")
        assert list(target.iterdir()) == []


def test_a_bad_or_unbuildable_source_archive_is_refused(tmp_path: Path, release_dist: Path) -> None:
    """Report a source archive that cannot be unpacked or built, beside a valid wheel."""
    wheel = next(release_dist.glob("*.whl"))
    for name, members, expected in (
        ("layout", {"a/x.txt": b"x", "b/y.txt": b"y"}, "source_archive_layout"),
        ("unbuildable", {"project/pyproject.toml": b"not = [toml"}, "wheel_build_failed"),
    ):
        dist = tmp_path / name
        dist.mkdir()
        shutil.copyfile(wheel, dist / wheel.name)
        _archive(dist / "project-0.0.0.tar.gz", members)
        issues, _ = check_boundary(ROOT, dist)
        assert issues[-1].code == expected
