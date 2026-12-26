# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — exact contracts of the compatibility, benchmark and fuzzing workflows
"""Exact contracts of the workflows that test the installed package elsewhere, time it and fuzz it.

The compatibility workflow installs the built wheel into an environment of its own and runs the package's tests there:
with the lowest versions the package admits, CPython among them, on ARM64 and on every newer CPython it supports for
every push to main, and with the newest released versions once a week, also on the next CPython while that is in
pre-release. The benchmark workflow writes one timing report a week, and the fuzzing workflow gives the strict JSON
reader documents of the engine's making for twenty minutes a week. All three only read the repository.
"""

from __future__ import annotations

from workflow_rules import (
    HARDEN_AUDIT_STEP,
    HARDEN_STEPS,
    SETUP_UV,
    SETUP_UV_INPUTS,
    UPLOAD_ARTIFACT,
    UV_CHECKSUM,
    WorkflowIssue,
    build_steps,
    expression,
    tooling_environment,
)

#: The digest of the same uv release for ARM64.
UV_CHECKSUM_ARM64 = "8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef"
_RUN = expression("github.run_id") + "-" + expression("github.run_attempt")
_ANY_MACHINE = {
    "python-version": expression("matrix.python-version"),
    "python-arch": expression("matrix.architecture"),
    "checksum": expression("matrix.uv-checksum"),
}

#: The two images of ClusterFuzzLite, build and run. Its published actions name the same images by a moving tag.
FUZZ_IMAGES = (
    "docker://gcr.io/oss-fuzz-base/clusterfuzzlite-build-fuzzers"
    "@sha256:688a9006ff91c94c4998c9eb1221de05deeb559cce55c3ed83cdc5d1ebfe58ff",
    "docker://gcr.io/oss-fuzz-base/clusterfuzzlite-run-fuzzers"
    "@sha256:e065f86cff8a2ac329d706103f3777a0d9e74c9cb8c40d9c8145adb909d2a0a0",
)
#: These jobs run in containers, where the runner's directories for the tooling do not exist.
CONTAINER_WORKFLOWS = frozenset({"fuzzing.yml"})


def _any_machine_steps() -> list[dict[str, object]]:
    """Return the tooling steps with the interpreter, the architecture and the uv digest of the matrix entry."""
    selected = f"--python {SETUP_UV_INPUTS['python-version']} .venv"
    steps = build_steps()
    for index, step in enumerate(steps):
        command = str(step.get("run"))
        if step.get("uses") == SETUP_UV:
            steps[index] = step | {"with": SETUP_UV_INPUTS | _ANY_MACHINE}
        elif selected in command:
            lane = command.replace(selected, '--python "$PACKAGE_PYTHON" .venv')
            steps[index] = step | {"run": lane}
    return steps


