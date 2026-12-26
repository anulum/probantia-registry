# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — OSV lock audit contract tests
"""Exercise the OSV audit with the installed scanner, on reports the scanner wrote, and through its command.

The scanner runs without network on a small local database that holds one published advisory, so its answer does not
change with the OSV service. An audit that passes, or that lists a finding, needs that service: ``make
dependency-audits`` runs it in every workflow that qualifies the locks, and here the same judgement is made on the
scanner's own reports.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from osv_audit import (
    CONFIGURATION,
    LOCKS,
    MAX_LOCK_BYTES,
    MAX_REPORT_BYTES,
    SCANNER,
    OsvFinding,
    OsvIssue,
    OsvReport,
    audit,
    audit_lock,
    judge_scan,
    main,
    pinned_packages,
    scanned_packages,
    scanner_command,
    scanner_environment,
)
from project_environment import environment_executable

SOURCE = Path(__file__).resolve().parents[1]
HASHED = " \\\n    --hash=sha256:" + "0" * 64 + "\n"
OLD = "old.txt"
#: The published advisory PYSEC-2019-217, reduced to the fields the scanner needs to match it.
ADVISORY = {
    "id": "PYSEC-2019-217",
    "modified": "2024-04-22T23:08:57Z",
    "published": "2019-04-07T00:29:00Z",
    "aliases": ["CVE-2019-10906"],
    "details": "In Pallets Jinja before 2.10.1, str.format_map allows a sandbox escape.",
    "affected": [
        {
            "package": {"name": "jinja2", "ecosystem": "PyPI", "purl": "pkg:pypi/jinja2"},
            "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "2.10.1"}]}],
            "versions": ["2.10"],
        }
    ],
}
Scans = tuple[Path, dict[str, tuple[int, bytes]]]


def _checkout(root: Path) -> Path:
    """Write a checkout with the real locks, the installed scanner and a lock that pins a vulnerable version."""
    (root / SCANNER).parent.mkdir(parents=True)
    (root / SCANNER).symlink_to(SOURCE / SCANNER)
    for lock in LOCKS:
        shutil.copyfile(SOURCE / lock, root / lock)
    (root / OLD).write_text(
        f"# old versions\nJinja2==2.10{HASHED}Requests==2.19.0{HASHED}zope.interface==8.1{HASHED}"
    )
    return root


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Supply a checkout of its own to a test that changes one."""
    return _checkout(tmp_path / "checkout")


@pytest.fixture(scope="module")
def scans(tmp_path_factory: pytest.TempPathFactory) -> Scans:
    """Run the installed scanner once on every lock, without network, with the one advisory as its database."""
    folder = tmp_path_factory.mktemp("osv")
    root = _checkout(folder / "checkout")
    database = folder / "cache/osv-scalibr/PyPI/all.zip"
    database.parent.mkdir(parents=True)
    with zipfile.ZipFile(database, "w") as archive:
        archive.writestr("PYSEC-2019-217.json", json.dumps(ADVISORY))
    written: dict[str, tuple[int, bytes]] = {}
    for lock in (*LOCKS, OLD):
        command = scanner_command(root, lock)
        command.insert(3, "--offline")
        result = subprocess.run(
            command,
            cwd=folder,
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": str(folder),
                "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY": str(folder / "cache"),
            },
            capture_output=True,
            timeout=300,
            check=False,
        )
        assert result.returncode in {0, 1}, result.stderr[-400:]
        written[lock] = result.returncode, result.stdout
    return root, written


def _pinned(root: Path, lock: str) -> set[tuple[str, str]]:
    pinned = pinned_packages(root, lock)
    assert isinstance(pinned, set)
    return pinned


def _judge(scans: Scans, lock: str, **changed: object) -> tuple[list[OsvIssue], list[OsvFinding]]:
    """Judge the scanner's own report of a lock, with its status or its text changed when the case says so."""
    root, written = scans
    status, output = written[lock]
    document = changed.get("document", output)
    return judge_scan(
        root,
        lock,
        _pinned(root, lock),
        int(str(changed.get("status", status))),
        document if isinstance(document, bytes) else json.dumps(document).encode(),
    )


