# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — real workflow job contracts
"""Mutate actual maintained workflow jobs through the public job-policy API."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml

from workflow_rules import (
    APPROVED_OPERATIONS,
    AUDIT_EGRESS_WORKFLOWS,
    CI_JOBS,
    EGRESS_CLASS,
    EGRESS_ENDPOINTS,
    HARDEN_AUDIT_STEP,
    HARDEN_STEPS,
    PYPI_PUBLISH,
    ROLES,
    WorkflowReport,
    check_ci_jobs,
    check_job_policy,
    check_package_jobs,
    check_package_workflow,
)
from workflow_yaml import load_workflow_yaml

ROOT = Path(__file__).resolve().parents[1]


def _job(filename: str) -> dict[str, object]:
    document = yaml.safe_load((ROOT / ".github/workflows" / filename).read_text())
    job: dict[str, object] = document["jobs"]["validation"]
    return job


def _link_check_job() -> dict[str, object]:
    """Return the single job of the repository's own link-check workflow."""
    name = ".github/workflows/link-check.yml"
    workflow = load_workflow_yaml((Path(__file__).resolve().parents[1] / name).read_bytes(), name)
    assert isinstance(workflow, dict)
    jobs = workflow["jobs"]
    assert isinstance(jobs, dict) and len(jobs) == 1
    job = next(iter(jobs.values()))
    assert isinstance(job, dict)
    return job


@pytest.mark.parametrize(
    "filename",
    [
        "pre-commit.yml",
        "docs.yml",
        "security-audit.yml",
        "codeql.yml",
        "sbom.yml",
    ],
)
def test_actual_complete_job_roles_and_selected_actions_are_admitted(filename: str) -> None:
    """Check every real required source job rather than a hand-written minimal job."""
    assert check_job_policy(".github/workflows/" + filename, _job(filename)) == []


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("env", {}, "job_scope_unclassified"),
        ("env", "not-an-object", "job_environment_not_selected"),
        ("timeout-minutes", 0, "job_timeout_unbounded"),
        ("timeout-minutes", True, "job_timeout_unbounded"),
        ("timeout-minutes", 31, "job_timeout_unbounded"),
        ("runs-on", "self-hosted", "runner_not_selected"),
        ("permissions", {"contents": "write"}, "job_permissions_not_read_only"),
        ("continue-on-error", True, "job_failure_hidden"),
        ("unknown-field", True, "job_fields_not_selected"),
        ("strategy", {}, "matrix_cancels_evidence"),
        ("strategy", "bad", "matrix_not_selected"),
        ("steps", [], "steps_not_selected"),
        ("steps", "bad", "steps_not_selected"),
        ("steps", [{}] * 21, "steps_not_selected"),
        ("steps", [None], "step_not_object"),
        ("if", "false", "required_job_can_skip"),
    ],
)
def test_real_job_field_failures_are_located_without_weakening_other_controls(
    field: str,
    value: object,
    code: str,
) -> None:
    """Reject unclassified scope, privilege, hidden failure and unbounded job mutations."""
    job = _job("security-audit.yml")
    job[field] = value
    reasons = check_job_policy(".github/workflows/security-audit.yml", job)
    assert code in {x.code for x in reasons}


def test_job_object_and_trusted_workflow_location_are_required() -> None:
    """Return authored errors for an unavailable job object or unselected workflow name."""
    assert (
        check_job_policy(".github/workflows/security-audit.yml", None)[0].code == "job_not_object"
    )
    assert check_job_policy("another.yml", {})[0].path == "workflow_policy"