#: The lanes of every push to main; each name selects its options in the Makefile.
LANES: list[dict[str, str]] = [
    {
        "lane": "lowest",
        "runner": "ubuntu-24.04",
        "architecture": "x86_64",
        "python-version": "3.13.16",
        "uv-checksum": UV_CHECKSUM,
    },
    {
        "lane": "locked",
        "runner": "ubuntu-24.04-arm",
        "architecture": "aarch64",
        "python-version": "3.13.18",
        "uv-checksum": UV_CHECKSUM_ARM64,
    },
    {
        "lane": "locked",
        "runner": "ubuntu-24.04",
        "architecture": "x86_64",
        "python-version": "3.14.11",
        "uv-checksum": UV_CHECKSUM,
    },
    {
        "lane": "locked",
        "runner": "ubuntu-24.04",
        "architecture": "x86_64",
        "python-version": "3.15.3",
        "uv-checksum": UV_CHECKSUM,
    },
]
#: The next CPython, tested once a week while it is in pre-release and not supported before its release.
PRERELEASE_PYTHON = "3.16.0a3"
SCHEDULED_TRIGGERS: dict[str, dict[str, object]] = {
    "compatibility.yml": {
        "push": {"branches": ["main"]},
        "schedule": [{"cron": "23 3 * * 3"}],
        "workflow_dispatch": {},
    },
    "benchmarks.yml": {"schedule": [{"cron": "23 5 * * 3"}], "workflow_dispatch": {}},
    "fuzzing.yml": {"schedule": [{"cron": "23 2 * * 6"}], "workflow_dispatch": {}},
}
SCHEDULED_JOBS: dict[str, dict[str, dict[str, object]]] = {
    "compatibility.yml": {
        "lanes": {
            "name": "Package tests, "
            + expression("matrix.lane")
            + " versions on CPython "
            + expression("matrix.python-version")
            + ", "
            + expression("matrix.architecture"),
            "runs-on": expression("matrix.runner"),
            "timeout-minutes": 20,
            "strategy": {"fail-fast": False, "matrix": {"include": LANES}},
            "env": {
                "CI_JOB_CLASS": "package-compatibility",
                "CI_SOURCE_SCOPE": "installed-package",
                "PACKAGE_LANE": expression("matrix.lane"),
                "PACKAGE_PYTHON": expression("matrix.python-version"),
            },
            "steps": [
                HARDEN_STEPS["tooling"],
                *_any_machine_steps(),
                {"name": "Test the installed package", "run": "make package-tests"},
            ],
        },
        "canary": {
            "name": "Package tests, newest versions",
            "runs-on": "ubuntu-24.04",
            "timeout-minutes": 20,
            "if": expression("github.event_name != 'push'"),
            "env": {
                "CI_JOB_CLASS": "package-compatibility",
                "CI_SOURCE_SCOPE": "installed-package",
                "PACKAGE_LANE": "newest",
            },
            "steps": [
                HARDEN_STEPS["tooling"],
                *build_steps(),
                {"name": "Test the installed package", "run": "make package-tests"},
            ],
        },
        "prerelease": {
            "name": "Package tests, newest versions on the next CPython",
            "runs-on": "ubuntu-24.04",
            "timeout-minutes": 20,
            "if": expression("github.event_name != 'push'"),
            "env": {
                "CI_JOB_CLASS": "package-compatibility",
                "CI_SOURCE_SCOPE": "installed-package",
                "PACKAGE_LANE": "newest",
                "PACKAGE_PYTHON": PRERELEASE_PYTHON,
            },
            "steps": [
                HARDEN_STEPS["tooling"],
                *build_steps(),
                {"name": "Test the installed package", "run": "make package-tests"},
            ],
        },
    },
    "benchmarks.yml": {
        "validation": {
            "name": "Timing report",
            "runs-on": "ubuntu-24.04",
            "timeout-minutes": 20,
            "env": {
                "CI_JOB_CLASS": "benchmarks",
                "CI_SOURCE_SCOPE": "maintained-python-and-repository",
            },
            "steps": [
                HARDEN_STEPS["tooling"],
                *build_steps(),
                {"name": "Time the package", "run": "make benchmarks"},
                {
                    "name": "Keep the report",
                    "uses": UPLOAD_ARTIFACT,
                    "with": {
                        "name": "timing-report-" + _RUN,
                        "path": ".tool-cache/reports/benchmarks.json",
                        "if-no-files-found": "error",
                        "retention-days": 90,
                        "include-hidden-files": True,
                    },
                },
            ],
        }
    },
    "fuzzing.yml": {
        "validation": {
            "name": "Strict JSON reader",
            "runs-on": "ubuntu-24.04",
            "timeout-minutes": 45,
            "steps": [
                HARDEN_AUDIT_STEP,
                {
                    "name": "Build the fuzzer from the exact source",
                    "uses": FUZZ_IMAGES[0],
                    "env": {
                        "CFL_PLATFORM": "github",
                        "LANGUAGE": "python",
                        "SANITIZER": "address",
                        "GITHUB_TOKEN": expression("github.token"),
                    },
                },
                {
                    "name": "Run the fuzzer",
                    "uses": FUZZ_IMAGES[1],
                    "env": {
                        "CFL_PLATFORM": "github",
                        "LANGUAGE": "python",
                        "SANITIZER": "address",
                        "MODE": "batch",
                        "FUZZ_SECONDS": "1200",
                        "LOW_DISK_SPACE": "true",
                        "GITHUB_TOKEN": expression("github.token"),
                    },
                },
            ],
        }
    },
}


def check_scheduled_workflow(name: str, value: dict[object, object]) -> list[WorkflowIssue]:
    """Hold the top level of a scheduled workflow to its exact contract.

    Parameters
    ----------
    name : str
        Trusted repository-relative workflow name.
    value : dict
        Received YAML workflow object.

    Returns
    -------
    list of WorkflowIssue
        Every observed top-level violation.
    """
    group = expression("github.workflow") + "-" + expression("github.ref")
    expected: dict[str, object] = {
        "on": SCHEDULED_TRIGGERS[name.rpartition("/")[2]],
        "permissions": {"contents": "read"},
        "concurrency": {"group": group, "cancel-in-progress": True},
        "defaults": {"run": {"shell": "bash"}},
    }
    if name.rpartition("/")[2] not in CONTAINER_WORKFLOWS:
        expected["env"] = tooling_environment()
    reasons: list[WorkflowIssue] = []
    if set(value) != {"name", "jobs", *expected}:
        reasons.append(WorkflowIssue(name, "scheduled_workflow_fields_not_selected"))
    for field, selected in expected.items():
        if value.get(field) != selected:
            reasons.append(WorkflowIssue(name, f"scheduled_workflow_{field}_not_selected"))
    return reasons


def check_scheduled_jobs(name: str, jobs: dict[str, object]) -> list[WorkflowIssue]:
    """Hold every job of a scheduled workflow to its exact contract.

    Parameters
    ----------
    name : str
        Trusted repository-relative workflow name.
    jobs : dict
        Received YAML jobs object.

    Returns
    -------
    list of WorkflowIssue
        One located reason per job that differs from its contract.
    """
    return [
        WorkflowIssue(name, job_id + "_job_contract_changed")
        for job_id, job in SCHEDULED_JOBS[name.rpartition("/")[2]].items()
        if jobs.get(job_id) != job
    ]
