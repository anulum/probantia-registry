# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — workflow job and action rules
"""Selected job roles, action contracts and controlled workflow reports."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from check_repository_metadata import LIFECYCLE, SCOPE

PROVENANCE_SHA256 = "37dad122665c1daf57261e4d3dde5170ab8c154b351c6c27b1edd0175fa93465"
ROLES = {
    "ci.yml": "correctness",
    "pre-commit.yml": "hook-parity",
    "docs.yml": "documentation",
    "security-audit.yml": "audit",
    "codeql.yml": "analysis",
    "sbom.yml": "inventory",
    "scorecard.yml": "publication",
    "link-check.yml": "link-check",
    "semgrep.yml": "rules",
    "proofs.yml": "proofs",
    "dependency-review.yml": "review",
    "pages.yml": "site-publication",
    "compatibility.yml": "scheduled",
    "benchmarks.yml": "scheduled",
    "fuzzing.yml": "scheduled",
    # Package publication exists only after the release transition; before it, both workflows refuse.
    **(
        {"publish.yml": "package-publication", "release-build.yml": "release-build"}
        if LIFECYCLE == "release_or_deployment"
        else {}
    ),
}
CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
SETUP_UV = "astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951"
DEPENDENCY_REVIEW = "actions/dependency-review-action@bbc44d14a204704ccc493733616cd1e93a0321ec"
DEPENDENCY_REVIEW_INPUTS: dict[str, object] = {
    "fail-on-severity": "low",
    "comment-summary-in-pr": "never",
}
CODEQL_INIT = "github/codeql-action/init@536ab0cf61cdc964bbc218ac93b5274e7c297b2c"
#: The runner's network egress is blocked in every job outside the endpoints its audit runs recorded.
HARDEN_RUNNER = "step-security/harden-runner@2729a7c62761011636927c1fdd6ae297c79cf96c"
_TOOLING_ENDPOINTS = (
    "files.pythonhosted.org:443",
    "github.com:443",
    "pypi.org:443",
    "raw.githubusercontent.com:443",
    "release-assets.githubusercontent.com:443",
    "releases.astral.sh:443",
)
#: The endpoints each class of job contacted in its recorded audit runs, and no others.
EGRESS_ENDPOINTS: dict[str, tuple[str, ...]] = {
    "tooling": _TOOLING_ENDPOINTS,
    "tooling-osv": ("api.osv.dev:443", *_TOOLING_ENDPOINTS),
    "tooling-github-api": ("api.github.com:443", *_TOOLING_ENDPOINTS),
    "scorecard": (
        "api.deps.dev:443",
        "api.github.com:443",
        "api.osv.dev:443",
        "api.scorecard.dev:443",
        "fulcio.sigstore.dev:443",
        "github.com:443",
        "oss-fuzz-build-logs.storage.googleapis.com:443",
        "rekor.sigstore.dev:443",
        "tuf-repo-cdn.sigstore.dev:443",
        "www.bestpractices.dev:443",
    ),
    # Recorded in a sister repository, with the same uploader and the same identity.
    "coverage": (
        "github.com:443",
        "ingest.codecov.io:443",
        "release-assets.githubusercontent.com:443",
        "storage.googleapis.com:443",
    ),
    "site-publication": ("github.com:443",),
    # One download from a release; a recorded run of another job shows the same two hosts for one.
    "proofs": ("github.com:443", "release-assets.githubusercontent.com:443"),
    "none": (),
}
#: The endpoint class of the single job of each read-only workflow outside the correctness workflow.
EGRESS_CLASS = {
    "docs.yml": "tooling",
    "pre-commit.yml": "tooling",
    "sbom.yml": "tooling",
    "security-audit.yml": "tooling-osv",
    "codeql.yml": "tooling-github-api",
    "proofs.yml": "proofs",
}
#: The weekly external-link check reaches whichever hosts the tracked documentation links to, so no allow-list can
#: hold for it. The Semgrep job pulls its images from a delivery host that the registry chooses for each pull, and one
#: recorded run was sent to a host that no other run saw, so its list is not known to be complete. The dependency
#: review runs for pull requests only, so its runs are still to be recorded. All three keep Harden-Runner in audit
#: mode, and the workflow receipt's residual says so.
AUDIT_EGRESS_WORKFLOWS = frozenset({"link-check.yml", "semgrep.yml", "dependency-review.yml"})


def _harden_step(endpoint_class: str) -> dict[str, object]:
    inputs: dict[str, object] = {"egress-policy": "block"}
    if EGRESS_ENDPOINTS[endpoint_class]:
        inputs["allowed-endpoints"] = " ".join(EGRESS_ENDPOINTS[endpoint_class])
    return {
        "name": "Block the runner's network egress outside the recorded endpoints",
        "uses": HARDEN_RUNNER,
        "with": inputs,
    }


HARDEN_STEPS = {name: _harden_step(name) for name in EGRESS_ENDPOINTS}
#: Jobs that run for a release only have one recorded run so far and keep audit mode until more have recorded them.
HARDEN_AUDIT_STEP: dict[str, object] = {
    "name": "Audit the runner's network egress",
    "uses": HARDEN_RUNNER,
    "with": {"egress-policy": "audit"},
}
CODEQL_ANALYZE = "github/codeql-action/analyze@536ab0cf61cdc964bbc218ac93b5274e7c297b2c"
#: The analysis succeeds whatever it finds, so this command after it decides whether the job does.
CODEQL_VERDICT = (
    ".venv/bin/python tools/analysis_report.py --root . --reports .tool-cache/reports/codeql"
)
PUBLICATION_ACTION = "ossf/scorecard-action@23f22cd43608bae7a1f1fa2603d7314dee9538a5"
PUBLICATION_SCOPE = "$" + "{{ github.event.repository.private == false }}"
PUBLICATION_TRIGGERS: dict[str, object] = {
    "push": {"branches": ["main"]},
    "schedule": [{"cron": "47 5 * * 1"}],
}
#: A change is checked once: on its pull request, and on main after a push. A push to another branch starts
#: nothing, because its pull request does.
CHANGE_TRIGGERS: dict[str, object] = {
    "push": {"branches": ["main"]},
    "pull_request": {},
    "workflow_dispatch": {},
}
#: The external-link check runs weekly and on dispatch, never on a push: an external site's outage must not block a change.
LINK_CHECK_TRIGGERS: dict[str, object] = {
    "schedule": [{"cron": "41 4 * * 2"}],
    "workflow_dispatch": {},
}
PUBLICATION_STEPS: list[dict[str, object]] = [
    HARDEN_STEPS["scorecard"],
    {
        "name": "Read the exact source",
        "uses": CHECKOUT,
        "with": {"persist-credentials": False, "fetch-depth": 0},
    },
    {
        "name": "Analyse and publish the Scorecard result",
        "uses": PUBLICATION_ACTION,
        "with": {
            "results_file": "scorecard-results.json",
            "results_format": "json",
            "publish_results": True,
            "fail_on_publish_error": True,
        },
    },
]
UV_CHECKSUM = "5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9"
MAX_BYTES = 262_144


BASE_OPERATIONS: list[tuple[str, str]] = [
    ("uses", HARDEN_RUNNER),
    ("uses", "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"),
    (
        "run",
        "mkdir -p .tool-cache/tmp .tool-cache/uv-cache .tool-cache/pre-commit .tool-cache/reports",
    ),
    ("uses", "astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951"),
    (
        "run",
        "uv venv --python 3.13.18 .venv\nuv pip sync --require-hashes --build-constraints requirements-dev.txt --python .venv/bin/python requirements-dev.txt",
    ),
]

APPROVED_OPERATIONS: dict[str, list[tuple[str, str]]] = {
    "codeql.yml": [
        *BASE_OPERATIONS,
        (
            "run",
            "mkdir -p .tool-cache/codeql\ncurl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 300 --output .tool-cache/codeql/bundle.tar.gz https://github.com/github/codeql-action/releases/download/codeql-bundle-v2.27.7/codeql-bundle-linux64.tar.gz\nsha256sum --check --strict <<'CHECKSUM'\n3305b7323394d5a0e31b1804bdb6869ecb79417d14b8a7d1ae66e5fdc347ff60  .tool-cache/codeql/bundle.tar.gz\nCHECKSUM\ntest \"$(wc -c < .tool-cache/codeql/bundle.tar.gz)\" -eq 696161987",
        ),
        ("uses", "github/codeql-action/init@536ab0cf61cdc964bbc218ac93b5274e7c297b2c"),
        ("uses", "github/codeql-action/analyze@536ab0cf61cdc964bbc218ac93b5274e7c297b2c"),
        ("run", CODEQL_VERDICT),
    ],
    "docs.yml": [*BASE_OPERATIONS, ("run", "make docs"), ("run", "make accessibility")],
    "link-check.yml": [*BASE_OPERATIONS, ("run", "make hosted-link-check")],
    "semgrep.yml": [
        *BASE_OPERATIONS[:2],
        ("run", "make semgrep"),
        ("run", "make container-recipe"),
    ],
    "proofs.yml": [*BASE_OPERATIONS[:2], ("run", "make proofs")],
    "dependency-review.yml": [*BASE_OPERATIONS[:2], ("uses", DEPENDENCY_REVIEW)],
    "pre-commit.yml": [*BASE_OPERATIONS, ("run", "make native-tools"), ("run", "make hook-check")],
    "sbom.yml": [*BASE_OPERATIONS, ("run", "make native-tools"), ("run", "make sbom")],
    "security-audit.yml": [
        *BASE_OPERATIONS,
        ("run", "make native-tools"),
        ("run", "make source-audit"),
    ],
}


CACHE_RESTORE = "actions/cache/restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9"
CACHE_SAVE = "actions/cache/save@55cc8345863c7cc4c66a329aec7e433d2d1c52a9"
UPLOAD_ARTIFACT = "actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9"
DOWNLOAD_ARTIFACT = "actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333"
CODECOV = "codecov/codecov-action@84b928902c8a96b3233d9019a0c1384c2a593d32"
SHARD_COUNT = 4
SETUP_UV_INPUTS: dict[str, object] = {
    "version": "0.14.0",
    "checksum": UV_CHECKSUM,
    "python-version": "3.13.18",
    "python-arch": "x86_64",
    "enable-cache": True,
    "save-cache": False,
    "cache-local-path": ".tool-cache/uv-cache",
    "cache-dependency-glob": "requirements-dev.txt\nrequirements-rejection.txt\npyproject.toml",
    "download-from-astral-mirror": False,
}
REJECTION_FIXTURE = (
    "uv venv --python 3.12.16 .tool-cache/python-rejection\n"
    "uv pip sync --require-hashes --python .tool-cache/python-rejection/bin/python "
    "requirements-rejection.txt"
)


def _expression(text: str) -> str:
    return "$" + "{{ " + text + " }}"


def _job_environment(job_class: str) -> dict[str, object]:
    return {"CI_JOB_CLASS": job_class, "CI_SOURCE_SCOPE": "maintained-python-and-repository"}


def _upload(name: str, artifact: str, path: str) -> dict[str, object]:
    return {
        "name": name,
        "uses": UPLOAD_ARTIFACT,
        "with": {
            "name": artifact,
            "path": path,
            "if-no-files-found": "error",
            "retention-days": 7,
            "include-hidden-files": True,
        },
    }


_REJECTION_ENVIRONMENT = {
    "PROBANTIA_REGISTRY_REJECTION_PYTHON": _expression("github.workspace")
    + "/.tool-cache/python-rejection/bin/python"
}
_SETUP_STEPS: list[dict[str, object]] = [
    {
        "name": "Read the exact source",
        "uses": CHECKOUT,
        "with": {"persist-credentials": False, "fetch-depth": 0},
    },
    {"name": "Prepare local cache directories", "run": BASE_OPERATIONS[2][1]},
    {"name": "Select the verified uv release", "uses": SETUP_UV, "with": SETUP_UV_INPUTS},
    {"name": "Create the actual tooling environment", "run": BASE_OPERATIONS[4][1]},
]
_RUNTIME_STEPS: list[dict[str, object]] = [
    {"name": "Provision the real unsupported-runtime fixture", "run": REJECTION_FIXTURE},
    {"name": "Verify native executable identities", "run": "make native-tools"},
]
_TIMING_PREFIX = (
    "shard-timings-coverage-"
    + _expression(
        "hashFiles('requirements-dev.txt', 'requirements-rejection.txt', 'pyproject.toml')"
    )
    + "-"
)
_TIMING_KEY = (
    _TIMING_PREFIX + _expression("github.run_id") + "-" + _expression("github.run_attempt")
)
_RUN = _expression("github.run_id") + "-" + _expression("github.run_attempt")
_DOWNLOAD_PLAN: dict[str, object] = {
    "name": "Receive the shard plan",
    "uses": DOWNLOAD_ARTIFACT,
    "with": {
        "artifact-ids": _expression("needs.plan.outputs.plan-id"),
        "path": ".tool-cache/shard-plan",
        "merge-multiple": True,
        "digest-mismatch": "error",
    },
}
_DOWNLOAD_REPORTS: dict[str, object] = {
    "name": "Receive every shard report of this attempt",
    "uses": DOWNLOAD_ARTIFACT,
    "with": {
        "pattern": "shard-report-" + _RUN + "-*",
        "path": ".tool-cache/shard-reports",
        "digest-mismatch": "error",
    },
}
_MAIN_PUSH = "github.event_name == 'push' && github.ref == 'refs/heads/main'"
_RUN_ENVIRONMENT = {
    "RUN_ID": _expression("github.run_id"),
    "RUN_ATTEMPT": _expression("github.run_attempt"),
}
_GATE_COMMAND = (
    'test "$PLAN_RESULT" = success\n'
    'test "$VALIDATION_RESULT" = success\n'
    'test "$SHARD_RESULT" = success\n'
    'test "$COMBINE_RESULT" = success\n'
    'if test "$RECORD_REQUIRED" = true; then test "$RECORD_RESULT" = success; '
    'else test "$RECORD_RESULT" = skipped; fi'
)
CI_JOBS: dict[str, dict[str, object]] = {
    "plan": {
        "name": "Shard plan",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 60,
        "outputs": {"plan-id": _expression("steps.plan-upload.outputs.artifact-id")},
        "env": _job_environment("plan"),
        "steps": [
            HARDEN_STEPS["tooling"],
            *_SETUP_STEPS,
            {
                "name": "Restore the measured module durations",
                "uses": CACHE_RESTORE,
                "with": {
                    "path": ".tool-cache/shard-timings",
                    "key": _TIMING_KEY,
                    "restore-keys": _TIMING_PREFIX,
                },
            },
            {"name": "Plan duration-balanced test shards", "run": "make shard-plan"},
            {
                "id": "plan-upload",
                **_upload(
                    "Hand the plan to every shard",
                    "shard-plan-" + _RUN,
                    ".tool-cache/shard-plan/",
                ),
            },
        ],
    },
    "validation": {
        "name": "Repository checks",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 60,
        "outputs": {"report-id": _expression("steps.checks-upload.outputs.artifact-id")},
        "env": _job_environment("correctness"),
        "steps": [
            HARDEN_STEPS["tooling-osv"],
            *_SETUP_STEPS,
            *_RUNTIME_STEPS,
            {
                "name": "Run every repository check except the sharded tests",
                "run": "make ci-checks",
                "env": _REJECTION_ENVIRONMENT,
            },
            {
                "id": "checks-upload",
                **_upload(
                    "Hand the check report to the combine job",
                    "checks-report-" + _RUN,
                    ".tool-cache/checks-report/",
                ),
            },
            {
                "name": "Compare the public API with the newest release",
                "run": ".venv/bin/python tools/api_diff.py --root . --json",
            },
            {
                "name": "Check every docstring against its signature",
                "run": ".venv/bin/pydoclint --quiet src",
            },
        ],
    },
    "shard": {
        "name": "Test shard " + _expression("matrix.shard"),
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 60,
        "needs": ["plan"],
        "strategy": {"fail-fast": False, "matrix": {"shard": list(range(SHARD_COUNT))}},
        "env": _job_environment("test-shard"),
        "steps": [
            HARDEN_STEPS["tooling"],
            *_SETUP_STEPS,
            *_RUNTIME_STEPS,
            _DOWNLOAD_PLAN,
            {
                "name": "Run exactly this shard's planned modules",
                "run": "make test-shard",
                "env": {"SHARD": _expression("matrix.shard"), **_REJECTION_ENVIRONMENT},
            },
            _upload(
                "Hand the observations and coverage data to the combine job",
                "shard-report-" + _RUN + "-" + _expression("matrix.shard"),
                ".tool-cache/shard-report/",
            ),
        ],
    },
    "combine": {
        "name": "Combined correctness",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 60,
        "needs": ["plan", "validation", "shard"],
        "outputs": {"coverage-id": _expression("steps.coverage-upload.outputs.artifact-id")},
        "env": _job_environment("combine"),
        "steps": [
            HARDEN_STEPS["tooling"],
            *_SETUP_STEPS,
            _DOWNLOAD_PLAN,
            {
                "name": "Receive the check report",
                "uses": DOWNLOAD_ARTIFACT,
                "with": {
                    "artifact-ids": _expression("needs.validation.outputs.report-id"),
                    "path": ".tool-cache/checks-report",
                    "merge-multiple": True,
                    "digest-mismatch": "error",
                },
            },
            _DOWNLOAD_REPORTS,
            {
                "name": "Verify every shard and combine coverage once",
                "run": "make shard-combine",
                "env": _RUN_ENVIRONMENT,
            },
            {
                **_upload(
                    "Hand the combined coverage to the publication job",
                    "coverage-report-" + _RUN,
                    ".tool-cache/coverage-report/",
                ),
                "id": "coverage-upload",
            },
        ],
    },
    # The coverage is measured and judged by the combine job. This job only shows it on Codecov, and the
    # aggregate does not need it, so an outage there decides no required result; the run is red then and is repeated.
    # It alone may ask for the workflow's identity; of the repository it runs only the recipe that fetches the uploader.
    "coverage": {
        "name": "Publish the measured coverage",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 60,
        "needs": ["combine"],
        "if": _expression(_MAIN_PUSH),
        "permissions": {"contents": "read", "id-token": "write"},
        "env": _job_environment("coverage"),
        "steps": [
            HARDEN_STEPS["coverage"],
            *_SETUP_STEPS[:2],
            {
                "name": "Receive the combined coverage",
                "uses": DOWNLOAD_ARTIFACT,
                "with": {
                    "artifact-ids": _expression("needs.combine.outputs.coverage-id"),
                    "path": ".tool-cache/coverage-report",
                    "merge-multiple": True,
                    "digest-mismatch": "error",
                },
            },
            {"name": "Fetch the verified uploader", "run": "make coverage-uploader"},
            {
                "name": "Publish the report under the workflow's identity",
                "uses": CODECOV,
                "with": {
                    "binary": ".tool-cache/coverage-uploader/codecov",
                    "files": ".tool-cache/coverage-report/coverage.lcov",
                    "disable_search": True,
                    "disable_telem": True,
                    "plugins": "noop",
                    "use_oidc": True,
                    "fail_ci_if_error": True,
                },
            },
        ],
    },
    "record": {
        "name": "Record module durations",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 60,
        "needs": ["plan", "combine"],
        "if": _expression(_MAIN_PUSH),
        "env": _job_environment("record"),
        "steps": [
            HARDEN_STEPS["tooling"],
            *_SETUP_STEPS,
            _DOWNLOAD_PLAN,
            _DOWNLOAD_REPORTS,
            {
                "name": "Fold the verified durations into the timing record",
                "run": "make shard-record",
                "env": _RUN_ENVIRONMENT,
            },
            {
                "name": "Save the timing record from main",
                "uses": CACHE_SAVE,
                "with": {"path": ".tool-cache/shard-timings", "key": _TIMING_KEY},
            },
        ],
    },
    "gate": {
        "name": "Required correctness result",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 60,
        "needs": ["plan", "validation", "shard", "combine", "record"],
        "if": _expression("always()"),
        "env": {
            "CI_JOB_CLASS": "aggregate",
            "CI_SOURCE_SCOPE": "required-job-results",
            "PLAN_RESULT": _expression("needs.plan.result"),
            "VALIDATION_RESULT": _expression("needs.validation.result"),
            "SHARD_RESULT": _expression("needs.shard.result"),
            "COMBINE_RESULT": _expression("needs.combine.result"),
            "RECORD_RESULT": _expression("needs.record.result"),
            "RECORD_REQUIRED": _expression(_MAIN_PUSH),
        },
        "steps": [
            HARDEN_STEPS["none"],
            {"name": "Require every real result", "run": _GATE_COMMAND},
        ],
    },
}


PYPI_PUBLISH = "pypa/gh-action-pypi-publish@7245906fb61fa33a13554f9d5fb856fe61758086"
PACKAGE_TRIGGERS: dict[str, object] = {
    "release": {"types": ["published"]},
    "workflow_dispatch": {
        "inputs": {
            "tag": {
                "description": (
                    "The release tag, v followed by the version; dispatch the workflow on that tag."
                ),
                "required": True,
                "type": "string",
            }
        }
    },
}
_TOOLING_ENVIRONMENT = {
    "UV_LINK_MODE": "hardlink",
    "UV_CACHE_DIR": _expression("github.workspace") + "/.tool-cache/uv-cache",
    "TMPDIR": _expression("github.workspace") + "/.tool-cache/tmp",
    "PRE_COMMIT_HOME": _expression("github.workspace") + "/.tool-cache/pre-commit",
    "PYTHONDONTWRITEBYTECODE": "1",
}


def expression(text: str) -> str:
    """Return a GitHub expression that holds the text.

    Parameters
    ----------
    text : str
        The expression without its delimiters.

    Returns
    -------
    str
        The delimited expression.
    """
    return _expression(text)


def build_steps() -> list[dict[str, object]]:
    """Return the steps that read the source and create the locked tool environment.

    Returns
    -------
    list of dict
        A new list of the selected steps, after the hardening step and before the job's own.
    """
    return list(_SETUP_STEPS)


def tooling_environment() -> dict[str, str]:
    """Return the environment every workflow with the project's tools selects.

    Returns
    -------
    dict
        A new mapping of the selected variables.
    """
    return dict(_TOOLING_ENVIRONMENT)


#: Require exactly the files of the manifest in the downloaded release.
MANIFEST_COMMAND = (
    "cd .tool-cache/release/dist\n"
    "sha256sum --check --strict ../manifest/SHA256SUMS\n"
    'test "$(find . -mindepth 1 | wc -l)" -eq "$(wc -l < ../manifest/SHA256SUMS)"'
)
#: The release build at the commit that introduced its present form. A change of ``release-build.yml`` lands first and
#: this pin follows it; `make release-tag` refuses a release whose own file differs from the pinned one.
RELEASE_BUILD = (
    "anulum/probantia-registry/.github/workflows/release-build.yml"
    "@da5b126f9ed11bca6dd89dd838ebdf6f00c459ec"
)
PACKAGE_JOBS: dict[str, dict[str, object]] = {
    "release": {
        "name": "Build, rebuild and sign",
        "permissions": {"attestations": "write", "contents": "read", "id-token": "write"},
        "uses": RELEASE_BUILD,
        "with": {"tag": _expression("github.event.release.tag_name || inputs.tag")},
    },
    "publish": {
        "name": "Publish to PyPI",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 60,
        "needs": ["release"],
        "environment": "pypi",
        "permissions": {"contents": "read", "id-token": "write"},
        "env": {"CI_JOB_CLASS": "package-publication", "CI_SOURCE_SCOPE": "release-artefacts"},
        "steps": [
            HARDEN_AUDIT_STEP,
            {
                "name": "Receive the built artefacts",
                "uses": DOWNLOAD_ARTIFACT,
                "with": {
                    "artifact-ids": _expression("needs.release.outputs.dist-id"),
                    "path": ".tool-cache/release",
                    "merge-multiple": True,
                    "digest-mismatch": "error",
                },
            },
            {
                "name": "Require exactly the manifest's files",
                "run": MANIFEST_COMMAND,
            },
            {
                "name": "Publish with trusted publishing and attestations",
                "uses": PYPI_PUBLISH,
                "with": {"packages-dir": ".tool-cache/release/dist/"},
            },
        ],
    },
}


@dataclass(frozen=True)
class WorkflowIssue:
    """Locate a controlled workflow-policy diagnostic.

    Parameters
    ----------
    path : str
        Fixed repository-relative input name.
    code : str
        Authored diagnostic identifier.
    exit_code : int
        Refusal (2), unavailable input (3), or invalid invocation (4).
    """

    path: str
    code: str
    exit_code: int = 2


@dataclass(frozen=True)
class WorkflowReport:
    """Retain all structural and selected-source workflow diagnoses.

    Parameters
    ----------
    reasons : tuple of WorkflowIssue
        Every observed diagnosis, without received content or absolute paths.
    """

    reasons: tuple[WorkflowIssue, ...]

    @property
    def exit_code(self) -> int:
        """Return configuration, unavailable input, refusal, then success precedence."""
        return max((x.exit_code for x in self.reasons), default=0)

    def as_dict(self) -> dict[str, object]:
        """Return the named workflow-policy report without an execution verdict."""
        return {
            "gate": "workflow_policy",
            "scope": SCOPE,
            "status": {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[self.exit_code],
            "reasons": [{"path": x.path, "code": x.code} for x in self.reasons],
        }


def _hardening_selected(name: str, step: dict[object, object]) -> bool:
    """Tell whether a read-only workflow's hardening step is exactly the one selected for it.

    A workflow without a selected egress class is refused, never looked up blindly.
    """
    workflow = Path(name).name
    if workflow in AUDIT_EGRESS_WORKFLOWS:
        return step == HARDEN_AUDIT_STEP
    egress = EGRESS_CLASS.get(workflow)
    return egress is not None and step == HARDEN_STEPS[egress]


def _action_valid(action: str, inputs: object) -> bool:
    if not isinstance(inputs, dict):
        return False
    if action == CHECKOUT:
        return inputs == {"persist-credentials": False, "fetch-depth": 0}
    if action == DEPENDENCY_REVIEW:
        return inputs == DEPENDENCY_REVIEW_INPUTS
    if action == SETUP_UV:
        return inputs == SETUP_UV_INPUTS
    if action == CODEQL_INIT:
        return inputs == {
            "languages": "python",
            "build-mode": "none",
            "tools": ".tool-cache/codeql/bundle.tar.gz",
            "config": "paths:\n  - src\n  - tools\n  - tests\n  - benchmarks",
            "ram": 4096,
            "threads": 2,
        }
    if action == CODEQL_ANALYZE:
        return inputs == {
            "upload": "never",
            "upload-database": False,
            "output": ".tool-cache/reports/codeql",
            "skip-queries": False,
            "ram": 4096,
            "threads": 2,
        }
    return False


def check_publication_workflow(name: str, value: dict[object, object]) -> list[WorkflowIssue]:
    """Inspect the top level of the one publication workflow.

    Publishing a Scorecard result needs an identity token, and the Scorecard
    service accepts a publishing workflow only without top-level environment
    variables or defaults and without workflow-level write permissions. This
    workflow is therefore held to its exact fields, triggers and empty
    top-level authority instead of the read-only workflow contract.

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
    reasons: list[WorkflowIssue] = []
    if set(value) != {"name", "on", "permissions", "jobs"}:
        reasons.append(WorkflowIssue(name, "publication_workflow_fields_not_selected"))
    if value.get("on") != PUBLICATION_TRIGGERS:
        reasons.append(WorkflowIssue(name, "publication_triggers_not_selected"))
    if value.get("permissions") != {}:
        reasons.append(WorkflowIssue(name, "workflow_permissions_not_empty"))
    return reasons