def test_one_selected_matrix_preserves_evidence_and_cannot_add_environments() -> None:
    """Admit only the selected baseline row with fail-fast disabled."""
    job = _job("docs.yml")
    job["strategy"] = {"fail-fast": False, "matrix": {"python-version": ["3.13.18"]}}
    assert check_job_policy(".github/workflows/docs.yml", job) == []
    job["strategy"] = {"fail-fast": False, "matrix": {"python-version": ["3.13.18", "3.14"]}}
    assert "matrix_not_selected" in {
        x.code for x in check_job_policy(".github/workflows/docs.yml", job)
    }


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("if", "false", "step_can_skip_required_work"),
        ("continue-on-error", False, "step_fields_not_selected"),
        ("shell", "sh", "step_shell_not_selected"),
        ("run", "true", "step_operation_ambiguous"),
        ("uses", "actions/checkout@v7", "action_or_inputs_not_selected"),
        ("with", None, "action_or_inputs_not_selected"),
        ("env", {"OTHER": "value"}, "action_environment_not_selected"),
        ("unknown-field", 1, "step_fields_not_selected"),
    ],
)
def test_actual_step_admission_refuses_conditional_ambiguous_and_unselected_operations(
    field: str,
    value: object,
    code: str,
) -> None:
    """Exercise real checkout-step mutations through the complete job boundary."""
    job = _job("docs.yml")
    steps = job["steps"]
    assert isinstance(steps, list)
    step = steps[1]
    assert isinstance(step, dict)
    step[field] = value
    assert code in {x.code for x in check_job_policy(".github/workflows/docs.yml", job)}


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("version", "latest"),
        ("checksum", "0" * 64),
        ("python-version", "3.12.16"),
        ("python-arch", "aarch64"),
        ("cache-local-path", "/tmp/cache"),
        ("save-cache", True),
        ("enable-cache", False),
        ("download-from-astral-mirror", True),
        ("cache-dependency-glob", "*.py"),
        ("unexpected", "input"),
    ],
)
def test_uv_tool_cache_and_interpreter_selection_cannot_drift(key: str, value: object) -> None:
    """Refuse each actual setup input independently, keeping the remaining job intact."""
    job = _job("security-audit.yml")
    steps = job["steps"]
    assert isinstance(steps, list)
    settings = steps[3]["with"]
    settings[key] = value
    assert "action_or_inputs_not_selected" in {
        x.code for x in check_job_policy(".github/workflows/security-audit.yml", job)
    }


def test_required_commands_actions_order_and_environments_are_not_replaceable() -> None:
    """Keep the real operation sequence and command-specific runtime fixture."""
    original = _job("security-audit.yml")
    job = copy.deepcopy(original)
    steps = job["steps"]
    assert isinstance(steps, list)
    steps[-1]["run"] = "true"
    codes = {x.code for x in check_job_policy(".github/workflows/security-audit.yml", job)}
    assert {"required_surface_omitted", "operation_sequence_not_selected"} <= codes
    job = copy.deepcopy(original)
    steps = job["steps"]
    assert isinstance(steps, list)
    steps[-1]["env"] = {"PROBANTIA_REGISTRY_REJECTION_PYTHON": "unknown"}
    assert "command_environment_not_selected" in {
        x.code for x in check_job_policy(".github/workflows/security-audit.yml", job)
    }
    job = _job("docs.yml")
    steps = job["steps"]
    assert isinstance(steps, list)
    steps[1]["with"]["persist-credentials"] = True
    assert "action_or_inputs_not_selected" in {
        x.code for x in check_job_policy(".github/workflows/docs.yml", job)
    }


def test_real_codeql_analysis_cannot_be_dropped_or_published() -> None:
    """Retain the actual init/query execution and explicit no-upload settings."""
    job = _job("codeql.yml")
    steps = job["steps"]
    assert isinstance(steps, list)
    verdict = steps.pop()
    assert {"operation_sequence_not_selected", "required_surface_omitted"} <= {
        x.code for x in check_job_policy(".github/workflows/codeql.yml", job)
    }
    steps.append(verdict)
    steps[-2]["with"]["upload"] = "always"
    assert "action_or_inputs_not_selected" in {
        x.code for x in check_job_policy(".github/workflows/codeql.yml", job)
    }
    del steps[-2]
    assert "codeql_analysis_omitted" in {
        x.code for x in check_job_policy(".github/workflows/codeql.yml", job)
    }


def _publication() -> dict[str, object]:
    document = yaml.safe_load((ROOT / ".github/workflows/scorecard.yml").read_text())
    job: dict[str, object] = document["jobs"]["publication"]
    return job


def _publication_codes(job: object) -> set[str]:
    reasons = check_job_policy(".github/workflows/scorecard.yml", job)
    return {x.code for x in reasons}


