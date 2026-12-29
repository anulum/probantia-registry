# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the packages that this one needs at run time
"""Hold the reader of the runtime dependencies to real project files, locks and wheels."""

from __future__ import annotations

import hashlib
import io
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pytest

from check_repository_metadata import RUNTIME_DEPENDENCIES
from runtime_dependencies import (
    LOCK,
    PROJECT,
    WHEELS,
    DependencyRefusal,
    LockedWheel,
    declared_dependencies,
    locked_wheels,
    main,
    read_locked,
    requirement,
)

ROOT = Path(__file__).resolve().parents[1]
HOST = "https://files.pythonhosted.org/packages/0a/1b/"
FILE = "example_needed-1.2-py3-none-any.whl"
WHEEL = b"the bytes of a wheel"


def _entry(**change: str) -> str:
    """Return the lock entry of one package as uv writes it, with some lines replaced."""
    lines = {
        "name": 'name = "example-needed"',
        "version": 'version = "1.2"',
        "wheels": f'wheels = [{{ url = "{HOST}{FILE}", hashes = {{ sha256 = "{hashlib.sha256(WHEEL).hexdigest()}" }} }}]',
        **change,
    }
    return "[[packages]]\n" + "\n".join(lines.values()) + "\n"


def checkout(root: Path, declared: str = '["example-needed>=1,<2"]', lock: str = _entry()) -> Path:
    """Write the two files that the reader looks at."""
    root.mkdir()
    (root / PROJECT).write_text(f"[project]\ndependencies = {declared}\n", encoding="utf-8")
    (root / LOCK).write_text('lock-version = "1.0"\n' + lock, encoding="utf-8")
    return root


def _refusal(root: Path) -> tuple[str, str, int]:
    with pytest.raises(DependencyRefusal) as refused:
        read_locked(root)
    return refused.value.path, refused.value.code, refused.value.exit_code


def test_this_checkout_pins_what_its_descriptor_names() -> None:
    """Find the pinned wheel of exactly the packages that the descriptor of this repository names."""
    assert tuple(one.name for one in read_locked(ROOT)) == RUNTIME_DEPENDENCIES


def test_a_package_of_the_real_lock_is_found(tmp_path: Path) -> None:
    """Read a package from the lock that uv wrote for this repository."""
    root = checkout(tmp_path / "real", '["packaging>=20"]')
    shutil.copyfile(ROOT / LOCK, root / LOCK)
    [found] = read_locked(root)
    assert (found.name, found.file) == (
        "packaging",
        f"packaging-{found.version}-py3-none-any.whl",
    )
    pinned = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert f"packaging=={found.version} \\\n" in pinned
    assert f"--hash=sha256:{found.sha256}" in pinned


def test_the_dependencies_are_read_in_the_order_of_their_names(tmp_path: Path) -> None:
    """Return the packages by name, whatever the order of the two files is."""
    other = _entry(
        name='name = "another"',
        wheels=_entry().splitlines()[3].replace("example_needed", "another"),
    )
    root = checkout(tmp_path / "two", '["example-needed==1.2", "another>=1"]', _entry() + other)
    assert [one.name for one in read_locked(root)] == ["another", "example-needed"]
    assert read_locked(root)[1] == LockedWheel(
        "example-needed", "1.2", FILE, HOST + FILE, hashlib.sha256(WHEEL).hexdigest()
    )


@pytest.mark.parametrize("project", ["", "dependencies = []\n"])
def test_a_package_that_needs_no_other_one_needs_no_lock(tmp_path: Path, project: str) -> None:
    """Return nothing without looking for a lock."""
    (tmp_path / PROJECT).write_text("[project]\n" + project, encoding="utf-8")
    assert read_locked(tmp_path) == ()
    assert locked_wheels(tmp_path) == ()


