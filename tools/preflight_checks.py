# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — preflight orchestration
"""Run only maintained finite commands and retain their actual scoped outcomes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from check_repository_metadata import REPOSITORY_NAME
from command_runner import ChildUnavailableError, run_child
from process_exit import run_main
from project_environment import selected_command
from repository_policy import (
    DIRECTORIES,
    PUBLIC_PATHS,
    InventoryIssue,
    admit_root,
    changelog_fragments,
    read_inventory_input,
)

PYTHON = ".venv/bin/python"
#: Seconds after which a check counts as hanging. It is no measure of speed: a loaded machine takes many times
#: longer than an idle one, and a sound check must not be stopped on it.
LIMIT = 7200


@dataclass(frozen=True)
class Check:
    """Select one maintained command without using received executable names.

    Parameters
    ----------
    name : str
        Stable check identifier.
    command : tuple of str
        Source-selected command and arguments.
    gate : str or None
        Exact JSON guard identifier, or None for a native exit-only command.
    """

    name: str
    command: tuple[str, ...]
    gate: str | None = None


CHECKS = (
    Check(
        "repository-metadata",
        (PYTHON, "tools/check_repository_metadata.py", "--json"),
        "repository_metadata",
    ),
    Check(
        "source-provenance",
        (PYTHON, "tools/check_source_provenance.py", "--json"),
        "source_provenance",
    ),
    Check(
        "workflow-policy",
        (PYTHON, "tools/check_workflow_policy.py", "--json"),
        "workflow_policy",
    ),
    Check(
        "dependency-alignment",
        (PYTHON, "tools/check_dependency_alignment.py", "--json"),
        "dependency_alignment",
    ),
    Check("native-tools", (PYTHON, "tools/bootstrap_native_tools.py", "--json"), "native_tools"),
    Check(
        "repository-inventory",
        (PYTHON, "tools/check_repository_inventory.py", "--json"),
        "repository_inventory",
    ),
    Check("release-version", (PYTHON, "tools/release_check.py", "version"), "release_check"),
    Check("api-diff", (PYTHON, "tools/api_diff.py", "--json"), "api_diff"),
    Check("ruff", (".venv/bin/ruff", "check", "src", "tools", "tests", "benchmarks")),
    Check(
        "format",
        (".venv/bin/ruff", "format", "--check", "src", "tools", "tests", "benchmarks"),
    ),
    Check("mypy", (".venv/bin/mypy", "--strict", "src", "tools", "tests", "benchmarks")),
    Check("reuse", (".venv/bin/reuse", "--no-multiprocessing", "lint")),
    Check("documentation", ("/usr/bin/make", "docs")),
    Check("style", ("/usr/bin/make", "style")),
    Check("discipline", ("/usr/bin/make", "discipline")),
    Check("packaging", ("/usr/bin/make", "packaging")),
    Check("bandit", (".venv/bin/bandit", "-r", "src", "tools", "benchmarks", "-q")),
    Check(
        "gitleaks",
        (
            ".tool-cache/native/bin/gitleaks",
            "dir",
            ".",
            "--no-banner",
            "--redact",
            "--ignore-gitleaks-allow",
            "--gitleaks-ignore-path",
            "/dev/null",
            "--timeout",
            "3600",
        ),
    ),
    Check(
        "actionlint",
        (
            ".tool-cache/native/bin/actionlint",
            "-color",
            "-shellcheck=.tool-cache/native/bin/shellcheck",
        ),
    ),
    Check(
        "zizmor",
        (
            ".venv/bin/zizmor",
            "--offline",
            "--no-config",
            "--no-ignores",
            "--strict-collection",
            ".github/workflows",
        ),
    ),
    Check("dependency-audits", ("/usr/bin/make", "dependency-audits")),
    Check("sbom", ("/usr/bin/make", "sbom")),
    Check("tests", ("/usr/bin/make", "test-ci")),
    Check("wheel-boundary", (PYTHON, "tools/wheel_boundary.py", "--json"), "wheel_boundary"),
    Check("repro-build", (PYTHON, "tools/repro_build.py", "--json"), "repro_build"),
    Check("guard-mutation", (PYTHON, "tools/guard_mutation.py", "--json"), "guard_mutation"),
)


AUXILIARY_CHECKS = (Check("source-spdx", (".venv/bin/reuse", "spdx")),)
#: Checks that build, install or mutate outside the checkout keep the caller's temporary
#: directory, because the per-check directory lies inside the checkout's cache. The tests
#: belong here because they exercise the same tools.
OUTSIDE_CHECKOUT_CHECKS = frozenset({"tests", "wheel-boundary", "repro-build", "guard-mutation"})


def outside_temporary_directory(root: Path) -> str:
    """Return a temporary directory outside the checkout for the outside-checkout checks.

    Parameters
    ----------
    root : pathlib.Path
        The admitted checkout.

    Returns
    -------
    str
        The caller's temporary directory when it lies outside the checkout. When it lies
        inside, as a CI workflow's private cache does, the runner's own temporary directory
        (``RUNNER_TEMP``) if one is provided and lies outside the checkout too. Otherwise the
        caller's directory unchanged, so that the tools refuse it as
        ``temporary_inside_checkout`` instead of guessing.
    """
    checkout = root.resolve()
    configured = Path(tempfile.gettempdir()).resolve()
    if not configured.is_relative_to(checkout):
        return str(configured)
    runner = os.environ.get("RUNNER_TEMP")
    if runner and not Path(runner).resolve().is_relative_to(checkout):
        return runner
    return str(configured)


@dataclass(frozen=True)
class CheckResult:
    """Retain a real check outcome without printing child output or exceptions.

    Parameters
    ----------
    name : str
        Source-selected check identifier.
    status : str
        Pass, refused, unavailable, invalid or not_run.
    exit_code : int
        Controlled 0/2/3/4 meaning; not_run uses refusal.
    code : str
        Fixed reason for the actual result.
    stdout_sha256 : str or None
        Actual bounded stdout digest, when the child completed.
    reasons : tuple of str
        What a report of one of our own checks refuses, as ``path: code``, at most twenty.
    """

    name: str
    status: str
    exit_code: int
    code: str
    stdout_sha256: str | None = None
    reasons: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, object]:
        """Return a diagnostic check record, never its private log."""
        return {
            "name": self.name,
            "status": self.status,
            "exit_code": self.exit_code,
            "code": self.code,
            "stdout_sha256": self.stdout_sha256,
            "reasons": list(self.reasons),
        }


def _reasons(entries: list[object]) -> tuple[str, ...]:
    """Return what a checked report refuses; its paths and codes are words of this repository."""
    return tuple(
        f"{entry['path']}: {entry['code']}"
        for entry in entries[:20]
        if isinstance(entry, dict)
        and isinstance(entry.get("path"), str)
        and isinstance(entry.get("code"), str)
    )


def run_check(root: Path, name: str) -> CheckResult:
    """Execute one source-selected check with finite private child logs.

    Parameters
    ----------
    root : pathlib.Path
        Checkout containing its selected actual tooling environment.
    name : str
        Exact maintained check name; never an executable or argument selector.

    Returns
    -------
    CheckResult
        Actual direct-child outcome, or fixed configuration/unavailability
        refusal. Completed native output is bounded to one MiB per stream.

    Notes
    -----
    Logs are temporary files in the checkout's cache; no child text reaches the
    caller but the paths and codes that a checked report of our own refuses. The single process launcher, command_runner.run_child, waits for its
    direct child, including its timeout cleanup. Each launched tool remains responsible for its own descendants.
    This does not attest descendant cleanup or a system-wide resource ceiling.
    """
    selected = next((x for x in (*CHECKS, *AUXILIARY_CHECKS) if x.name == name), None)
    if selected is None:
        return CheckResult("invocation", "invalid", 4, "unknown_check")
    admitted = admit_root(root)
    if isinstance(admitted, InventoryIssue):
        return CheckResult(name, "invalid", 4, "invalid_root")
    root = admitted
    cache = root / ".tool-cache" / "preflight"
    if isinstance(admit_root(cache), InventoryIssue):
        return CheckResult(name, "refused", 2, "cache_link_refused")
    try:
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="check-", dir=cache) as temporary:
            directory = Path(temporary)
            environment = {
                **os.environ,
                "PYTHONDONTWRITEBYTECODE": "1",
                "TMPDIR": str(directory),
                "XDG_CACHE_HOME": str(root / ".tool-cache"),
                "PRE_COMMIT_HOME": str(root / ".tool-cache" / "pre-commit"),
            }
            # ShellCheck would take options from it, also one that ignores a finding, and make one that runs nothing.
            for setting in ("SHELLCHECK_OPTS", "MAKEFLAGS", "MFLAGS", "GNUMAKEFLAGS", "MAKEFILES"):
                environment.pop(setting, None)
            if name in OUTSIDE_CHECKOUT_CHECKS:
                environment["TMPDIR"] = outside_temporary_directory(root)
            command = selected_command(selected.command)
            working_directory = root
            if name in {"gitleaks", "source-spdx"}:
                projection = directory / REPOSITORY_NAME
                projection.mkdir()
                for relative in sorted((PUBLIC_PATHS - DIRECTORIES) | changelog_fragments(root)):
                    data = read_inventory_input(root, relative)
                    if isinstance(data, InventoryIssue):
                        return CheckResult(
                            name,
                            {2: "refused", 3: "unavailable", 4: "invalid"}[data.exit_code],
                            data.exit_code,
                            "source_projection_refused",
                        )
                    target = projection / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
                command = tuple(str(projection) if x == "." else x for x in command)
                environment.pop("GITLEAKS_CONFIG", None)
                environment.pop("GITLEAKS_CONFIG_TOML", None)
                if name == "source-spdx":
                    command = (
                        str(root / command[0]),
                        "--no-multiprocessing",
                        "--root",
                        str(projection),
                        *command[1:],
                    )
                    working_directory = projection
            with (
                (directory / "stdout").open("w+b") as stdout,
                (directory / "stderr").open("w+b") as stderr,
            ):
                returncode, _ = run_child(
                    command,
                    cwd=working_directory,
                    environment=environment,
                    stdout=stdout,
                    stderr=stderr,
                    timeout=LIMIT,
                )
                stdout.seek(0)
                raw = stdout.read(1_048_577)
                stderr.seek(0, 2)
                if len(raw) > 1_048_576 or stderr.tell() > 1_048_576:
                    return CheckResult(name, "refused", 2, "child_output_limit")
                if name == "source-spdx" and returncode == 0:
                    destination = root / ".tool-cache/reports/source.spdx"
                    if isinstance(admit_root(destination), InventoryIssue):
                        return CheckResult(name, "refused", 2, "source_output_link_refused")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(raw)
    except (OSError, ChildUnavailableError):
        return CheckResult(name, "unavailable", 3, "required_check_unavailable")
    digest = hashlib.sha256(raw).hexdigest()
    exit_code = 0 if returncode == 0 else 2
    reasons: tuple[str, ...] = ()
    if selected.gate is not None:
        try:
            document: object = json.loads(raw)
        except (ValueError, UnicodeError, RecursionError):
            return CheckResult(name, "refused", 2, "invalid_child_report", digest)
        if (
            not isinstance(document, dict)
            or document.get("gate") != selected.gate
            or document.get("status")
            != {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}.get(returncode)
            or not isinstance(document.get("reasons"), list)
            or bool(document["reasons"]) != (returncode != 0)
        ):
            return CheckResult(name, "refused", 2, "invalid_child_report", digest)
        exit_code = returncode
        reasons = _reasons(document["reasons"])
    return CheckResult(
        name,
        {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[exit_code],
        exit_code,
        "check_passed" if exit_code == 0 else "check_failed",
        digest,
        reasons,
    )


class _Arguments(argparse.Namespace):
    root: str
    check: str
    json: bool


def main(argv: list[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run one named infrastructure check without clearing the full preflight.

    Parameters
    ----------
    argv : list of str or None
        Explicit command arguments or the current process arguments.
    output : text stream or None
        Destination for the scoped report; standard output by default.

    Returns
    -------
    int
        The named check's controlled 0/2/3/4 result. No omitted check is qualified.
    """
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    parser.add_argument("--root", default=".")
    parser.add_argument("--check", default="")
    parser.add_argument("--json", action="store_true")
    try:
        args, unknown = parser.parse_known_args(argv, namespace=_Arguments())
    except argparse.ArgumentError:
        result = CheckResult("invocation", "invalid", 4, "invalid_arguments")
    else:
        result = (
            CheckResult("invocation", "invalid", 4, "unknown_arguments")
            if unknown
            else run_check(Path(args.root), args.check)
        )
    document = {
        "gate": "preflight_check",
        "scope": "single_named_infrastructure_check",
        **result.as_dict(),
    }
    try:
        destination = sys.stdout if output is None else output
        destination.write(json.dumps(document, sort_keys=True, indent=2) + "\n")
        destination.flush()
    except (OSError, ValueError):
        return max(3, result.exit_code)
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