def test_actual_publication_job_is_the_single_identity_token_exception() -> None:
    """Admit the real Scorecard publication job exactly as maintained."""
    assert _publication_codes(_publication()) == set()


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("env", {"CI_JOB_CLASS": "publication"}, "publication_job_fields_not_selected"),
        ("container", "ubuntu:24.04", "publication_job_fields_not_selected"),
        ("timeout-minutes", 0, "job_timeout_unbounded"),
        ("timeout-minutes", True, "job_timeout_unbounded"),
        ("runs-on", "self-hosted", "runner_not_selected"),
        ("permissions", {"contents": "read"}, "publication_permissions_not_selected"),
        (
            "permissions",
            {"contents": "read", "id-token": "write", "security-events": "write"},
            "publication_permissions_not_selected",
        ),
        ("if", "true", "publication_scope_changed"),
    ],
)
def test_publication_job_field_mutations_are_refused(field: str, value: object, code: str) -> None:
    """Refuse a job environment, a container, unbounded time, another runner, other authority or scope."""
    job = _publication()
    job[field] = value
    assert code in _publication_codes(job)


@pytest.mark.parametrize(
    ("index", "key", "value"),
    [
        (2, "uses", "ossf/scorecard-action@v2.6.0"),
        (
            2,
            "uses",
            "docker://ghcr.io/ossf/scorecard-action@sha256:"
            "7a62770a1e88f3bcaed20cbf9a57206c6531eb77653e415ca3c3c6e8d140877b",
        ),
        (2, "env", {"INPUT_PUBLISH_RESULTS": "true"}),
        (2, "if", "false"),
        (1, "with", {"persist-credentials": True, "fetch-depth": 0}),
        (1, "run", "true"),
    ],
)
def test_publication_step_mutations_are_refused(index: int, key: str, value: object) -> None:
    """Refuse a renamed or image-referenced action, a step environment, a skip and a run step."""
    job = _publication()
    steps = job["steps"]
    assert isinstance(steps, list)
    steps[index][key] = value
    assert "publication_steps_not_selected" in _publication_codes(job)


@pytest.mark.parametrize(
    ("key", "value"),
    [("publish_results", False), ("fail_on_publish_error", False), ("results_format", "sarif")],
)
def test_publication_inputs_are_exact(key: str, value: object) -> None:
    """Refuse turning publication off, hiding a rejected result or changing the result format."""
    job = _publication()
    steps = job["steps"]
    assert isinstance(steps, list)
    steps[2]["with"][key] = value
    assert "publication_steps_not_selected" in _publication_codes(job)


def test_publication_job_cannot_gain_or_lose_a_step() -> None:
    """Refuse an added upload step and a missing Scorecard step."""
    job = _publication()
    steps = job["steps"]
    assert isinstance(steps, list)
    steps.append(
        {
            "name": "Upload",
            "uses": "github/codeql-action/upload-sarif@536ab0cf61cdc964bbc218ac93b5274e7c297b2c",
            "with": {"sarif_file": "scorecard-results.json"},
        }
    )
    assert "publication_steps_not_selected" in _publication_codes(job)
    del steps[2:]
    assert "publication_steps_not_selected" in _publication_codes(job)


@pytest.mark.parametrize("filename", sorted(APPROVED_OPERATIONS))
def test_publication_action_and_identity_token_are_refused_in_read_only_jobs(filename: str) -> None:
    """Keep the publishing action and its identity token out of every workflow whose steps are selected singly."""
    publication_steps = _publication()["steps"]
    assert isinstance(publication_steps, list)
    job = _job(filename)
    steps = job["steps"]
    assert isinstance(steps, list)
    steps.append(copy.deepcopy(publication_steps[2]))
    codes = {x.code for x in check_job_policy(".github/workflows/" + filename, job)}
    assert "action_or_inputs_not_selected" in codes
    job = _job(filename)
    job["permissions"] = {"contents": "read", "id-token": "write"}
    codes = {x.code for x in check_job_policy(".github/workflows/" + filename, job)}
    assert "job_permissions_not_read_only" in codes


@pytest.mark.parametrize(
    "replacement",
    [
        "",
        "--build-constraints requirements-rejection.txt ",
        "--build-constraints /tmp/build-constraints.txt ",
    ],
)
def test_source_build_constraints_cannot_be_omitted_or_replaced(replacement: str) -> None:
    """Refuse a real bootstrap job that stops enforcing the selected build graph.

    Parameters
    ----------
    replacement : str
        Missing or alternate constraint selection in an otherwise valid job.
    """
    job = _job("security-audit.yml")
    steps = job["steps"]
    assert isinstance(steps, list)
    command = steps[4]["run"]
    steps[4]["run"] = command.replace("--build-constraints requirements-dev.txt ", replacement)
    assert "operation_sequence_not_selected" in {
        x.code for x in check_job_policy(".github/workflows/security-audit.yml", job)
    }