def _publication_job_issues(name: str, job: dict[object, object]) -> list[WorkflowIssue]:
    """Hold the publication job, the only one with an identity token, to its exact shape."""
    reasons: list[WorkflowIssue] = []
    if set(job) != {"name", "runs-on", "timeout-minutes", "if", "permissions", "steps"}:
        reasons.append(WorkflowIssue(name, "publication_job_fields_not_selected"))
    timeout = job.get("timeout-minutes")
    if type(timeout) is not int or not 1 <= timeout <= 90:
        reasons.append(WorkflowIssue(name, "job_timeout_unbounded"))
    if job.get("runs-on") != "ubuntu-24.04":
        reasons.append(WorkflowIssue(name, "runner_not_selected"))
    if job.get("permissions") != {"contents": "read", "id-token": "write"}:
        reasons.append(WorkflowIssue(name, "publication_permissions_not_selected"))
    if job.get("if") != PUBLICATION_SCOPE:
        reasons.append(WorkflowIssue(name, "publication_scope_changed"))
    if job.get("steps") != PUBLICATION_STEPS:
        reasons.append(WorkflowIssue(name, "publication_steps_not_selected"))
    return reasons


def check_package_workflow(name: str, value: dict[object, object]) -> list[WorkflowIssue]:
    """Hold the package publication workflow's top level to its exact contract.

    It exists only in the ``release_or_deployment`` lifecycle. It runs for a published release, or
    when dispatched on the tag itself, with no top-level authority, a never-cancelled concurrency
    group and the selected tooling environment.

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
    reasons: list[WorkflowIssue] = []
    group = _expression("github.workflow") + "-" + _expression("github.ref")
    expected = {
        "on": PACKAGE_TRIGGERS,
        "permissions": {},
        "concurrency": {"group": group, "cancel-in-progress": False},
        "defaults": {"run": {"shell": "bash"}},
        "env": _TOOLING_ENVIRONMENT,
    }
    if set(value) != {"name", "jobs", *expected}:
        reasons.append(WorkflowIssue(name, "package_workflow_fields_not_selected"))
    for field, selected in expected.items():
        if value.get(field) != selected:
            reasons.append(WorkflowIssue(name, f"package_workflow_{field}_not_selected"))
    return reasons


def check_package_jobs(name: str, jobs: dict[str, object]) -> list[WorkflowIssue]:
    """Hold the package publication jobs to their exact contracts.

    The release job only calls the release build at its pinned commit. The publish job runs in the
    ``pypi`` environment and uploads exactly the manifest-verified files.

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
        for job_id, job in PACKAGE_JOBS.items()
        if jobs.get(job_id) != job
    ]


