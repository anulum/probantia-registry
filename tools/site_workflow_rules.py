# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — contract of the documentation site's workflow
"""Hold the workflow that publishes the documentation site to its exact contract.

The build job installs the locked tools and holds no write authority. The publish job may write to
the repository, so it runs git alone: it installs nothing, checks nothing out and pushes one branch,
which it received as a git bundle, as a fast-forward.
"""

from __future__ import annotations

from workflow_rules import (
    DOWNLOAD_ARTIFACT,
    HARDEN_AUDIT_STEP,
    HARDEN_STEPS,
    UPLOAD_ARTIFACT,
    WorkflowIssue,
    build_steps,
    expression,
    tooling_environment,
)

SITE_TRIGGERS: dict[str, object] = {"push": {"branches": ["main"]}, "workflow_dispatch": {}}
_RUN = expression("github.run_id") + "-" + expression("github.run_attempt")
#: The token goes to git through its environment, so it is in no argument, file or remote address.
PUSH_COMMAND = (
    "git init --quiet site\n"
    "cd site\n"
    "git fetch --quiet ../site-bundle/site.bundle gh-pages\n"
    "authorization=$(printf 'x-access-token:%s' \"$GH_TOKEN\" | base64 --wrap=0)\n"
    'export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="http.$GITHUB_SERVER_URL/.extraheader"\n'
    'export GIT_CONFIG_VALUE_0="Authorization: Basic $authorization"\n'
    'git push "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY.git" FETCH_HEAD:refs/heads/gh-pages'
)
SITE_JOBS: dict[str, dict[str, object]] = {
    "build": {
        "name": "Build the versioned site",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 20,
        "if": expression("github.ref == 'refs/heads/main'"),
        "permissions": {"contents": "read"},
        "outputs": {"site-id": expression("steps.site-upload.outputs.artifact-id")},
        "env": {
            "CI_JOB_CLASS": "documentation-site",
            "CI_SOURCE_SCOPE": "maintained-python-and-repository",
        },
        "steps": [
            HARDEN_STEPS["tooling"],
            *build_steps(),
            {"name": "Build and check the real documentation", "run": "make docs"},
            {"name": "Add this version to the site branch", "run": "make site"},
            {
                "id": "site-upload",
                "name": "Hand the site branch to the publish job",
                "uses": UPLOAD_ARTIFACT,
                "with": {
                    "name": "site-" + _RUN,
                    "path": ".tool-cache/site-bundle/",
                    "if-no-files-found": "error",
                    "retention-days": 7,
                    "include-hidden-files": True,
                },
            },
        ],
    },
    "publish": {
        "name": "Publish the site branch",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 10,
        "needs": ["build"],
        "permissions": {"contents": "write"},
        "env": {"CI_JOB_CLASS": "site-publication", "CI_SOURCE_SCOPE": "built-site"},
        "steps": [
            HARDEN_AUDIT_STEP,
            {
                "name": "Receive the site branch",
                "uses": DOWNLOAD_ARTIFACT,
                "with": {
                    "artifact-ids": expression("needs.build.outputs.site-id"),
                    "path": "site-bundle",
                    "merge-multiple": True,
                    "digest-mismatch": "error",
                },
            },
            {
                "name": "Push the site branch and nothing else",
                "run": PUSH_COMMAND,
                "env": {"GH_TOKEN": expression("github.token")},
            },
        ],
    },
}


def check_site_workflow(name: str, value: dict[object, object]) -> list[WorkflowIssue]:
    """Hold the site workflow's top level to its exact contract.

    It runs for a push to main or a dispatch, with no top-level authority and a concurrency group
    that never cancels a running publication.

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
        "on": SITE_TRIGGERS,
        "permissions": {},
        "concurrency": {"group": group, "cancel-in-progress": False},
        "defaults": {"run": {"shell": "bash"}},
        "env": tooling_environment(),
    }
    reasons: list[WorkflowIssue] = []
    if set(value) != {"name", "jobs", *expected}:
        reasons.append(WorkflowIssue(name, "site_workflow_fields_not_selected"))
    for field, selected in expected.items():
        if value.get(field) != selected:
            reasons.append(WorkflowIssue(name, f"site_workflow_{field}_not_selected"))
    return reasons


def check_site_jobs(name: str, jobs: dict[str, object]) -> list[WorkflowIssue]:
    """Hold the two jobs of the site workflow to their exact contracts.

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
        for job_id, job in SITE_JOBS.items()
        if jobs.get(job_id) != job
    ]
