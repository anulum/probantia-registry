# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — discipline lane tests
"""Hold every lane of ``make discipline`` to a planted violation.

Each test runs the lane's real tool with the repository's own setting on a small temporary package: the tool must
refuse the planted code and accept the corrected code. A lane that accepts everything fails this module.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import subprocess
import tomllib
import zipfile
from pathlib import Path
from typing import cast

import pytest

from project_environment import environment_executable

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / environment_executable("python").parent
TOOL = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]
MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")
DOUBLE = 'def twice(value: int) -> int:\n    """Double.\n\n    >>> twice(2)\n    4\n    """\n    return value * 2\n'


def _run(root: Path, name: str, *arguments: str) -> tuple[int, str]:
    """Run one installed tool in ``root`` and return its exit code and joined output."""
    environment = {
        "PATH": f"{BIN}:/usr/bin:/bin",
        "HOME": str(root),
        "PYTHONPATH": str(root),
        # A module is rewritten within one second; a cached copy of the old one must not be used.
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    completed = subprocess.run(
        [str(BIN / name), *arguments],
        cwd=root,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
        timeout=300,
    )
    return completed.returncode, completed.stdout


def _package(root: Path, **modules: str) -> Path:
    package = root / "planted"
    package.mkdir(exist_ok=True)
    for name, text in {"__init__": '"""Planted package."""\n', **modules}.items():
        (package / f"{name}.py").write_bytes(text.encode())
    return package


def _branches(count: int) -> str:
    body = "".join(f"    if value == {i}:\n        return {i}\n" for i in range(count - 1))
    return f"def chosen(value: int) -> int:\n{body}    return -1\n"


def test_the_complexity_ceilings(tmp_path: Path) -> None:
    """Hold the package to ten and refuse one branch more; the recorded ceiling covers the rest."""
    assert re.findall(r"max-complexity=(\d+) src\n", MAKEFILE) == ["10"]
    assert "C901" in TOOL["ruff"]["lint"]["select"]
    assert TOOL["ruff"]["lint"]["mccabe"]["max-complexity"] == 30
    arguments = ("check", "--isolated", "--no-cache", "--select", "C901")
    limit = ("--config", "lint.mccabe.max-complexity=10", "planted")
    _package(tmp_path, module=_branches(11))
    code, output = _run(tmp_path, "ruff", *arguments, *limit)
    assert code == 1 and "C901" in output
    _package(tmp_path, module=_branches(10))
    assert _run(tmp_path, "ruff", *arguments, *limit)[0] == 0


def test_the_second_type_checker_refuses_an_untyped_function(tmp_path: Path) -> None:
    """Refuse a function without annotations in the repository's strict mode."""
    settings = TOOL["basedpyright"]
    assert settings["typeCheckingMode"] == "strict"
    (tmp_path / "pyproject.toml").write_bytes(
        b'[tool.basedpyright]\ntypeCheckingMode = "strict"\npythonVersion = "3.13"\n'
    )
    python = ("--warnings", "--pythonpath", str(BIN / "python"), "planted")
    _package(tmp_path, module=DOUBLE.replace("value: int", "value"))
    code, output = _run(tmp_path, "basedpyright", *python)
    assert code == 1 and "reportMissingParameterType" in output
    _package(tmp_path, module=DOUBLE)
    assert _run(tmp_path, "basedpyright", *python)[0] == 0


def test_the_import_contract_is_exhaustive_and_one_way(tmp_path: Path) -> None:
    """Refuse an import against the layers and a module that no layer names."""
    contract = TOOL["importlinter"]["contracts"][0]
    assert (contract["type"], contract["exhaustive"]) == ("layers", True)
    modules = {path.stem for path in (ROOT / "src").glob("*/*.py")} - {"__init__"}
    named = [name for layer in contract["layers"] for name in layer.split(" | ")]
    assert sorted(named) == sorted(modules)
    (tmp_path / "contract.toml").write_bytes(
        b'[tool.importlinter]\nroot_package = "planted"\n\n[[tool.importlinter.contracts]]\n'
        b'name = "planted"\ntype = "layers"\ncontainers = ["planted"]\nexhaustive = true\n'
        b'layers = ["command", "lower"]\n'
    )
    arguments = ("--config", "contract.toml", "--no-cache")
    package = _package(tmp_path, command="from planted import lower\n", lower="")
    assert _run(tmp_path, "lint-imports", *arguments)[0] == 0
    (package / "extra.py").write_bytes(b"")
    code, output = _run(tmp_path, "lint-imports", *arguments)
    assert code == 1 and "planted.extra" in output
    (package / "extra.py").unlink()
    _package(tmp_path, command="", lower="from planted import command\n")
    code, output = _run(tmp_path, "lint-imports", *arguments)
    assert code == 1 and "BROKEN" in output