def _ci_jobs() -> dict[str, object]:
    document = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    jobs: dict[str, object] = document["jobs"]
    return jobs


def _ci_codes(jobs: dict[str, object]) -> set[str]:
    return {x.code for x in check_ci_jobs(".github/workflows/ci.yml", jobs)}


def test_actual_sharded_correctness_jobs_meet_their_exact_contract() -> None:
    """Admit the real plan, checks, shard, combine, coverage, record and aggregate jobs."""
    assert _ci_codes(_ci_jobs()) == set()
    report = WorkflowReport(tuple(check_ci_jobs(".github/workflows/ci.yml", {})))
    assert report.exit_code == 2 and report.as_dict()["status"] == "refused"
    assert len(report.reasons) == len(CI_JOBS) == 7
    validation = _ci_jobs()["validation"]
    assert check_job_policy(".github/workflows/ci.yml", validation)[0].code == (
        "workflow_name_not_selected"
    )


@pytest.mark.parametrize(
    ("job_id", "field", "value"),
    [
        ("plan", "outputs", {}),
        ("validation", "permissions", {"contents": "write"}),
        ("validation", "continue-on-error", True),
        ("shard", "strategy", {"fail-fast": False, "matrix": {"shard": [0, 1, 2]}}),
        ("shard", "strategy", {"fail-fast": True, "matrix": {"shard": [0, 1, 2, 3]}}),
        ("combine", "needs", ["plan", "shard"]),
        ("combine", "outputs", {}),
        ("coverage", "continue-on-error", True),
        ("coverage", "permissions", {"contents": "write", "id-token": "write"}),
        ("coverage", "if", "$" + "{{ always() }}"),
        ("record", "if", "$" + "{{ always() }}"),
        ("gate", "if", "$" + "{{ success() }}"),
        ("gate", "needs", ["plan", "validation", "shard", "combine"]),
        ("gate", "needs", ["plan", "validation", "shard", "combine", "record", "coverage"]),
    ],
)
def test_sharded_job_field_mutations_are_refused(job_id: str, field: str, value: object) -> None:
    """Refuse changed outputs, authority, hidden failure, matrix, needs and conditions."""
    jobs = _ci_jobs()
    job = jobs[job_id]
    assert isinstance(job, dict)
    job[field] = value
    assert _ci_codes(jobs) == {job_id + "_job_contract_changed"}


@pytest.mark.parametrize(
    ("job_id", "index", "key", "value"),
    [
        ("plan", 5, "key", "shard-timings-coverage"),
        ("plan", 7, "if-no-files-found", "warn"),
        ("validation", 8, "include-hidden-files", False),
        ("shard", 7, "digest-mismatch", "ignore"),
        ("shard", 9, "retention-days", 90),
        ("combine", 7, "pattern", "shard-report-*"),
        ("combine", 7, "pattern", "shard-report-" + "$" + "{{ github.run_attempt }}-*"),
        ("coverage", 3, "digest-mismatch", "ignore"),
        ("coverage", 5, "use_oidc", False),
        ("coverage", 5, "disable_search", False),
        ("coverage", 5, "fail_ci_if_error", False),
        ("record", 8, "key", "shard-timings-coverage"),
    ],
)
def test_sharded_action_input_mutations_are_refused(
    job_id: str, index: int, key: str, value: object
) -> None:
    """Refuse an unpinned cache key, a hidden missing file, a skipped digest check and others."""
    jobs = _ci_jobs()
    job = jobs[job_id]
    assert isinstance(job, dict)
    job["steps"][index]["with"][key] = value
    assert _ci_codes(jobs) == {job_id + "_job_contract_changed"}


