# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — documentation site publication tests
"""Hold the site workflow to its contract and run its two real operations against a local remote."""

from __future__ import annotations

import json
import os
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

from project_environment import environment_executable
from site_workflow_rules import PUSH_COMMAND, SITE_JOBS, check_site_jobs, check_site_workflow

ROOT = Path(__file__).resolve().parents[1]
NAME = ".github/workflows/pages.yml"
GIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "Site test",
    "GIT_AUTHOR_EMAIL": "site@example.invalid",
    "GIT_COMMITTER_NAME": "Site test",
    "GIT_COMMITTER_EMAIL": "site@example.invalid",
    "GIT_CONFIG_GLOBAL": "/dev/null",
}


def _document() -> dict[object, Any]:
    document: dict[object, Any] = yaml.safe_load((ROOT / NAME).read_text(encoding="utf-8"))
    return document


def _git(directory: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["/usr/bin/git", *arguments],
        cwd=directory,
        env={"PATH": "/usr/bin:/bin", "HOME": str(directory), **GIT_IDENTITY},
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
    )
    return completed.stdout.strip()


def test_the_actual_site_workflow_meets_its_exact_contract() -> None:
    """Admit the real workflow; only its publish job may write, and it installs nothing."""
    document = _document()
    assert check_site_workflow(NAME, document) == []
    assert check_site_jobs(NAME, document["jobs"]) == []
    assert set(document["jobs"]) == set(SITE_JOBS)
    assert document["jobs"]["build"]["permissions"] == {"contents": "read"}
    used = [step.get("uses", "") for step in document["jobs"]["publish"]["steps"]]
    assert [name.split("@")[0] for name in used] == [
        "step-security/harden-runner",
        "actions/download-artifact",
        "",
    ]


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("on", {"pull_request": {}}, "site_workflow_on_not_selected"),
        ("permissions", {"contents": "write"}, "site_workflow_permissions_not_selected"),
        ("concurrency", {}, "site_workflow_concurrency_not_selected"),
        ("defaults", {}, "site_workflow_defaults_not_selected"),
        ("env", {}, "site_workflow_env_not_selected"),
        ("extra", True, "site_workflow_fields_not_selected"),
    ],
)
def test_top_level_mutations_are_refused(field: str, value: object, code: str) -> None:
    """Refuse another trigger, top-level authority, cancellation or environment."""
    document = _document()
    document[field] = value
    assert [issue.code for issue in check_site_workflow(NAME, document)] == [code]


@pytest.mark.parametrize(
    ("job_id", "field", "value"),
    [
        ("build", "permissions", {"contents": "write"}),
        ("build", "if", "$" + "{{ always() }}"),
        ("publish", "permissions", {"contents": "write", "id-token": "write"}),
        ("publish", "needs", []),
        ("publish", "steps", []),
    ],
)
def test_job_mutations_are_refused(job_id: str, field: str, value: object) -> None:
    """Keep the write authority out of the build job and hold the publish job to its shape."""
    jobs = _document()["jobs"]
    jobs[job_id][field] = value
    assert [issue.code for issue in check_site_jobs(NAME, jobs)] == [
        job_id + "_job_contract_changed"
    ]


def _publish(work: Path, server: Path) -> subprocess.CompletedProcess[str]:
    """Run the publish job's own command against a server that is a local directory."""
    return subprocess.run(
        ["/bin/bash", "-e", "-o", "pipefail", "-c", PUSH_COMMAND],
        cwd=work,
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(work),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GH_TOKEN": "not-a-token",
            "GITHUB_SERVER_URL": str(server),
            "GITHUB_REPOSITORY": "owner/project",
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )


def test_the_publish_command_pushes_a_fast_forward_and_nothing_else(tmp_path: Path) -> None:
    """Publish a first and a second version for real, and refuse a branch that would lose one."""
    server = tmp_path / "server"
    remote = server / "owner/project.git"
    remote.mkdir(parents=True)
    _git(remote, "init", "--quiet", "--bare")
    source = tmp_path / "source"
    source.mkdir()
    _git(source, "init", "--quiet", "--initial-branch=gh-pages")
    heads: list[str] = []
    for number, parent in enumerate((None, None, "HEAD~1")):
        if parent is not None:
            _git(source, "reset", "--quiet", "--hard", parent)
        (source / "index.html").write_bytes(f"version {number}\n".encode())
        _git(source, "add", "index.html")
        _git(source, "commit", "--quiet", "--message", f"version {number}")
        heads.append(_git(source, "rev-parse", "HEAD"))
        work = tmp_path / f"job-{number}"
        (work / "site-bundle").mkdir(parents=True)
        _git(
            source, "bundle", "create", "--quiet", str(work / "site-bundle/site.bundle"), "gh-pages"
        )
        completed = _publish(work, server)
        published = _git(remote, "rev-parse", "refs/heads/gh-pages")
        if number < 2:
            assert completed.returncode == 0, completed.stderr
            assert published == heads[number]
        else:
            assert completed.returncode != 0 and "rejected" in completed.stderr
            assert published == heads[1]
    assert _git(remote, "for-each-ref", "--format=%(refname)") == "refs/heads/gh-pages"


def test_make_site_adds_this_version_to_the_remote_branch(tmp_path: Path) -> None:
    """Build the real site on an empty remote, then again on top of an older version."""
    remote = tmp_path / "remote.git"
    remote.mkdir()
    _git(remote, "init", "--quiet", "--bare")
    checkout = tmp_path / "checkout"
    _git(ROOT, "checkout-index", "--all", f"--prefix={checkout}/")
    _git(checkout, "init", "--quiet", "--initial-branch=main")
    _git(checkout, "add", "--all")
    _git(checkout, "commit", "--quiet", "--message", "source")
    _git(checkout, "remote", "add", "origin", str(remote))
    environment = ROOT / environment_executable("python").parents[1]

    def site() -> dict[str, list[str]]:
        completed = subprocess.run(
            ["/usr/bin/make", "site", f"PROJECT_ENVIRONMENT={environment}"],
            cwd=checkout,
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": str(tmp_path),
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "PYTHONDONTWRITEBYTECODE": "1",
                "LANG": os.environ.get("LANG", "C.UTF-8"),
            },
            capture_output=True,
            text=True,
            check=False,
            timeout=600,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        bundle = checkout / ".tool-cache/site-bundle/site.bundle"
        _git(remote, "fetch", "--quiet", str(bundle), "gh-pages:gh-pages")
        versions = json.loads(_git(remote, "show", "gh-pages:versions.json"))
        return {entry["version"]: entry["aliases"] for entry in versions}

    project = checkout / "pyproject.toml"
    text = project.read_text(encoding="utf-8")
    version = tomllib.loads(text)["project"]["version"]
    minor = version.rpartition(".")[0]
    assert site() == {minor: ["latest"]}
    assert "latest/" in _git(remote, "show", "gh-pages:index.html")
    tracked = set(_git(remote, "ls-tree", "-r", "--name-only", "gh-pages").splitlines())
    assert {f"{minor}/index.html", "latest/index.html", ".nojekyll"} <= tracked
    declared = f'version = "{version}"\n'
    assert text.count(declared) == 1
    project.write_bytes(text.replace(declared, 'version = "9.8.7"\n').encode())
    assert site() == {"9.8": ["latest"], minor: []}
