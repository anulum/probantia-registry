# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — exact contract of the release build
"""Exact contract of the workflow that builds, rebuilds and signs a release.

``publish.yml`` calls this workflow on the release tag. One job builds the artefacts and the statements that go with them.
A second job builds the same tag on another machine, in an isolated build environment and without the first job's make
targets, and requires the same bytes. A third job, the only one with an identity token, signs the provenance of every
artefact and statement. It runs no code of the repository, so a build step cannot reach the token.
"""

from __future__ import annotations

from workflow_rules import (
    CHECKOUT,
    DOWNLOAD_ARTIFACT,
    HARDEN_AUDIT_STEP,
    MANIFEST_COMMAND,
    SETUP_UV,
    SETUP_UV_INPUTS,
    UPLOAD_ARTIFACT,
    WorkflowIssue,
    build_steps,
    expression,
    tooling_environment,
)

ATTEST = "actions/attest@1e69f48acb82d1966a394da916b4c1698aa569d6"
RELEASE_TRIGGERS: dict[str, object] = {
    "workflow_call": {
        "inputs": {
            "tag": {
                "description": "The release tag, v followed by the version.",
                "required": True,
                "type": "string",
            }
        },
        "outputs": {
            "dist-id": {
                "description": "The artefact with the files, their manifest and the statements.",
                "value": expression("jobs.build.outputs.dist-id"),
            }
        },
    }
}
_RUN = expression("github.run_id") + "-" + expression("github.run_attempt")
_UPLOAD = {"if-no-files-found": "error", "retention-days": 30, "include-hidden-files": True}


def _source_steps() -> list[dict[str, object]]:
    """Return the steps that read the exact tag with its history and create the locked tools without a cache."""
    source = {"ref": expression("github.ref"), "persist-credentials": False, "fetch-depth": 0}
    selected: dict[str, dict[str, object]] = {
        CHECKOUT: {"name": "Read the exact tagged source", "with": source},
        SETUP_UV: {"with": {**SETUP_UV_INPUTS, "enable-cache": False}},
    }
    return [step | selected.get(str(step.get("uses")), {}) for step in build_steps()]


def _receive() -> dict[str, object]:
    return {
        "name": "Receive the first build",
        "uses": DOWNLOAD_ARTIFACT,
        "with": {
            "artifact-ids": expression("needs.build.outputs.dist-id"),
            "path": ".tool-cache/release",
            "merge-multiple": True,
            "digest-mismatch": "error",
        },
    }