def test_the_coverage_publication_decides_no_result_and_holds_the_identity_alone() -> None:
    """Keep the publication out of every other job, the identity out of every job but it, and no failure hidden."""
    jobs = _ci_jobs()
    waiting = {
        name
        for name, job in jobs.items()
        if isinstance(job, dict) and "coverage" in job.get("needs", [])
    }
    assert waiting == set()
    entitled = {
        name for name, job in jobs.items() if isinstance(job, dict) and "permissions" in job
    }
    assert entitled == {"coverage"}
    assert not any("continue-on-error" in job for job in jobs.values() if isinstance(job, dict))
    coverage = jobs["coverage"]
    assert isinstance(coverage, dict)
    commands = [step["run"] for step in coverage["steps"] if "run" in step]
    assert [command.split()[0] for command in commands] == ["mkdir", "make"]
    assert commands[1] == "make coverage-uploader"


def test_the_uploader_is_the_recorded_program_and_its_settings_only_show() -> None:
    """Hold the recipe to the recorded release and digest, and the service's settings to display alone."""
    record = json.loads((ROOT / "workflow-provenance.json").read_text(encoding="utf-8"))
    uploader = record["coverage_uploader"]
    digest = uploader["github_release_digest"].removeprefix("sha256:")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    address = f"/codecov-cli/releases/download/{uploader['release_tag']}/{uploader['file']} "
    assert makefile.count(address) == 1
    assert f"--max-filesize {uploader['bytes']} " in makefile
    target = CI_JOBS["coverage"]["steps"]
    assert isinstance(target, list)
    assert f"'{digest}' {target[-1]['with']['binary']} | sha256sum --check --strict" in makefile
    assert makefile.count(digest) == 2
    settings = yaml.safe_load((ROOT / "codecov.yml").read_text(encoding="utf-8"))
    assert settings == {
        "coverage": {"status": {"project": False, "patch": False}},
        "comment": False,
        "github_checks": False,
    }


def test_sharded_commands_and_the_aggregate_are_exact() -> None:
    """Refuse another shard command, its environment and an aggregate that accepts less."""
    jobs = _ci_jobs()
    shard = jobs["shard"]
    gate = jobs["gate"]
    assert isinstance(shard, dict) and isinstance(gate, dict)
    shard["steps"][8]["env"]["SHARD"] = "0"
    gate["steps"][1]["run"] = 'test "$COMBINE_RESULT" = success'
    assert _ci_codes(jobs) == {"shard_job_contract_changed", "gate_job_contract_changed"}


def _package_document() -> dict[object, object]:
    name = ".github/workflows/publish.yml"
    value = load_workflow_yaml((ROOT / name).read_bytes(), name)
    assert isinstance(value, dict)
    return value


def test_actual_package_publication_meets_its_exact_contract() -> None:
    """Admit the real publish workflow, present only after the release transition."""
    document = _package_document()
    jobs = document["jobs"]
    assert isinstance(jobs, dict)
    assert ROLES["publish.yml"] == "package-publication"
    assert check_package_workflow(".github/workflows/publish.yml", document) == []
    assert check_package_jobs(".github/workflows/publish.yml", jobs) == []


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("permissions", {"contents": "write"}, "package_workflow_permissions_not_selected"),
        ("on", {"push": {}}, "package_workflow_on_not_selected"),
        (
            "concurrency",
            {"group": "x", "cancel-in-progress": True},
            "package_workflow_concurrency_not_selected",
        ),
        ("defaults", {}, "package_workflow_defaults_not_selected"),
        ("env", {}, "package_workflow_env_not_selected"),
        ("extra", True, "package_workflow_fields_not_selected"),
    ],
)
def test_package_workflow_top_level_mutations_are_refused(
    field: str, value: object, code: str
) -> None:
    """Refuse other triggers, any top-level authority, cancellation and another environment."""
    document = _package_document()
    document[field] = value
    assert code in {
        x.code for x in check_package_workflow(".github/workflows/publish.yml", document)
    }


@pytest.mark.parametrize(
    ("job_id", "field", "value"),
    [
        ("release", "permissions", {"contents": "write", "id-token": "write"}),
        ("release", "uses", "./.github/workflows/release-build.yml"),
        ("release", "secrets", "inherit"),
        ("publish", "environment", "other"),
        ("publish", "permissions", {"id-token": "write", "contents": "write"}),
        ("publish", "needs", []),
        ("publish", "if", "$" + "{{ always() }}"),
    ],
)
def test_package_job_mutations_are_refused(job_id: str, field: str, value: object) -> None:
    """Hold the call of the release build and the publish job to their exact shapes."""
    jobs = _package_document()["jobs"]
    assert isinstance(jobs, dict)
    jobs[job_id][field] = value
    codes = {x.code for x in check_package_jobs(".github/workflows/publish.yml", jobs)}
    assert codes == {job_id + "_job_contract_changed"}