@pytest.mark.parametrize(
    "declared",
    [
        '"example-needed>=1"',
        "[3]",
        '["example needed>=1"]',
        '["example-needed[fast]>=1"]',
        "[\"example-needed>=1; python_version > '3'\"]",
        '["example-needed @ https://example.org/a.whl"]',
        '["Example_Needed>=1"]',
        '["example-needed"]',
        '["example-needed<2"]',
        '["example-needed>1"]',
        '["example-needed<=2,>=1"]',
        '["example-needed~=1.2"]',
        '["example-needed>=1,<2,<3"]',
        '["example-needed>=1,>=2"]',
        '["example-needed==1,<2"]',
        '["example-needed>=1rc1"]',
        '["example-needed>=1."]',
        '["example-needed>=1\\n"]',
        '["-needed>=1"]',
        '[]\noptional-dependencies = {fast = ["x>=1"]}',
        '[]\ndynamic = ["dependencies"]',
    ],
)
def test_a_declaration_in_another_form_is_refused(tmp_path: Path, declared: str) -> None:
    """Refuse every form of a dependency that the statements about this package do not carry."""
    refused = (PROJECT, "runtime_dependencies_not_described", 2)
    assert _refusal(checkout(tmp_path / "project", declared)) == refused


def test_a_package_is_declared_once(tmp_path: Path) -> None:
    """Refuse a second declaration of the same package."""
    root = checkout(tmp_path / "project", '["example-needed>=1", "example-needed>=1,<2"]')
    assert _refusal(root) == (PROJECT, "runtime_dependency_repeated", 2)


@pytest.mark.parametrize(
    ("declared", "accepted", "refused"),
    [
        ("x>=1.2", ["1.2", "1.2.0", "1.10", "2"], ["1.1.9", "1", "0", "1.2rc1", "", "1.2\n"]),
        ("x>=1.2,<2", ["1.2", "1.99"], ["2", "2.0", "3", "1.1"]),
        ("x>=0,<0.1", ["0", "0.0.9"], ["0.1", "0.1.0"]),
        ("x==1.2", ["1.2", "1.2.0"], ["1.2.1", "1.1", "1"]),
    ],
)
def test_the_range_accepts_by_number(
    declared: str, accepted: list[str], refused: list[str]
) -> None:
    """Compare the numbers of a version and not its letters, and never accept another text."""
    dependency = requirement(declared)
    assert dependency.versions == declared.removeprefix("x")
    assert [one for one in (*accepted, *refused) if dependency.accepts(one)] == accepted


@pytest.mark.parametrize(
    ("lock", "code"),
    [
        ("packages = []\n", "runtime_dependency_not_pinned_once"),
        ("packages = [3]\n", "runtime_dependency_not_pinned_once"),
        (_entry() + _entry(), "runtime_dependency_not_pinned_once"),
        (_entry(version='version = "2.0"'), "pinned_version_outside_the_range"),
        (_entry(version=""), "pinned_version_outside_the_range"),
        (_entry(wheels=""), "pinned_wheel_not_selected"),
        (_entry(wheels="wheels = []"), "pinned_wheel_not_selected"),
        (_entry(wheels="wheels = [3]"), "pinned_wheel_not_selected"),
        (
            _entry(wheels="wheels = [{ url = 3, hashes = { sha256 = 3 } }]"),
            "pinned_wheel_not_selected",
        ),
        (_entry().replace("hashes", "digests"), "pinned_wheel_not_selected"),
        (_entry().replace("https", "http"), "pinned_wheel_not_selected"),
        (_entry().replace("pythonhosted", "example"), "pinned_wheel_not_selected"),
        (_entry().replace("py3-none-any", "cp313-cp313-linux_x86_64"), "pinned_wheel_not_selected"),
        (_entry().replace(hashlib.sha256(WHEEL).hexdigest(), "ab"), "pinned_wheel_not_selected"),
        (_entry(version='version = "1.3"'), "pinned_wheel_not_selected"),
        (_entry(version='version = "1.2rc1"'), "pinned_version_outside_the_range"),
        ("packages = 3\n", "input_without_its_table"),
        ("packages\n", "input_not_toml"),
    ],
)
def test_a_lock_that_does_not_pin_one_wheel_is_refused(
    tmp_path: Path, lock: str, code: str
) -> None:
    """Refuse a lock without one wheel for every platform, from the index, inside the range."""
    assert _refusal(checkout(tmp_path / "project", lock=lock)) == (LOCK, code, 2)