def check_ci_jobs(name: str, jobs: dict[str, object]) -> list[WorkflowIssue]:
    """Hold every job of the sharded correctness workflow to its exact contract.

    The correctness workflow plans the test shards, runs the repository checks
    beside them, combines and verifies their evidence, records their durations
    from main and aggregates every result. Each job is compared with its exact
    selected definition, so any changed field, step, input, needs, condition or
    matrix refuses.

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
        for job_id, job in CI_JOBS.items()
        if jobs.get(job_id) != job
    ]


def check_job_policy(name: str, job: object) -> list[WorkflowIssue]:
    """Inspect one complete job against its selected role and bounded operations.

    Parameters
    ----------
    name : str
        Trusted repository-relative required workflow name.
    job : object
        Received YAML job object of one of the workflows whose operations are
        selected step by step, or of the Scorecard publication; every other
        workflow has its own exact contract.

    Returns
    -------
    list of WorkflowIssue
        Every observed job/step/source-policy violation.
    """
    publications = {filename for filename, role in ROLES.items() if role == "publication"}
    if name not in {".github/workflows/" + x for x in (*APPROVED_OPERATIONS, *publications)}:
        return [WorkflowIssue("workflow_policy", "workflow_name_not_selected")]
    reasons: list[WorkflowIssue] = []
    if not isinstance(job, dict):
        return [WorkflowIssue(name, "job_not_object")]
    if ROLES[Path(name).name] == "publication":
        return _publication_job_issues(name, job)
    allowed_job_keys = {
        "name",
        "runs-on",
        "timeout-minutes",
        "env",
        "steps",
        "permissions",
        "continue-on-error",
        "strategy",
        "if",
        "needs",
    }
    if set(job) - allowed_job_keys:
        reasons.append(WorkflowIssue(name, "job_fields_not_selected"))
    env = job.get("env")
    expected_env_keys = {"CI_JOB_CLASS", "CI_SOURCE_SCOPE"}
    if not isinstance(env, dict) or set(env) != expected_env_keys:
        reasons.append(WorkflowIssue(name, "job_environment_not_selected"))
    role = ROLES[Path(name).name]
    if (
        not isinstance(env, dict)
        or env.get("CI_JOB_CLASS") != role
        or env.get("CI_SOURCE_SCOPE") != "maintained-python-and-repository"
    ):
        reasons.append(WorkflowIssue(name, "job_scope_unclassified"))
    timeout = job.get("timeout-minutes")
    if type(timeout) is not int or not 1 <= timeout <= 90:
        reasons.append(WorkflowIssue(name, "job_timeout_unbounded"))
    if job.get("runs-on") != "ubuntu-24.04":
        reasons.append(WorkflowIssue(name, "runner_not_selected"))
    if "permissions" in job and job["permissions"] != {"contents": "read"}:
        reasons.append(WorkflowIssue(name, "job_permissions_not_read_only"))
    if job.get("continue-on-error", False) is not False:
        reasons.append(WorkflowIssue(name, "job_failure_hidden"))
    if "strategy" in job:
        strategy = job["strategy"]
        if not isinstance(strategy, dict) or strategy.get("fail-fast") is not False:
            reasons.append(WorkflowIssue(name, "matrix_cancels_evidence"))
        if strategy != {"fail-fast": False, "matrix": {"python-version": ["3.13.18"]}}:
            reasons.append(WorkflowIssue(name, "matrix_not_selected"))
    steps = job.get("steps")
    if not isinstance(steps, list) or not steps or len(steps) > 20:
        return [*reasons, WorkflowIssue(name, "steps_not_selected")]
    actions: list[str] = []
    operations: list[tuple[str, str]] = []
    runs: list[str] = []
    for step in steps:
        if not isinstance(step, dict):
            reasons.append(WorkflowIssue(name, "step_not_object"))
            continue
        if set(step) - {"name", "id", "uses", "with", "run", "env", "shell"}:
            reasons.append(WorkflowIssue(name, "step_fields_not_selected"))
        if "shell" in step and step["shell"] != "bash":
            reasons.append(WorkflowIssue(name, "step_shell_not_selected"))
        if any(key in step for key in ("if", "continue-on-error")):
            reasons.append(WorkflowIssue(name, "step_can_skip_required_work"))
        action = step.get("uses")
        command = step.get("run")
        if isinstance(action, str) and command is None:
            actions.append(action)
            operations.append(("uses", action))
            if "env" in step:
                reasons.append(WorkflowIssue(name, "action_environment_not_selected"))
            elif (
                not _hardening_selected(name, step)
                if action == HARDEN_RUNNER
                else not _action_valid(action, step.get("with"))
            ):
                reasons.append(WorkflowIssue(name, "action_or_inputs_not_selected"))
        elif isinstance(command, str) and action is None:
            runs.append(command)
            operations.append(("run", command))
            if step.get("env") is not None or "with" in step:
                reasons.append(WorkflowIssue(name, "command_environment_not_selected"))
        else:
            reasons.append(WorkflowIssue(name, "step_operation_ambiguous"))
    if operations != APPROVED_OPERATIONS[Path(name).name]:
        reasons.append(WorkflowIssue(name, "operation_sequence_not_selected"))
    required = {
        "pre-commit.yml": {"make hook-check", "make native-tools"},
        "docs.yml": {"make docs", "make accessibility"},
        "link-check.yml": {"make hosted-link-check"},
        "semgrep.yml": {"make semgrep", "make container-recipe"},
        "proofs.yml": {"make proofs"},
        "dependency-review.yml": set(),
        "security-audit.yml": {"make source-audit", "make native-tools"},
        "sbom.yml": {"make sbom", "make native-tools"},
        "codeql.yml": {CODEQL_VERDICT},
    }[Path(name).name]
    if CHECKOUT not in actions or not required.issubset(runs):
        reasons.append(WorkflowIssue(name, "required_surface_omitted"))
    if Path(name).name == "codeql.yml" and (
        CODEQL_INIT not in actions or CODEQL_ANALYZE not in actions
    ):
        reasons.append(WorkflowIssue(name, "codeql_analysis_omitted"))
    if "if" in job:
        reasons.append(WorkflowIssue(name, "required_job_can_skip"))
    return reasons