def test_publish_action_is_refused_in_read_only_jobs() -> None:
    """Refuse the PyPI publish action in any read-only workflow."""
    job = _job("docs.yml")
    steps = job["steps"]
    assert isinstance(steps, list)
    steps.append({"uses": PYPI_PUBLISH, "with": {"packages-dir": "dist/"}})
    codes = {x.code for x in check_job_policy(".github/workflows/docs.yml", job)}
    assert "action_or_inputs_not_selected" in codes


@pytest.mark.parametrize(
    "inputs",
    [{"egress-policy": "block"}, {"egress-policy": "audit", "disable-telemetry": "true"}, {}],
)
def test_the_egress_step_admits_only_its_selected_inputs(inputs: dict[str, object]) -> None:
    """Refuse another egress policy, an added input or no input on a job's hardening step."""
    job = _job("docs.yml")
    steps = job["steps"]
    assert isinstance(steps, list)
    steps[0]["with"] = inputs
    assert "action_or_inputs_not_selected" in {
        x.code for x in check_job_policy(".github/workflows/docs.yml", job)
    }


def test_a_job_without_the_egress_step_is_refused() -> None:
    """Refuse a job whose hardening step was removed."""
    job = _job("docs.yml")
    steps = job["steps"]
    assert isinstance(steps, list)
    del steps[0]
    assert "operation_sequence_not_selected" in {
        x.code for x in check_job_policy(".github/workflows/docs.yml", job)
    }


@pytest.mark.parametrize(
    "filename", ["docs.yml", "pre-commit.yml", "sbom.yml", "security-audit.yml", "codeql.yml"]
)
def test_each_read_only_workflow_blocks_egress_outside_its_own_recorded_endpoints(
    filename: str,
) -> None:
    """Hold each real hardening step to block mode, its own endpoint class and its exact name."""
    job = _job(filename)
    steps = job["steps"]
    assert isinstance(steps, list)
    assert steps[0] == HARDEN_STEPS[EGRESS_CLASS[filename]]
    assert steps[0]["with"]["egress-policy"] == "block"
    assert steps[0]["with"]["allowed-endpoints"].split() == list(
        EGRESS_ENDPOINTS[EGRESS_CLASS[filename]]
    )


@pytest.mark.parametrize(
    "change",
    [
        {"with": HARDEN_STEPS["tooling-osv"]["with"]},
        {"with": HARDEN_STEPS["tooling-github-api"]["with"]},
        {"with": HARDEN_STEPS["none"]["with"]},
        {"with": HARDEN_AUDIT_STEP["with"]},
        {"name": HARDEN_AUDIT_STEP["name"]},
        {
            "with": {
                "egress-policy": "block",
                "allowed-endpoints": " ".join([*EGRESS_ENDPOINTS["tooling"], "example.org:443"]),
            }
        },
    ],
)
def test_another_endpoint_list_policy_or_step_name_is_refused(change: dict[str, object]) -> None:
    """Refuse another class's list, an added endpoint, no list, audit mode and the audit step's name."""
    job = _job("docs.yml")
    steps = job["steps"]
    assert isinstance(steps, list)
    steps[0].update(change)
    assert "action_or_inputs_not_selected" in {
        x.code for x in check_job_policy(".github/workflows/docs.yml", job)
    }


def test_the_correctness_jobs_block_egress_and_the_gate_allows_no_endpoint() -> None:
    """Hold every correctness job to its class, and the gate job to block mode with no endpoint."""
    classes = {name: "tooling" for name in CI_JOBS}
    classes.update(validation="tooling-osv", coverage="coverage", gate="none")
    for name, job in CI_JOBS.items():
        steps = job["steps"]
        assert isinstance(steps, list)
        assert steps[0] == HARDEN_STEPS[classes[name]]
    assert HARDEN_STEPS["none"]["with"] == {"egress-policy": "block"}
    document = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    jobs = document["jobs"]
    jobs["gate"]["steps"][0]["with"]["allowed-endpoints"] = "github.com:443"
    assert {x.code for x in check_ci_jobs(".github/workflows/ci.yml", jobs)} == {
        "gate_job_contract_changed"
    }