@pytest.mark.parametrize("lock", LOCKS)
def test_the_scanner_reads_every_pinned_package_of_a_real_lock(scans: Scans, lock: str) -> None:
    """Accept the scanner's own clean report, which names exactly the packages the lock pins."""
    root, written = scans
    status, output = written[lock]
    assert status == 0
    assert scanned_packages(json.loads(output), root / lock) == (_pinned(root, lock), {})
    assert _judge(scans, lock) == ([], [])


def test_a_vulnerable_version_is_refused_with_its_identifier(scans: Scans) -> None:
    """Refuse the lock whose Jinja2 the advisory names, and name the package as the lock pins it."""
    assert scans[1][OLD][0] == 1
    assert _judge(scans, OLD) == (
        [OsvIssue(OLD, "known_vulnerability")],
        [OsvFinding(OLD, "jinja2", "2.10", ("PYSEC-2019-217",))],
    )


def test_only_well_formed_identifiers_reach_the_report(scans: Scans) -> None:
    """Keep the identifiers of the OSV form, sorted, and nothing else the report calls a vulnerability."""
    document = json.loads(scans[1][OLD][1])
    package = next(x for x in document["results"][0]["packages"] if x["vulnerabilities"])
    package["vulnerabilities"] += [
        {"id": "GHSA-abcd-efgh-ijkl"},
        {"id": "not an identifier"},
        {"id": 5},
        "GHSA-text-only-item",
    ]
    _, findings = _judge(scans, OLD, document=document)
    assert findings == [
        OsvFinding(OLD, "jinja2", "2.10", ("GHSA-abcd-efgh-ijkl", "PYSEC-2019-217"))
    ]


@pytest.mark.parametrize(
    "changed",
    [
        f"Jinja2==2.10{HASHED}Requests==2.19.0{HASHED}",
        f"Jinja2==2.10{HASHED}Requests==2.19.0{HASHED}zope.interface==8.1{HASHED}other==1.0{HASHED}",
        f"Jinja2==2.10{HASHED}Requests==2.19.1{HASHED}zope.interface==8.1{HASHED}",
    ],
    ids=["extra", "missing", "version"],
)
def test_a_scan_that_differs_from_the_lock_is_refused(
    scans: Scans, tmp_path: Path, changed: str
) -> None:
    """Refuse a report that names a package too many, too few or in another version than the lock now pins."""
    (tmp_path / OLD).write_text(changed)
    root, written = scans
    issues, _ = judge_scan(root, OLD, _pinned(tmp_path, OLD), *written[OLD])
    assert [issue.code for issue in issues] == ["scanned_packages_not_lock", "known_vulnerability"]


def test_a_status_that_contradicts_the_report_is_refused(scans: Scans) -> None:
    """Refuse a vulnerability status without findings, and findings with a clean status."""
    assert _judge(scans, LOCKS[0], status=1) == (
        [OsvIssue(LOCKS[0], "scanner_result_inconsistent")],
        [],
    )
    issues, findings = _judge(scans, OLD, status=0)
    assert [x.code for x in issues] == ["scanner_result_inconsistent", "known_vulnerability"]
    assert len(findings) == 1


@pytest.mark.parametrize("status", [2, 127, 128, -9])
def test_a_failed_scanner_is_unavailable_even_with_a_report(scans: Scans, status: int) -> None:
    """Treat every status but the two of a finished scan as unavailable, never as a pass."""
    assert _judge(scans, LOCKS[1], status=status) == (
        [OsvIssue(LOCKS[1], "scanner_failed", 3)],
        [],
    )


