# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — OSV audit of the hash-pinned locks
"""Audit every pinned package of the hash-pinned locks against the OSV database.

The selected osv-scanner executable queries the OSV service for each lock. The audit passes only
when the scanner parsed exactly the packages the lock pins and reported no known vulnerability.
No ignore file is read: the scanner's configuration is replaced by an empty one, and a
configuration file in the repository root is refused.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from command_runner import ChildUnavailableError, run_child
from process_exit import run_main

LOCKS = (
    "requirements-dev.txt",
    "requirements-rejection.txt",
    "requirements-diffoscope.txt",
    "requirements-fuzz.txt",
)
SCANNER = ".tool-cache/native/bin/osv-scanner"
CONFIGURATION = "osv-scanner.toml"
MAX_LOCK_BYTES = 1_048_576
MAX_REPORT_BYTES = 33_554_432
TIMEOUT_SECONDS = 120.0
#: osv-scanner 2.x: 0 means no vulnerability, 1 means at least one; every other status is a failure.
NO_VULNERABILITY, VULNERABILITY = 0, 1
_REQUIREMENT = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9.!+_-]+) \\")
_IDENTIFIER = re.compile(r"[A-Z][A-Z0-9]*-[A-Za-z0-9._:-]{1,64}")


@dataclass(frozen=True)
class OsvIssue:
    """Describe one audit failure with fixed text.

    Parameters
    ----------
    path : str
        Repository-relative lock or file name.
    code : str
        Authored diagnostic identifier.
    exit_code : int
        Refusal (2), unavailable input or scanner (3), or invalid invocation (4).
    """

    path: str
    code: str
    exit_code: int = 2


@dataclass(frozen=True)
class OsvFinding:
    """Name one pinned package with known vulnerabilities.

    Parameters
    ----------
    lock : str
        Lock that pins the package.
    package : str
        Normalised package name, as the lock pins it.
    version : str
        Pinned version.
    identifiers : tuple of str
        Vulnerability identifiers that match the OSV identifier form.
    """

    lock: str
    package: str
    version: str
    identifiers: tuple[str, ...]


@dataclass(frozen=True)
class OsvReport:
    """Report the audit of every selected lock.

    Parameters
    ----------
    reasons : tuple of OsvIssue
        Every failure found.
    packages : dict of str to int
        Number of pinned packages scanned per lock.
    findings : tuple of OsvFinding
        Pinned packages with known vulnerabilities.
    """

    reasons: tuple[OsvIssue, ...]
    packages: dict[str, int] = field(default_factory=dict)
    findings: tuple[OsvFinding, ...] = ()

    @property
    def exit_code(self) -> int:
        """Return invocation, availability, refusal, then success precedence."""
        return max((issue.exit_code for issue in self.reasons), default=0)

    def as_dict(self) -> dict[str, object]:
        """Return a deterministic report of the scanned locks and their findings."""
        return {
            "gate": "osv_audit",
            "scope": "hash_pinned_locks",
            "status": {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[self.exit_code],
            "packages": dict(sorted(self.packages.items())),
            "findings": [
                {
                    "lock": item.lock,
                    "package": item.package,
                    "version": item.version,
                    "identifiers": list(item.identifiers),
                }
                for item in self.findings
            ],
            "reasons": [{"path": issue.path, "code": issue.code} for issue in self.reasons],
        }


def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def pinned_packages(root: Path, lock: str) -> set[tuple[str, str]] | OsvIssue:
    """Return the normalised name and version of every package a lock pins.

    Parameters
    ----------
    root : pathlib.Path
        Repository root.
    lock : str
        Repository-relative lock name.

    Returns
    -------
    set of tuple of str and str, or OsvIssue
        The pinned packages; or the refusal of a linked, oversized, undecodable or unselected lock.
    """
    path = root / lock
    if path.is_symlink():
        return OsvIssue(lock, "lock_link_refused")
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_LOCK_BYTES + 1)
    except OSError:
        return OsvIssue(lock, "lock_unavailable", 3)
    if len(data) > MAX_LOCK_BYTES:
        return OsvIssue(lock, "lock_too_large")
    try:
        lines = data.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return OsvIssue(lock, "lock_not_utf8")
    packages: set[tuple[str, str]] = set()
    for line in lines:
        if not line or line.startswith(("#", " ")):
            continue
        match = _REQUIREMENT.fullmatch(line)
        if match is None:
            return OsvIssue(lock, "lock_line_not_selected")
        packages.add((_normalise(match[1]), match[2]))
    if not packages:
        return OsvIssue(lock, "lock_without_packages")
    return packages


def scanner_command(root: Path, lock: str) -> list[str]:
    """Return the exact osv-scanner invocation for one lock.

    Parameters
    ----------
    root : pathlib.Path
        Repository root.
    lock : str
        Repository-relative lock name.

    Returns
    -------
    list of str
        The argument vector: no ignore file (an empty configuration), no transitive resolution,
        every package and every vulnerability in the JSON report.
    """
    return [
        str(root / SCANNER),
        "scan",
        "source",
        "--config=/dev/null",
        "--no-resolve",
        "--all-packages",
        "--all-vulns",
        "--format",
        "json",
        "--lockfile",
        "requirements.txt:" + str(root / lock),
    ]


def scanned_packages(
    report: object, path: Path
) -> tuple[set[tuple[str, str]], dict[tuple[str, str], tuple[str, ...]]] | None:
    """Return the packages and vulnerabilities of a scanner report for one lock.

    Parameters
    ----------
    report : object
        Decoded JSON report.
    path : pathlib.Path
        Absolute lock path the report must name as its only source.

    Returns
    -------
    tuple, or None
        The scanned packages and, per vulnerable package, its well-formed identifiers; None when
        the report does not have the selected shape.
    """
    results = report.get("results") if isinstance(report, dict) else None
    if not isinstance(results, list) or len(results) != 1 or not isinstance(results[0], dict):
        return None
    source, packages = results[0].get("source"), results[0].get("packages")
    if source != {"path": str(path), "type": "lockfile"} or not isinstance(packages, list):
        return None
    scanned: set[tuple[str, str]] = set()
    vulnerable: dict[tuple[str, str], tuple[str, ...]] = {}
    for entry in packages:
        package = entry.get("package") if isinstance(entry, dict) else None
        vulnerabilities = entry.get("vulnerabilities", []) if isinstance(entry, dict) else None
        if (
            not isinstance(package, dict)
            or package.get("ecosystem") != "PyPI"
            or not isinstance(package.get("name"), str)
            or not isinstance(package.get("version"), str)
            or not isinstance(vulnerabilities, list)
        ):
            return None
        key = (_normalise(package["name"]), package["version"])
        scanned.add(key)
        if vulnerabilities:
            identifiers = {
                item["id"]
                for item in vulnerabilities
                if isinstance(item, dict)
                and isinstance(item.get("id"), str)
                and _IDENTIFIER.fullmatch(item["id"])
            }
            vulnerable[key] = tuple(sorted(identifiers))
    return scanned, vulnerable


def scanner_environment() -> dict[str, str]:
    """Return the process environment without the scanner's own variables, which could name another database or service.

    Returns
    -------
    dict of str to str
        The environment of every scan.
    """
    return {key: value for key, value in os.environ.items() if not key.startswith("OSV_")}


def audit_lock(root: Path, lock: str) -> tuple[list[OsvIssue], int, list[OsvFinding]]:
    """Scan one lock and compare the scan with the lock.

    Parameters
    ----------
    root : pathlib.Path
        Repository root.
    lock : str
        Repository-relative lock name.

    Returns
    -------
    tuple
        The failures, the number of pinned packages, and the vulnerable packages.
    """
    pinned = pinned_packages(root, lock)
    if isinstance(pinned, OsvIssue):
        return [pinned], 0, []
    try:
        status, output = run_child(
            scanner_command(root, lock),
            cwd=root,
            timeout=TIMEOUT_SECONDS,
            environment=scanner_environment(),
        )
    except ChildUnavailableError:
        return [OsvIssue(lock, "scanner_unavailable", 3)], len(pinned), []
    issues, findings = judge_scan(root, lock, pinned, status, output)
    return issues, len(pinned), findings


def judge_scan(
    root: Path, lock: str, pinned: set[tuple[str, str]], status: int, output: bytes
) -> tuple[list[OsvIssue], list[OsvFinding]]:
    """Compare what the scanner ended with and wrote with the packages the lock pins.

    Parameters
    ----------
    root : pathlib.Path
        Repository root.
    lock : str
        Repository-relative lock name.
    pinned : set of tuple of str and str
        The packages ``pinned_packages`` read from the lock.
    status : int
        The scanner's exit status.
    output : bytes
        The scanner's standard output.

    Returns
    -------
    tuple
        The failures and the vulnerable packages.
    """
    if status not in {NO_VULNERABILITY, VULNERABILITY}:
        return [OsvIssue(lock, "scanner_failed", 3)], []
    try:
        if len(output) > MAX_REPORT_BYTES:
            raise ValueError("oversized report")
        parsed = scanned_packages(json.loads(output), root / lock)
    except (ValueError, RecursionError):
        parsed = None
    if parsed is None:
        return [OsvIssue(lock, "scanner_report_not_selected")], []
    scanned, vulnerable = parsed
    issues: list[OsvIssue] = []
    if scanned != pinned:
        issues.append(OsvIssue(lock, "scanned_packages_not_lock"))
    if bool(vulnerable) != (status == VULNERABILITY):
        issues.append(OsvIssue(lock, "scanner_result_inconsistent"))
    findings = [
        OsvFinding(lock, name, version, vulnerable[(name, version)])
        for name, version in sorted(vulnerable)
    ]
    if findings:
        issues.append(OsvIssue(lock, "known_vulnerability"))
    return issues, findings


def audit(root: Path) -> OsvReport:
    """Audit every selected lock of a checkout.

    Parameters
    ----------
    root : pathlib.Path
        Repository root holding the locks and the installed scanner.

    Returns
    -------
    OsvReport
        Failures, package counts and findings. A configuration file in the root is refused before
        any scan, because the scanner would otherwise read its ignore list.
    """
    try:
        str(root).encode("utf-8")
        if "\0" in str(root):
            raise ValueError("invalid root")
    except ValueError:
        return OsvReport((OsvIssue("invocation", "invalid_root", 4),))
    if (root / CONFIGURATION).exists() or (root / CONFIGURATION).is_symlink():
        return OsvReport((OsvIssue(CONFIGURATION, "osv_configuration_refused"),))
    reasons: list[OsvIssue] = []
    counts: dict[str, int] = {}
    findings: list[OsvFinding] = []
    for lock in LOCKS:
        issues, count, found = audit_lock(root, lock)
        reasons.extend(issues)
        counts[lock] = count
        findings.extend(found)
    return OsvReport(tuple(reasons), counts, tuple(findings))


def main(argv: list[str] | None = None, *, stdout: TextIO | None = None) -> int:
    """Run the OSV audit with a bounded JSON or one-line report.

    Parameters
    ----------
    argv : list of str or None
        Explicit command arguments; None reads process arguments.
    stdout : typing.TextIO or None
        Caller report stream; None uses the process standard output.

    Returns
    -------
    int
        Zero only when every lock was scanned completely without a known vulnerability; 2 for a
        refusal, 3 for an unavailable lock or scanner, 4 for an invalid invocation.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 4
    report = audit(args.root.absolute())
    document = report.as_dict()
    text = (
        json.dumps(document, indent=2, ensure_ascii=True)
        if args.json
        else "OSV audit of the locks: " + str(document["status"])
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