def test_an_unusable_project_file_is_refused(tmp_path: Path) -> None:
    """Tell a file that is not there from one that is no project."""
    assert _refusal(tmp_path) == (PROJECT, "input_unavailable", 3)
    for data, code in ((b"\xff", "input_not_toml"), (b"project = 3\n", "input_without_its_table")):
        (tmp_path / PROJECT).write_bytes(data)
        assert _refusal(tmp_path) == (PROJECT, code, 2)


def test_a_downloaded_wheel_is_compared_with_its_digest(tmp_path: Path) -> None:
    """Return a wheel only while its bytes are the pinned ones."""
    root = checkout(tmp_path / "project")
    with pytest.raises(DependencyRefusal, match="pinned_wheel_not_downloaded") as absent:
        locked_wheels(root)
    assert (absent.value.path, absent.value.exit_code) == (FILE, 3)
    (root / WHEELS).mkdir(parents=True)
    (root / WHEELS / FILE).write_bytes(WHEEL)
    assert locked_wheels(root) == (root / WHEELS / FILE,)
    (root / WHEELS / FILE).write_bytes(WHEEL + b".")
    with pytest.raises(DependencyRefusal, match="pinned_wheel_differs") as other:
        locked_wheels(root)
    assert (other.value.path, other.value.exit_code) == (FILE, 2)


def test_a_requirement_of_a_wheel_reads_like_a_declared_one() -> None:
    """Read the older spelling with parentheses that a build backend may write."""
    [declared] = declared_dependencies({"dependencies": ["example-needed>=1,<2"]})
    for spelled in ("example-needed (>=1,<2)", "example-needed<2,>=1", "example-needed(<2,>=1)"):
        assert requirement(spelled) == declared
    with pytest.raises(DependencyRefusal) as refused:
        requirement("example-needed", "METADATA")
    assert refused.value.path == "METADATA"


def test_a_refusal_crosses_from_one_process_to_another(tmp_path: Path) -> None:
    """Let a real process of a pool refuse a checkout."""
    with ProcessPoolExecutor(1) as pool, pytest.raises(DependencyRefusal) as refused:
        pool.submit(read_locked, tmp_path).result()
    assert (refused.value.path, refused.value.exit_code) == (PROJECT, 3)


def test_the_command_prints_the_list(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Print one line for each wheel, and put a refusal where nobody reads it as a line."""
    root = checkout(tmp_path / "project")
    output = io.StringIO()
    assert main(["--root", str(root)], output=output) == 0
    assert output.getvalue() == f"{hashlib.sha256(WHEEL).hexdigest()} {FILE} {HOST}{FILE}\n"
    assert main(["--root", str(tmp_path)], output=output) == 3
    assert main(["--root"], output=output) == 4
    assert main(["other"], output=output) == 4
    assert output.getvalue().count("\n") == 1
    assert capsys.readouterr().err.splitlines() == [
        "pyproject.toml: input_unavailable",
        "invocation: invalid_arguments",
        "invocation: invalid_arguments",
    ]


def test_the_command_runs_as_a_real_process(tmp_path: Path) -> None:
    """Run the program under coverage as the Makefile does, over this checkout and a refused one."""
    program = [sys.executable, "-m", "coverage", "run", "--branch", "--parallel-mode"]
    program += ["--source=tools", "tools/runtime_dependencies.py", "--root"]
    ran = subprocess.run(
        [*program, str(ROOT)], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert (ran.returncode, ran.stderr) == (0, "")
    assert len(ran.stdout.splitlines()) == len(RUNTIME_DEPENDENCIES)
    refused = checkout(tmp_path / "project", lock="packages = []\n")
    ran = subprocess.run(
        [*program, str(refused)], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert (ran.returncode, ran.stdout) == (2, "")
