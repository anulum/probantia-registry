# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — OSV lock audit contract tests
"""Exercise the OSV audit with a scripted scanner, the real scanner offline, and its CLI."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import osv_audit
from osv_audit import LOCKS, audit, main, pinned_packages, scanned_packages, scanner_command
from project_environment import environment_executable

SOURCE = Path(__file__).resolve().parents[1]
FAKE = """#!{python}
import json, os, sys, time
from pathlib import Path
here = Path(__file__).resolve().parent
lock = Path(sys.argv[-1].split(":", 1)[1]).name
with (here / "calls.jsonl").open("a") as calls:
    calls.write(json.dumps({{"argv": sys.argv[1:], "osv": sorted(k for k in os.environ if k.startswith("OSV_"))}}) + "\\n")
step = json.loads((here / "plan.json").read_text())[lock]
time.sleep(step.get("sleep", 0))
sys.stdout.write(step["stdout"])
sys.exit(step["status"])
"""


def _report(root: Path, lock: str, packages: list[tuple[str, str, list[object]]]) -> str:
    return json.dumps(
        {
            "results": [
                {
                    "source": {"path": str(root / lock), "type": "lockfile"},
                    "packages": [
                        {
                            "package": {"name": name, "version": version, "ecosystem": "PyPI"},
                            "vulnerabilities": vulnerabilities,
                        }
                        for name, version, vulnerabilities in packages
                    ],
                }
            ],
            "experimental_config": {"licenses": {"summary": False, "allowlist": None}},
        }
    )


def _clean(root: Path, lock: str) -> list[tuple[str, str, list[object]]]:
    pinned = pinned_packages(root, lock)
    assert isinstance(pinned, set)
    return [(name, version, []) for name, version in sorted(pinned)]


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Supply the real locks and a scripted scanner that reports every pinned package clean."""
    root = tmp_path / "checkout"
    scanner = root / osv_audit.SCANNER
    scanner.parent.mkdir(parents=True)
    for lock in LOCKS:
        shutil.copyfile(SOURCE / lock, root / lock)
    scanner.write_text(FAKE.format(python=sys.executable))
    scanner.chmod(0o755)
    _plan(
        root,
        {lock: {"status": 0, "stdout": _report(root, lock, _clean(root, lock))} for lock in LOCKS},
    )
    return root


def _plan(root: Path, plan: dict[str, dict[str, object]]) -> None:
    (root / osv_audit.SCANNER).parent.joinpath("plan.json").write_text(json.dumps(plan))


def _step(root: Path, lock: str, **step: object) -> None:
    path = (root / osv_audit.SCANNER).parent / "plan.json"
    plan = json.loads(path.read_text())
    plan[lock] = step
    path.write_text(json.dumps(plan))


def _calls(root: Path) -> list[dict[str, object]]:
    path = (root / osv_audit.SCANNER).parent / "calls.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def _codes(root: Path) -> tuple[int, set[str]]:
    report = audit(root)
    return report.exit_code, {issue.code for issue in report.reasons}