def test_an_undeclared_import_is_refused(tmp_path: Path) -> None:
    """Refuse an import of an installed distribution that the project does not declare."""
    assert TOOL["deptry"]["known_first_party"] == ["probantia_registry"]
    (tmp_path / "pyproject.toml").write_bytes(
        b'[project]\nname = "planted"\nversion = "0"\ndependencies = []\n'
    )
    _package(tmp_path, module="import json\n")
    assert _run(tmp_path, "deptry", "planted")[0] == 0
    _package(tmp_path, module="import jsonschema\n")
    code, output = _run(tmp_path, "deptry", "planted")
    assert code == 1 and "jsonschema" in output


def test_a_docstring_that_contradicts_the_signature_is_refused(tmp_path: Path) -> None:
    """Refuse a documented parameter the function does not have, with the repository's options."""
    assert TOOL["pydoclint"]["style"] == "numpy"
    text = (
        'def twice(value: int) -> int:\n    """Double.\n\n    Parameters\n    ----------\n'
        '    value : int\n        Number.\n\n    Returns\n    -------\n    int\n        Double.\n    """\n'
        "    return value * 2\n"
    )
    options = ("--style=numpy", "--quiet", "planted")
    _package(tmp_path, module=text.replace("    value : int", "    number : int"))
    code, output = _run(tmp_path, "pydoclint", *options)
    assert code == 1 and "DOC103" in output
    _package(tmp_path, module=text)
    assert _run(tmp_path, "pydoclint", *options)[0] == 0


def test_a_wrong_example_is_refused(tmp_path: Path) -> None:
    """Fail the doctest run on an example whose result is not what the code returns."""
    arguments = ("-m", "pytest", "-q", "-p", "no:cacheprovider", "--doctest-modules", "planted")
    _package(tmp_path, module=DOUBLE)
    assert _run(tmp_path, "python", *arguments)[0] == 0
    _package(tmp_path, module=DOUBLE.replace("    4\n", "    5\n"))
    assert _run(tmp_path, "python", *arguments)[0] == 1


def test_a_wrong_type_at_run_time_is_refused(tmp_path: Path) -> None:
    """Fail a passing test when the package returns another type than it declares."""
    name = TOOL["importlinter"]["root_package"]
    uses = f"^(from|import) {name}"
    assert f"\tmodules=\"$$(/usr/bin/grep -lE '{uses}' tests/test_*.py)\"; " in MAKEFILE
    assert f"--typeguard-packages={name} $$modules --doctest-modules src" in MAKEFILE
    texts = [path.read_text(encoding="utf-8") for path in (ROOT / "tests").glob("test_*.py")]
    assert any(re.search(uses, text, re.MULTILINE) for text in texts)
    (tmp_path / "test_planted.py").write_bytes(
        b"from planted.module import twice\n\n\ndef test_twice() -> None:\n    assert twice(2)\n"
    )
    arguments = ("-m", "pytest", "-q", "-p", "no:cacheprovider", "test_planted.py")
    checked = (*arguments, "--typeguard-packages=planted")
    _package(tmp_path, module=DOUBLE.replace("value * 2", "str(value)"))
    assert _run(tmp_path, "python", *arguments)[0] == 0
    code, output = _run(tmp_path, "python", *checked)
    assert code == 1 and "typeguard.TypeCheckError" in output
    _package(tmp_path, module=DOUBLE)
    assert _run(tmp_path, "python", *checked)[0] == 0


def test_every_public_module_documents_an_example() -> None:
    """Every public module of the package carries an example for the doctest lane to run."""
    modules = [path for path in (ROOT / "src").glob("*/*.py") if not path.name.startswith("_")]
    assert modules
    assert [path.name for path in modules if ">>> " not in path.read_text(encoding="utf-8")] == []


def test_the_suite_runs_in_random_order(pytestconfig: pytest.Config) -> None:
    """The suite is shuffled unless one run switches the plugin off by name; settings and recipes never do."""
    assert "randomly" not in str(TOOL["pytest"]) + (ROOT / "Makefile").read_text(encoding="utf-8")
    selected = [
        *cast("list[str]", pytestconfig.getoption("plugins")),
        os.environ.get("PYTEST_ADDOPTS", ""),
    ]
    switched_off = any("no:randomly" in item for item in selected)
    assert pytestconfig.pluginmanager.hasplugin("randomly") is not switched_off