RELEASE_JOBS: dict[str, dict[str, object]] = {
    "build": {
        "name": "Build the release artefacts",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 20,
        "permissions": {"contents": "read"},
        "outputs": {"dist-id": expression("steps.dist-upload.outputs.artifact-id")},
        "env": {
            "CI_JOB_CLASS": "release-build",
            "CI_SOURCE_SCOPE": "maintained-python-and-repository",
        },
        "steps": [
            HARDEN_AUDIT_STEP,
            *_source_steps(),
            {
                "name": "Require the tag to be the checked-out release on main",
                "run": "make release-tag",
                "env": {
                    "RELEASE_TAG": expression("inputs.tag"),
                    "RELEASE_REF": expression("github.ref"),
                },
            },
            {"name": "Build the reproducible artefacts and their manifest", "run": "make dist"},
            {
                "name": "Write the ECMA-428 lifecycle and the CycloneDX VEX document with CVSS v4.0 and SSVC ratings",
                "run": "make release-statements",
            },
            {
                "id": "dist-upload",
                "name": "Hand over the artefacts, their manifest and the statements",
                "uses": UPLOAD_ARTIFACT,
                "with": {
                    "name": "release-dist-" + _RUN,
                    "path": (
                        ".tool-cache/release/dist/\n.tool-cache/release/manifest/\n"
                        ".tool-cache/release/assets/"
                    ),
                    **_UPLOAD,
                },
            },
        ],
    },
    "rebuild": {
        "name": "Build the tag again and compare",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 20,
        "needs": ["build"],
        "permissions": {"contents": "read"},
        "env": {"CI_JOB_CLASS": "release-rebuild", "CI_SOURCE_SCOPE": "release-artefacts"},
        "steps": [
            HARDEN_AUDIT_STEP,
            *_source_steps(),
            {
                "name": "Build the same tag in an isolated build environment",
                "run": (
                    "SOURCE_DATE_EPOCH=$(.venv/bin/python tools/release_check.py source-date-epoch)\n"
                    "export SOURCE_DATE_EPOCH\n"
                    "uv build --sdist --wheel --no-config --no-create-gitignore --require-hashes"
                    " --build-constraints requirements-dev.txt --python .venv/bin/python"
                    " --out-dir .tool-cache/rebuild/dist"
                ),
            },
            _receive(),
            {
                "id": "compare",
                "name": "Require the same files with the same bytes",
                "run": (
                    "cd .tool-cache/rebuild/dist\n"
                    "sha256sum -- * | tee ../SHA256SUMS\n"
                    "diff ../SHA256SUMS ../../release/manifest/SHA256SUMS"
                ),
            },
            {
                "name": "Explain a difference",
                "if": expression("failure() && steps.compare.outcome == 'failure'"),
                "run": (
                    "uv venv --python .venv/bin/python .tool-cache/diffoscope\n"
                    "uv pip sync --require-hashes --build-constraints requirements-diffoscope.txt"
                    " --python .tool-cache/diffoscope/bin/python requirements-diffoscope.txt\n"
                    ".tool-cache/diffoscope/bin/diffoscope --exclude-directory-metadata=yes"
                    " --text .tool-cache/rebuild/difference.txt"
                    " .tool-cache/release/dist .tool-cache/rebuild/dist"
                ),
            },
            {
                "name": "Keep the record of the comparison",
                "if": expression("!cancelled() && steps.compare.outcome != 'skipped'"),
                "uses": UPLOAD_ARTIFACT,
                "with": {
                    "name": "release-rebuild-" + _RUN,
                    "path": ".tool-cache/rebuild/",
                    **_UPLOAD,
                },
            },
        ],
    },
    "sign": {
        "name": "Sign the provenance",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 10,
        "needs": ["build", "rebuild"],
        "permissions": {"attestations": "write", "contents": "read", "id-token": "write"},
        "env": {"CI_JOB_CLASS": "release-provenance", "CI_SOURCE_SCOPE": "release-artefacts"},
        "steps": [
            HARDEN_AUDIT_STEP,
            _receive(),
            {"name": "Require exactly the manifest's files", "run": MANIFEST_COMMAND},
            {
                "id": "provenance",
                "name": "Sign the build provenance of every file",
                "uses": ATTEST,
                "with": {
                    "subject-path": ".tool-cache/release/dist/*\n.tool-cache/release/assets/*"
                },
            },
            {
                "name": "Name the signed provenance after the release",
                "run": (
                    "mkdir -p .tool-cache/provenance\n"
                    'cp -- "$BUNDLE" ".tool-cache/provenance/probantia_registry-${RELEASE_TAG#v}.sigstore.json"'
                ),
                "env": {
                    "BUNDLE": expression("steps.provenance.outputs.bundle-path"),
                    "RELEASE_TAG": expression("inputs.tag"),
                },
            },
            {
                "name": "Hand over the signed provenance",
                "uses": UPLOAD_ARTIFACT,
                "with": {
                    "name": "release-provenance-" + _RUN,
                    "path": ".tool-cache/provenance/",
                    **_UPLOAD,
                },
            },
        ],
    },
}


def check_release_workflow(name: str, value: dict[object, object]) -> list[WorkflowIssue]:
    """Hold the top level of the release build to its exact contract.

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
    expected: dict[str, object] = {
        "on": RELEASE_TRIGGERS,
        "permissions": {},
        "defaults": {"run": {"shell": "bash"}},
        "env": tooling_environment(),
    }
    reasons: list[WorkflowIssue] = []
    if set(value) != {"name", "jobs", *expected}:
        reasons.append(WorkflowIssue(name, "release_workflow_fields_not_selected"))
    for field, selected in expected.items():
        if value.get(field) != selected:
            reasons.append(WorkflowIssue(name, f"release_workflow_{field}_not_selected"))
    return reasons


def check_release_jobs(name: str, jobs: dict[str, object]) -> list[WorkflowIssue]:
    """Hold every job of the release build to its exact contract.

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
        for job_id, job in RELEASE_JOBS.items()
        if jobs.get(job_id) != job
    ]