def _shapes(scans: Scans) -> list[object]:
    """Return the scanner's report with one thing changed in each, and two texts that are no JSON."""
    root, written = scans
    result = json.loads(written[LOCKS[1]][1])["results"][0]
    package = result["packages"][0]
    return [
        b"{",
        b"[" * 200_000,
        [],
        {"results": []},
        {"results": [result, result]},
        {"results": [5]},
        {"results": [{**result, "source": {"path": str(root / LOCKS[0]), "type": "lockfile"}}]},
        {"results": [{**result, "source": {**result["source"], "type": "sbom"}}]},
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
def test_a_report_without_the_selected_shape_is_refused(scans: Scans, index: int) -> None:
    """Refuse malformed, foreign-source or wrongly typed scanner reports."""
    assert _judge(scans, LOCKS[1], document=_shapes(scans)[index]) == (
        [OsvIssue(LOCKS[1], "scanner_report_not_selected")],
        [],
    )


def test_a_report_is_read_up_to_the_size_bound(scans: Scans) -> None:
    """Accept a sound report filled with spaces up to the bound, and refuse one more byte."""
    output = scans[1][LOCKS[1]][1]
    assert _judge(scans, LOCKS[1], document=output.ljust(MAX_REPORT_BYTES)) == ([], [])
    refused = [OsvIssue(LOCKS[1], "scanner_report_not_selected")]
    assert _judge(scans, LOCKS[1], document=output.ljust(MAX_REPORT_BYTES + 1)) == (refused, [])


def test_a_scan_without_the_service_is_unavailable(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Launch the installed scanner behind a proxy address of this machine where nothing listens."""
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    assert audit_lock(checkout, LOCKS[1]) == (
        [OsvIssue(LOCKS[1], "scanner_failed", 3)],
        len(_pinned(SOURCE, LOCKS[1])),
        [],
    )


def test_an_audit_reads_every_lock_and_needs_the_installed_scanner(checkout: Path) -> None:
    """Count the packages of every lock, and report a scanner that cannot start as unavailable."""
    (checkout / SCANNER).unlink()
    assert audit(checkout).as_dict() == {
        "gate": "osv_audit",
        "scope": "hash_pinned_locks",
        "status": "unavailable",
        "packages": {lock: len(_pinned(SOURCE, lock)) for lock in LOCKS},
        "findings": [],
        "reasons": [{"path": lock, "code": "scanner_unavailable"} for lock in LOCKS],
    }
    assert len(_pinned(SOURCE, "requirements-dev.txt")) > 50


def test_the_scan_command_and_environment_leave_nothing_to_choose(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Replace the scanner's configuration by an empty one and withhold its own variables, and only those.

    The one variable the scanner has names the database of a scan without the service, which an audit never makes, so
    no result of an audit could show that it was withheld.
    """
    monkeypatch.setenv("OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY", "/elsewhere")
    assert scanner_environment() == {
        key: value
        for key, value in os.environ.items()
        if key != "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY"
    }
    command = scanner_command(SOURCE, LOCKS[0])
    assert command[0] == str(SOURCE / SCANNER)
    assert command[3:8] == [
        "--config=/dev/null",
        "--no-resolve",
        "--all-packages",
        "--all-vulns",
        "--format",
    ]


@pytest.mark.parametrize("kind", ["file", "dangling_link"])
def test_a_scanner_configuration_in_the_root_is_refused_before_scanning(
    checkout: Path, kind: str
) -> None:
    """Refuse an ignore-list carrier in the root without reading a lock."""
    configuration = checkout / CONFIGURATION
    if kind == "file":
        configuration.write_text('[[IgnoredVulns]]\nid = "PYSEC-2026-1"\n')
    else:
        configuration.symlink_to(checkout / "absent")
    assert audit(checkout) == OsvReport((OsvIssue(CONFIGURATION, "osv_configuration_refused"),))


@pytest.mark.parametrize(
    ("content", "code", "exit_code"),
    [
        (None, "lock_unavailable", 3),
        ("link", "lock_link_refused", 2),
        (b"\xff\xfe", "lock_not_utf8", 2),
        (b"# only a comment\n\n    # via nothing\n", "lock_without_packages", 2),
        (b"-e .\n", "lock_line_not_selected", 2),
        (b"package>=1.0 \\\n", "lock_line_not_selected", 2),
        (b'package==1.0 ; python_version < "3.14" \\\n', "lock_line_not_selected", 2),
        (b"package==1.0\n", "lock_line_not_selected", 2),
        (b"#" * (MAX_LOCK_BYTES + 1), "lock_too_large", 2),
    ],
    ids=["absent", "link", "text", "empty", "editable", "range", "marker", "no-hash", "size"],
)
def test_an_unselected_lock_is_refused_before_scanning(
    checkout: Path, content: str | bytes | None, code: str, exit_code: int
) -> None:
    """Refuse missing, linked, undecodable, empty, oversized and unselected locks without a scan."""
    (checkout / SCANNER).unlink()
    lock = checkout / LOCKS[1]
    lock.unlink()
    if content == "link":
        lock.symlink_to(checkout / LOCKS[0])
    elif isinstance(content, bytes):
        lock.write_bytes(content)
    assert audit_lock(checkout, LOCKS[1]) == ([OsvIssue(LOCKS[1], code, exit_code)], 0, [])


def test_a_lock_is_read_up_to_the_size_bound(tmp_path: Path) -> None:
    """Read a lock of exactly the largest size."""
    line = f"package==1.0{HASHED}"
    (tmp_path / "lock.txt").write_text(line + "#" * (MAX_LOCK_BYTES - len(line)))
    assert pinned_packages(tmp_path, "lock.txt") == {("package", "1.0")}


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


def test_the_command_line_entry_point_reports_through_the_process_status(tmp_path: Path) -> None:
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
            str(tmp_path),
            "--json",
        ],
        cwd=SOURCE,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 3, result.stderr
    assert json.loads(result.stdout)["reasons"] == [
        {"path": lock, "code": "lock_unavailable"} for lock in LOCKS
    ]


def test_public_cli_results_and_report_failures(tmp_path: Path) -> None:
    """Exercise JSON and plain reports, parsing results and unusable report streams."""
    root = tmp_path / "checkout"
    root.mkdir()
    (root / CONFIGURATION).touch()
    output = io.StringIO()
    assert main(["--root", str(root), "--json"], stdout=output) == 2
    assert json.loads(output.getvalue())["status"] == "refused"
    plain = io.StringIO()
    assert main(["--root", str(root)], stdout=plain) == 2
    assert plain.getvalue() == "OSV audit of the locks: refused\n"
    assert main(["--help"], stdout=io.StringIO()) == 0
    assert main(["--unknown"], stdout=io.StringIO()) == 4
    closed = io.StringIO()
    closed.close()
    assert main(["--root", str(root)], stdout=closed) == 3
    file = tmp_path / "readonly"
    file.write_text("preserved")
    with file.open() as readonly:
        assert main(["--root", str(root)], stdout=readonly) == 3
    assert file.read_text() == "preserved"


def test_a_report_without_a_reason_is_a_pass_and_lists_its_findings_otherwise() -> None:
    """Give the state of the whole audit from its reasons."""
    assert OsvReport((), {LOCKS[0]: 3}).as_dict() == {
        "gate": "osv_audit",
        "scope": "hash_pinned_locks",
        "status": "pass",
        "packages": {LOCKS[0]: 3},
        "findings": [],
        "reasons": [],
    }
    refused = OsvReport(
        (OsvIssue(OLD, "known_vulnerability"),),
        {OLD: 3},
        (OsvFinding(OLD, "jinja2", "2.10", ("PYSEC-2019-217",)),),
    )
    assert refused.exit_code == 2
    assert refused.as_dict()["findings"] == [
        {
            "lock": OLD,
            "package": "jinja2",
            "version": "2.10",
            "identifiers": ["PYSEC-2019-217"],
        }
    ]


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