def _wheel(root: Path, description: str, *modules: str) -> str:
    """Write a complete wheel of a planted project and return its name."""
    information = "planted-1.0.dist-info"
    files = {name: b'"""Planted."""\n' for name in modules}
    files[f"{information}/METADATA"] = (
        "Metadata-Version: 2.1\nName: planted\nVersion: 1.0\nSummary: Planted.\n"
        f"Description-Content-Type: text/x-rst\n\n{description}\n"
    ).encode()
    files[f"{information}/WHEEL"] = (
        b"Wheel-Version: 1.0\nGenerator: planted\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    )
    rows = [f"{information}/RECORD,,"]
    for name, raw in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
        rows.append(f"{name},sha256={digest},{len(raw)}")
    files[f"{information}/RECORD"] = ("\n".join(rows) + "\n").encode()
    wheel = "planted-1.0-py3-none-any.whl"
    with zipfile.ZipFile(root / wheel, "w") as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)
    return wheel


def test_an_unknown_classifier_is_refused(tmp_path: Path) -> None:
    """Refuse a project table with a classifier that PyPI does not know."""
    text = '[project]\nname = "planted"\nversion = "1.0"\nclassifiers = ["Programming Language :: Python :: 3"]\n'
    (tmp_path / "pyproject.toml").write_bytes(text.encode())
    assert _run(tmp_path, "validate-pyproject", "pyproject.toml")[0] == 0
    (tmp_path / "pyproject.toml").write_bytes(text.replace("Python :: 3", "Python :: 0").encode())
    code, output = _run(tmp_path, "validate-pyproject", "pyproject.toml")
    assert code == 1 and "classifiers[0]" in output


def test_a_description_that_pypi_cannot_render_is_refused(tmp_path: Path) -> None:
    """Refuse a wheel whose long description has a broken directive."""
    check = ("check", "--strict")
    wheel = _wheel(tmp_path, "Planted text.", "planted/__init__.py")
    assert _run(tmp_path, "twine", *check, wheel)[0] == 0
    wheel = _wheel(tmp_path, ".. nothing::", "planted/__init__.py")
    code, output = _run(tmp_path, "twine", *check, wheel)
    assert code == 1 and "nothing" in output


def test_a_wheel_with_a_foreign_package_is_refused(tmp_path: Path) -> None:
    """Refuse a wheel that would also install the tests as a package."""
    wheel = _wheel(tmp_path, "Planted text.", "planted/__init__.py")
    assert _run(tmp_path, "check-wheel-contents", wheel)[0] == 0
    wheel = _wheel(tmp_path, "Planted text.", "planted/__init__.py", "tests/__init__.py")
    code, output = _run(tmp_path, "check-wheel-contents", wheel)
    assert code == 1 and "W005" in output


def test_the_release_files_are_checked_too() -> None:
    """``make packaging`` and ``make dist`` check a built package, and the preflight runs the first."""
    for target, folder in (("packaging", "packaging"), ("dist", "release")):
        recipe = MAKEFILE.split(f"\n{target}: ", 1)[1].split("\n\n", 1)[0]
        assert f"/twine check --strict .tool-cache/{folder}/dist/*\n" in recipe
        assert f"/check-wheel-contents .tool-cache/{folder}/dist/*.whl" in recipe
    assert "/validate-pyproject pyproject.toml\n" in MAKEFILE
    checks = (ROOT / "tools/preflight_checks.py").read_text(encoding="utf-8")
    assert '("/usr/bin/make", "packaging")' in checks


def test_the_target_runs_every_lane() -> None:
    """``make discipline`` names every tool, and the preflight runs the target."""
    recipe = MAKEFILE.split("\ndiscipline: ", 1)[1].split("\n\n", 1)[0]
    for tool in (
        "C901",
        "basedpyright",
        "lint-imports",
        "deptry",
        "pydoclint",
        "--doctest-modules",
    ):
        assert recipe.count(tool) == 1, tool
    assert "tools/dead_code_report.py" in recipe
    checks = (ROOT / "tools/preflight_checks.py").read_text(encoding="utf-8")
    assert '("/usr/bin/make", "discipline")' in checks