def test_every_pinned_package_scanned_clean_passes_with_the_exact_command(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pass a complete clean scan, launched exactly once per lock without OSV variables."""
    monkeypatch.setenv("OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY", "/elsewhere")
    report = audit(checkout)
    assert report.exit_code == 0, report.as_dict()
    counts = {lock: len(_clean(checkout, lock)) for lock in LOCKS}
    assert report.as_dict() == {
        "gate": "osv_audit",
        "scope": "hash_pinned_locks",
        "status": "pass",
        "packages": counts,
        "findings": [],
        "reasons": [],
    }
    assert counts["requirements-dev.txt"] > 50
    calls = _calls(checkout)
    assert [call["argv"] for call in calls] == [scanner_command(checkout, x)[1:] for x in LOCKS]
    assert all(call["osv"] == [] for call in calls)
    assert scanner_command(checkout, LOCKS[0])[3:8] == [
        "--config=/dev/null",
        "--no-resolve",
        "--all-packages",
        "--all-vulns",
        "--format",
    ]


def test_a_known_vulnerability_is_refused_with_its_well_formed_identifiers(
    checkout: Path,
) -> None:
    """Refuse a reported vulnerability and keep only identifiers of the OSV form."""
    lock = LOCKS[0]
    packages = _clean(checkout, lock)
    name, version, _ = packages[0]
    vulnerabilities: list[object] = [
        {"id": "PYSEC-2026-1"},
        {"id": "GHSA-abcd-efgh-ijkl"},
        {"id": "not an identifier"},
        {"id": 5},
        "GHSA-text-only-item",
    ]
    packages[0] = (name, version, vulnerabilities)
    _step(checkout, lock, status=1, stdout=_report(checkout, lock, packages))
    report = audit(checkout)
    assert (report.exit_code, {x.code for x in report.reasons}) == (2, {"known_vulnerability"})
    assert report.as_dict()["findings"] == [
        {
            "lock": lock,
            "package": name,
            "version": version,
            "identifiers": ["GHSA-abcd-efgh-ijkl", "PYSEC-2026-1"],
        }
    ]
    assert report.as_dict()["status"] == "refused"


@pytest.mark.parametrize("change", ["missing", "extra", "version"])
def test_a_scan_that_differs_from_the_lock_is_refused(checkout: Path, change: str) -> None:
    """Refuse a scan that dropped, added or re-versioned a pinned package."""
    lock = LOCKS[0]
    packages = _clean(checkout, lock)
    if change == "missing":
        packages.pop()
    elif change == "extra":
        packages.append(("unpinned-package", "1.0", []))
    else:
        packages[0] = (packages[0][0], packages[0][1] + ".post9", [])
    _step(checkout, lock, status=0, stdout=_report(checkout, lock, packages))
    assert _codes(checkout) == (2, {"scanned_packages_not_lock"})


def test_a_status_that_contradicts_the_report_is_refused(checkout: Path) -> None:
    """Refuse a vulnerability status without findings, and findings with a clean status."""
    lock = LOCKS[0]
    _step(checkout, lock, status=1, stdout=_report(checkout, lock, _clean(checkout, lock)))
    assert _codes(checkout) == (2, {"scanner_result_inconsistent"})
    packages = _clean(checkout, lock)
    packages[0] = (packages[0][0], packages[0][1], [{"id": "PYSEC-2026-2"}])
    _step(checkout, lock, status=0, stdout=_report(checkout, lock, packages))
    assert _codes(checkout) == (2, {"scanner_result_inconsistent", "known_vulnerability"})


@pytest.mark.parametrize("status", [2, 127, 128])
def test_a_failed_scanner_is_unavailable_even_with_a_report(checkout: Path, status: int) -> None:
    """Treat network, configuration and empty-input failures as unavailable, never as a pass."""
    lock = LOCKS[1]
    _step(checkout, lock, status=status, stdout=_report(checkout, lock, _clean(checkout, lock)))
    assert _codes(checkout) == (3, {"scanner_failed"})


def _shapes(root: Path) -> list[object]:
    lock = LOCKS[1]
    good = json.loads(_report(root, lock, _clean(root, lock)))
    result = good["results"][0]
    package = result["packages"][0]
    return [
        "{",
        "[" * 200_000,
        [],
        {"results": []},
        {"results": [result, result]},
        {"results": [5]},
        {"results": [{**result, "source": {"path": str(root / LOCKS[0]), "type": "lockfile"}}]},
        {"results": [{**result, "source": {"path": str(root / lock), "type": "sbom"}}]},
        {"results": [{**result, "packages": {}}]},
        {"results": [{**result, "packages": [5]}]},
        {"results": [{**result, "packages": [{"vulnerabilities": []}]}]},
        {"results": [{**result, "packages": [{**package, "vulnerabilities": {}}]}]},
        *(
            {
                "results": [
                    {**result, "packages": [{**package, "package": {**package["package"], **x}}]}
                ]
            }
            for x in ({"ecosystem": "npm"}, {"name": 5}, {"version": 5})
        ),
    ]


@pytest.mark.parametrize("index", range(15))
def test_a_report_without_the_selected_shape_is_refused(checkout: Path, index: int) -> None:
    """Refuse malformed, foreign-source or wrongly typed scanner reports."""
    shape = _shapes(checkout)[index]
    text = shape if isinstance(shape, str) else json.dumps(shape)
    _step(checkout, LOCKS[1], status=0, stdout=text)
    assert _codes(checkout) == (2, {"scanner_report_not_selected"})


def test_an_oversized_report_is_refused(checkout: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse a report above the size bound before decoding it."""
    monkeypatch.setattr(osv_audit, "MAX_REPORT_BYTES", 10)
    assert _codes(checkout) == (2, {"scanner_report_not_selected"})


def test_a_missing_or_stalled_scanner_is_unavailable(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Report a scanner that cannot start or does not finish as unavailable."""
    _step(checkout, LOCKS[1], status=0, stdout="", sleep=5)
    monkeypatch.setattr(osv_audit, "TIMEOUT_SECONDS", 0.5)
    assert _codes(checkout) == (3, {"scanner_unavailable"})
    (checkout / osv_audit.SCANNER).unlink()
    assert _codes(checkout) == (3, {"scanner_unavailable"})


@pytest.mark.parametrize("kind", ["file", "dangling_link"])
def test_a_scanner_configuration_in_the_root_is_refused_before_scanning(
    checkout: Path, kind: str
) -> None:
    """Refuse an ignore-list carrier in the root without launching the scanner."""
    configuration = checkout / osv_audit.CONFIGURATION
    if kind == "file":
        configuration.write_text('[[IgnoredVulns]]\nid = "PYSEC-2026-1"\n')
    else:
        configuration.symlink_to(checkout / "absent")
    assert _codes(checkout) == (2, {"osv_configuration_refused"})
    assert _calls(checkout) == []


@pytest.mark.parametrize(
    ("content", "code", "exit_code"),
    [
        (None, "lock_unavailable", 3),
        ("link", "lock_link_refused", 2),
        (b"\xff\xfe", "lock_not_utf8", 2),
        ("# only a comment\n\n    # via nothing\n", "lock_without_packages", 2),
        ("-e .\n", "lock_line_not_selected", 2),
        ("package>=1.0 \\\n", "lock_line_not_selected", 2),
        ('package==1.0 ; python_version < "3.14" \\\n', "lock_line_not_selected", 2),
        ("package==1.0\n", "lock_line_not_selected", 2),
    ],
)
def test_an_unselected_lock_is_refused_before_scanning(
    checkout: Path, content: str | bytes | None, code: str, exit_code: int
) -> None:
    """Refuse missing, linked, undecodable, empty and unselected lock lines."""
    lock = checkout / LOCKS[1]
    lock.unlink()
    if content == "link":
        lock.symlink_to(checkout / LOCKS[0])
    elif isinstance(content, bytes):
        lock.write_bytes(content)
    elif content is not None:
        lock.write_text(content)
    assert _codes(checkout) == (exit_code, {code})
    assert len(_calls(checkout)) == len(LOCKS) - 1


def test_an_oversized_lock_is_refused(checkout: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse a lock above the size bound."""
    monkeypatch.setattr(osv_audit, "MAX_LOCK_BYTES", 10)
    assert _codes(checkout) == (2, {"lock_too_large"})


def test_pinned_names_are_normalised_like_the_scanner(tmp_path: Path) -> None:
    """Compare names in normalised form, as the scanner reports them."""
    (tmp_path / "lock.txt").write_text(
        "# header\nAst_Serialize==0.13.1 \\\n    --hash=sha256:"
        + "0" * 64
        + "\nzope.interface==8.1 \\\n"
    )
    assert pinned_packages(tmp_path, "lock.txt") == {
        ("ast-serialize", "0.13.1"),
        ("zope-interface", "8.1"),
    }


@pytest.mark.parametrize("lock", [*LOCKS, "synthetic"])
def test_the_real_scanner_parses_every_pinned_package_offline(tmp_path: Path, lock: str) -> None:
    """Prove with the installed scanner, without network, that each lock is parsed completely."""
    root = SOURCE
    if lock == "synthetic":
        root = tmp_path / "synthetic"
        root.mkdir()
        hashed = " \\\n    --hash=sha256:" + "0" * 64 + "\n"
        (root / lock).write_text(
            "# synthetic\nJinja2==2.10"
            + hashed
            + "Requests==2.19.0"
            + hashed
            + "zope.interface==8.1"
            + hashed
        )
    command = scanner_command(root, lock)
    command[0] = str(SOURCE / osv_audit.SCANNER)
    command.insert(3, "--offline")
    cache = tmp_path / "cache"
    result = subprocess.run(
        command,
        cwd=tmp_path,
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(tmp_path),
            "XDG_CACHE_HOME": str(cache),
            "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY": str(cache),
        },
        capture_output=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 127, result.stderr[-400:]
    parsed = scanned_packages(json.loads(result.stdout), root / lock)
    assert parsed is not None
    assert parsed == (pinned_packages(root, lock), {})


def test_dependency_audits_verify_the_scanner_before_running_it() -> None:
    """Order the native identity check before the OSV audit in the public Make target."""
    result = subprocess.run(
        ["make", "-n", "dependency-audits"],
        cwd=SOURCE,
        text=True,
        capture_output=True,
        timeout=300,
        check=True,
    )
    lines = result.stdout.splitlines()
    python = environment_executable("python")
    verify = lines.index(f"{python} tools/bootstrap_native_tools.py --root . --json")
    assert lines.index(f"{python} tools/osv_audit.py --root . --json") > verify


def test_the_command_line_entry_point_reports_through_the_process_status(checkout: Path) -> None:
    """Run the tool as a script, as the Make target does, and read its status and report."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--parallel-mode",
            "--branch",
            "--source=tools",
            str(SOURCE / "tools/osv_audit.py"),
            "--root",
            str(checkout),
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


def test_public_cli_results_and_report_failures(checkout: Path, tmp_path: Path) -> None:
    """Exercise JSON and plain reports, parsing results and unusable report streams."""
    output = io.StringIO()
    assert main(["--root", str(checkout), "--json"], stdout=output) == 0
    assert json.loads(output.getvalue())["status"] == "pass"
    plain = io.StringIO()
    assert main(["--root", str(checkout)], stdout=plain) == 0
    assert plain.getvalue() == "OSV audit of the locks: pass\n"
    assert main(["--help"], stdout=io.StringIO()) == 0
    assert main(["--unknown"], stdout=io.StringIO()) == 4
    closed = io.StringIO()
    closed.close()
    assert main(["--root", str(checkout)], stdout=closed) == 3
    file = tmp_path / "readonly"
    file.write_text("preserved")
    with file.open() as readonly:
        assert main(["--root", str(checkout)], stdout=readonly) == 3
    assert file.read_text() == "preserved"


@pytest.mark.parametrize("value", ["bad\0root", "\ud800"])
def test_an_invalid_root_is_refused_before_any_scan(value: str) -> None:
    """Classify an unusable root as an invalid invocation in both report forms."""
    assert audit(Path(value)).as_dict()["reasons"] == [
        {"path": "invocation", "code": "invalid_root"}
    ]
    output = io.StringIO()
    assert main(["--root", value, "--json"], stdout=output) == 4
    assert json.loads(output.getvalue())["status"] == "invalid"
    plain = io.StringIO()
    assert main(["--root", value], stdout=plain) == 4
    assert plain.getvalue() == "OSV audit of the locks: invalid\n"