def test_the_link_check_keeps_audit_mode_and_refuses_an_allow_list() -> None:
    """Admit only the audit step for the external-link check: its hosts are whatever the documentation links to."""
    job = copy.deepcopy(_link_check_job())
    assert check_job_policy(".github/workflows/link-check.yml", job) == []
    steps = job["steps"]
    assert isinstance(steps, list)
    steps[0] = HARDEN_STEPS["tooling"]
    assert [x.code for x in check_job_policy(".github/workflows/link-check.yml", job)] == [
        "action_or_inputs_not_selected"
    ]


def test_a_workflow_without_an_egress_class_is_refused_not_looked_up() -> None:
    """Judge a job only under a name whose operations and egress are selected, and refuse every other name."""
    judged = {name for name, role in ROLES.items() if role == "publication"} | set(
        APPROVED_OPERATIONS
    )
    assert set(APPROVED_OPERATIONS) == set(EGRESS_CLASS) | AUDIT_EGRESS_WORKFLOWS
    job = {"steps": [HARDEN_AUDIT_STEP]}
    for name in (*ROLES, "unselected.yml"):
        codes = [x.code for x in check_job_policy(".github/workflows/" + name, job)]
        assert (codes == ["workflow_name_not_selected"]) == (name not in judged)


def test_the_package_publication_job_keeps_audit_mode_until_a_release_records_it() -> None:
    """Keep the unrecorded publication job in audit mode, and refuse block mode there."""
    jobs = _package_document()["jobs"]
    assert isinstance(jobs, dict)
    assert jobs["publish"]["steps"][0] == HARDEN_AUDIT_STEP
    jobs["publish"]["steps"][0] = copy.deepcopy(HARDEN_STEPS["tooling"])
    assert {x.code for x in check_package_jobs(".github/workflows/publish.yml", jobs)} == {
        "publish_job_contract_changed"
    }


@pytest.mark.parametrize(
    "inputs",
    [
        {"fail-on-severity": "critical", "comment-summary-in-pr": "never"},
        {"fail-on-severity": "low"},
        {"fail-on-severity": "low", "comment-summary-in-pr": "always"},
        {"fail-on-severity": "low", "comment-summary-in-pr": "never", "warn-only": True},
    ],
)
def test_the_dependency_review_inputs_cannot_drift(inputs: dict[str, object]) -> None:
    """Refuse a review that tolerates a severity, posts comments, only warns or drops an input."""
    name = ".github/workflows/dependency-review.yml"
    job = _job("dependency-review.yml")
    assert check_job_policy(name, job) == []
    steps = job["steps"]
    assert isinstance(steps, list)
    steps[-1]["with"] = inputs
    assert [x.code for x in check_job_policy(name, job)] == ["action_or_inputs_not_selected"]


def test_the_record_names_the_lists_and_the_jobs_in_audit_mode() -> None:
    """Hold the recorded lists to the enforced ones, and the recorded audit jobs to the real workflows."""
    record = json.loads((ROOT / "workflow-provenance.json").read_text(encoding="utf-8"))
    lists = record["egress_allow_lists"]
    assert {name: tuple(hosts) for name, hosts in lists["endpoints"].items()} == EGRESS_ENDPOINTS
    audited = {
        f"{path.name} {name}"
        for path in (ROOT / ".github/workflows").glob("*.yml")
        for name, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items()
        if HARDEN_AUDIT_STEP in job.get("steps", [])
    }
    assert set(lists["audit_mode_kept_for"]) == audited


@pytest.mark.parametrize("filename", ["semgrep.yml", "dependency-review.yml"])
def test_a_job_without_a_complete_record_keeps_audit_mode(filename: str) -> None:
    """Admit only the audit step while the recorded runs of a job do not show every endpoint."""
    name = ".github/workflows/" + filename
    job = _job(filename)
    assert check_job_policy(name, job) == []
    assert filename not in EGRESS_CLASS
    steps = job["steps"]
    assert isinstance(steps, list)
    steps[0] = HARDEN_STEPS["tooling"]
    assert [x.code for x in check_job_policy(name, job)] == ["action_or_inputs_not_selected"]
