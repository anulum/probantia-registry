# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2027 Miroslav Šotek. All rights reserved.
# © Code 2020–2027 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — repository inventory
"""Define the bounded initial repository cohort and safe inventory diagnostics."""

from __future__ import annotations

import hashlib
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

REQUIRED_PATHS = frozenset(
    (
        ".editorconfig",
        ".gitattributes",
        ".github/CODEOWNERS",
        ".github/FUNDING.yml",
        ".github/ISSUE_TEMPLATE/bug_report.yml",
        ".github/ISSUE_TEMPLATE/config.yml",
        ".github/ISSUE_TEMPLATE/feature_request.yml",
        ".github/dependabot.yml",
        ".github/pull_request_template.md",
        ".github/workflows/ci.yml",
        ".github/workflows/codeql.yml",
        ".github/workflows/docs.yml",
        ".github/workflows/pre-commit.yml",
        ".github/workflows/sbom.yml",
        ".github/workflows/scorecard.yml",
        ".github/workflows/link-check.yml",
        ".github/workflows/security-audit.yml",
        ".gitignore",
        ".pre-commit-config.yaml",
        ".zenodo.json",
        "ARCHITECTURE.md",
        "CHANGELOG.md",
        "CITATION.cff",
        "CODE_OF_CONDUCT.md",
        "CONTRIBUTING.md",
        "CONTRIBUTORS.md",
        "GOVERNANCE.md",
        "LICENSE",
        "LICENSES",
        "Makefile",
        "NOTICE.md",
        "README.md",
        "RELEASING.md",
        "REUSE.toml",
        "ROADMAP.md",
        "SECURITY.md",
        "SUPPORT.md",
        "VALIDATION.md",
        "changelog.d/README.md",
        "docs/ARCHITECTURE.md",
        "docs/THREAT_MODEL.md",
        "docs/adr/0001-repository-boundary.md",
        "pyproject.toml",
        "requirements-dev.txt",
        "tests",
        "tools/preflight.py",
        "repository-domain.json",
        "schemas/repository-domain.schema.json",
        "capability-inventory.json",
        "mkdocs.yml",
        "tools/check_repository_metadata.py",
        "tools/check_source_provenance.py",
        "tools/check_workflow_policy.py",
        "tools/check_dependency_alignment.py",
        "tools/check_documentation.py",
        "tools/check_repository_inventory.py",
        "docs/assets/anulum_logo.png",
        "docs/assets/anulum_logo_company.jpg",
        "docs/assets/brand/PROTOSCIENCE.svg",
        "docs/assets/brand/PROTOSCIENCE_transparent.png",
        "docs/assets/brand/SDE_emblem_color.svg",
        "docs/assets/brand/SDE_emblem_color_2048.png",
        "docs/assets/brand/SDE_emblem_white.svg",
        "docs/assets/brand/SDE_emblem_white_2048.png",
        "docs/assets/brand/SDE_logo_color.svg",
        "docs/assets/brand/SDE_logo_color_2048.png",
        "docs/assets/brand/SDE_logo_white.svg",
        "docs/assets/brand/SDE_logo_white_2048.png",
        "docs/assets/brand/anulum_aaa.svg",
        "docs/assets/brand/anulum_aaa_transparent.png",
        "docs/assets/fortis_studio_logo.jpg",
        "docs/assets/probantia_registry_header.png",
        "docs/assets/protoscience_logo.png",
        "repository-domain.json.license",
        "schemas/repository-domain.schema.json.license",
        "capability-inventory.json.license",
        ".zenodo.json.license",
        "requirements-dev.in",
        "dependency-provenance.json",
        "dependency-provenance.json.license",
        "docs/index.md",
        "docs/validation-tooling.md",
        "tests/test_repository_metadata.py",
        "tests/test_source_provenance.py",
        "tests/test_workflow_policy.py",
        "tests/test_dependency_alignment.py",
        "pylock.dev.toml",
        "tests/temporary_directory.py",
        "tests/declared_dependencies.py",
        "tests/test_dead_code_report.py",
        "tests/test_development_lock_export.py",
        "tests/test_discipline_lanes.py",
        "tests/test_properties.py",
        "tools/dead_code_report.py",
        "tests/test_analysis_report.py",
        "tools/analysis_report.py",
        "tests/test_link_report.py",
        "tools/link_report.py",
        "tests/test_api_diff.py",
        "tools/api_diff.py",
        ".github/workflows/pages.yml",
        "tests/test_python_support.py",
        "tests/test_site_workflow.py",
        "tools/site_workflow_rules.py",
        ".github/workflows/benchmarks.yml",
        ".github/workflows/compatibility.yml",
        "benchmarks/measure.py",
        "docs/tutorials/first-report.md",
        "tests/__snapshots__/test_report_snapshots.ambr",
        "tests/test_measure.py",
        "tests/test_recorded_texts.py",
        "tests/test_report_snapshots.py",
        "tests/test_scheduled_workflows.py",
        "tools/scheduled_workflow_rules.py",
        "requirements-diffoscope.in",
        "requirements-diffoscope.txt",
        "tests/test_release_statements.py",
        "tests/test_release_workflow.py",
        "tools/release_statements.py",
        "tools/release_workflow_rules.py",
        "vulnerability-analyses.json",
        "vulnerability-analyses.json.license",
        ".clusterfuzzlite/Dockerfile",
        ".clusterfuzzlite/build.sh",
        ".clusterfuzzlite/project.yaml",
        ".github/workflows/fuzzing.yml",
        "requirements-fuzz.in",
        "requirements-fuzz.txt",
        "tests/test_fuzz_checks.py",
        "tools/fuzz_checks.py",
        "tests/test_user_journeys.py",
        "tests/test_documentation.py",
        "tests/test_repository_inventory.py",
        "tests/test_preflight.py",
    )
)
PUBLIC_PATHS = REQUIRED_PATHS | frozenset(
    (
        "LICENSES/AGPL-3.0-or-later.txt",
        "LICENSES/LicenseRef-Owner-Supplied-Emblem.txt",
        "LICENSES/MPL-2.0.txt",
        "vendor/axe-core-4.14.1/LICENSE",
        "vendor/axe-core-4.14.1/axe.min.js",
        "native-tool-provenance.json",
        "native-tool-provenance.json.license",
        "requirements-rejection.in",
        "requirements-rejection.txt",
        "tests/test_command_runner.py",
        "tests/test_process_exit.py",
        "tests/test_documentation_html.py",
        "tests/test_documentation_policy.py",
        "tests/test_documentation_hooks.py",
        "tests/test_native_tools.py",
        "tests/test_preflight_checks.py",
        "tests/test_repository_git.py",
        "tests/test_repository_policy.py",
        "tests/test_repository_tree.py",
        "tests/test_workflow_rules.py",
        "tests/test_workflow_yaml.py",
        "tools/bootstrap_native_tools.py",
        "tools/check_accessibility.py",
        "tests/test_accessibility.py",
        "lychee.toml",
        "codecov.yml",
        ".devcontainer/devcontainer.json",
        ".devcontainer/devcontainer.json.license",
        ".devcontainer/setup.sh",
        "tests/test_devcontainer.py",
        "tools/osv_audit.py",
        "tests/test_osv_audit.py",
        "tools/project_environment.py",
        "tests/test_project_environment.py",
        "tools/command_runner.py",
        "tools/process_exit.py",
        "tools/documentation_html.py",
        "tools/documentation_policy.py",
        "tools/documentation_hooks.py",
        "tools/preflight_checks.py",
        "tools/repository_git.py",
        "tools/repository_policy.py",
        "tools/repository_tree.py",
        "tools/workflow_rules.py",
        "tools/workflow_yaml.py",
        "tools/ci_shards.py",
        "tools/shard_observations.py",
        "tests/test_ci_shards.py",
        "tests/test_shard_observations.py",
        "tools/release_check.py",
        "tests/test_release_check.py",
        ".github/workflows/publish.yml",
        ".github/workflows/release-build.yml",
        "docs/api/command.md",
        "docs/api/describe.md",
        "docs/api/graph.md",
        "docs/api/store.md",
        "docs/api/questions.md",
        "docs/api/chronology.md",
        "docs/tutorials/keep-a-store.md",
        "docs/tutorials/ask-a-store.md",
        "docs/tutorials/write-a-graph.md",
        "docs/tutorials/show-the-order.md",
        "docs/package.md",
        "src/probantia_registry/__init__.py",
        "src/probantia_registry/_closed_form.py",
        "src/probantia_registry/_command_report.py",
        "src/probantia_registry/_cycles.py",
        "src/probantia_registry/_entries.py",
        "src/probantia_registry/_events.py",
        "src/probantia_registry/_git.py",
        "src/probantia_registry/_graph_add.py",
        "src/probantia_registry/_graph_rules.py",
        "src/probantia_registry/_links.py",
        "src/probantia_registry/_log_proof.py",
        "src/probantia_registry/_reading.py",
        "src/probantia_registry/_store_add.py",
        "src/probantia_registry/_store_files.py",
        "src/probantia_registry/answers.py",
        "src/probantia_registry/_strict_json.py",
        "src/probantia_registry/chronology.py",
        "src/probantia_registry/command.py",
        "src/probantia_registry/describe.py",
        "src/probantia_registry/descriptor.json",
        "src/probantia_registry/descriptor.json.license",
        "src/probantia_registry/event_reference.py",
        "src/probantia_registry/evidence.py",
        "src/probantia_registry/findings.py",
        "src/probantia_registry/graph_command.py",
        "src/probantia_registry/graph_draft.py",
        "src/probantia_registry/schemas/graph_draft.v1.schema.json",
        "src/probantia_registry/schemas/graph_draft.v1.schema.json.license",
        "schemas/probantia_registry.graph_draft.v1.schema.json",
        "schemas/probantia_registry.graph_draft.v1.schema.json.license",
        "src/probantia_registry/history.py",
        "src/probantia_registry/query_command.py",
        "src/probantia_registry/questions.py",
        "src/probantia_registry/records.py",
        "src/probantia_registry/py.typed",
        "src/probantia_registry/store.py",
        "src/probantia_registry/store_command.py",
        "src/probantia_registry/validation.py",
        "tests/git_repositories.py",
        "tests/graph_drafts.py",
        "tests/campaign_records.py",
        "tests/kept_log.py",
        "tests/order_records.py",
        "tests/drawn_studies.py",
        "tests/study_records.py",
        "tests/test_capability_grounding.py",
        "tests/test_chronology.py",
        "tests/test_chronology_properties.py",
        "tests/test_command.py",
        "tests/test_describe.py",
        "tests/test_event_reference.py",
        "tests/test_evidence.py",
        "tests/test_graph_command.py",
        "tests/test_graph_draft_form.py",
        "tests/test_graph_properties.py",
        "tests/test_guard_mutation.py",
        "tests/test_history.py",
        "tests/test_history_properties.py",
        "tests/test_log_proof.py",
        "tests/test_query_command.py",
        "tests/test_question_properties.py",
        "tests/test_questions.py",
        "tests/test_records.py",
        "tests/test_release_assets.py",
        "tests/test_repro_build.py",
        "tests/test_runtime_dependencies.py",
        "tests/test_store.py",
        "tests/test_store_add.py",
        "tests/test_store_command.py",
        "tests/test_store_states.py",
        "tests/test_strict_json.py",
        "tests/test_support.py",
        "tests/test_validation.py",
        "tests/test_validation_properties.py",
        "tests/test_wheel_boundary.py",
        "tools/capability_grounding.py",
        "tools/guard_mutation.py",
        "tools/guard_mutation_equivalents.json",
        "tools/guard_mutation_equivalents.json.license",
        "tools/guard_mutation_expectations.json",
        "tools/guard_mutation_expectations.json.license",
        "tools/release_assets.py",
        "tools/codemeta.py",
        "tests/test_codemeta.py",
        "codemeta.json",
        "codemeta.json.license",
        "tools/repro_build.py",
        "tools/runtime_dependencies.py",
        "tools/wheel_boundary.py",
        "tools/wheel_boundary_cases.json",
        "tools/wheel_boundary_cases.json.license",
        ".semgrep.yml",
        ".vale.ini",
        ".vale/styles/House/British.yml",
        ".vale/styles/House/Promotional.yml",
        ".yamllint.yml",
        ".github/workflows/dependency-review.yml",
        ".github/workflows/semgrep.yml",
        "MAINTAINERS.md",
        "SECURITY-INSIGHTS.yml",
        "tests/test_changelog_fragments.py",
        "tests/test_commit_subject.py",
        "tests/test_download_retries.py",
        "tests/test_security_insights.py",
        "tests/test_outside_settings.py",
        "tests/test_semgrep.py",
        "tests/test_shell_check.py",
        "tools/check_commit_subject.py",
        "tools/semgrep_check.sh",
        ".github/workflows/proofs.yml",
        "docs/proofs.md",
        "proofs/Cases.lean",
        "proofs/FalseTable.lean",
        "proofs/lakefile.toml",
        "proofs/lean-toolchain",
        "proofs/Proofs/Audit.lean",
        "proofs/Proofs/Canonical.lean",
        "proofs/Proofs/Describe.lean",
        "proofs/Proofs/ExitCode.lean",
        "proofs/Proofs/Integers.lean",
        "tests/proved_cases.json",
        "tests/proved_cases.json.license",
        "tests/test_proofs.py",
        "tests/test_proved_functions.py",
        "tools/lean_proofs.sh",
        "workflow-provenance.json",
        "workflow-provenance.json.license",
    )
)

#: The recorded reports of one test module. The snapshot library writes and reads the file as a whole, so it has no header.
RECORDED_TEXTS = re.compile(r"tests/__snapshots__/test_[a-z0-9_]+\.ambr")

#: A block of code in the changelog, every heading of the second level outside one, and the form a section has.
_FENCED = re.compile(r"(?ms)^(`{3,}|~{3,})[^\n]*\n.*?^\1[`~]*[ \t]*$")
_SECOND_LEVEL = re.compile(r"(?m)^ {0,3}##(?:[ \t]+(.*))?$")
_BRACKETED = re.compile(r"\[([^\]]*)\](.*)")

#: A changelog fragment, the entry of one user-visible change that a release compiles into CHANGELOG.md. Fragments come
#: and go with every change, so the public tree admits them by this form instead of by name.
CHANGELOG_FRAGMENT = re.compile(
    r"changelog\.d/[a-z0-9]+(?:-[a-z0-9]+)*\.(?:added|changed|fixed|removed|security)\.md"
)

SELECTED_CONFIGURATION = {
    ".gitignore": "b4a2892789f1d7b6951f6f78c508c968958a50271caa486f894605d0f851f1b3",
    ".gitattributes": "21a5ee97c6a0c68e6bc2b883e3db88bff813dd7a83545762444210b4a308a322",
    ".github/dependabot.yml": "f05fb7099c4e2f8ccfef80ae5fc7546f737e07d409ca1638089f9317e68411b5",
}
DIRECTORIES = frozenset({"LICENSES", "tests"})
EXCLUDED = frozenset(
    {
        ".git",
        ".venv",
        ".tool-cache",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "site",
        "dist",
        "build",
        "node_modules",
        "target",
        "docs/internal",
    }
)
FORBIDDEN_NAMES = frozenset(
    {
        ".coordination",
        "04_ARCANE_SAPIENCE",
        "agentic-shared",
        "agentic_project_memory",
        "agentic_group_memory",
        "AGENTS.md",
        "CLAUDE.md",
        "CODEX.md",
        "GEMINI.md",
        "GROK.md",
        "KIMI.md",
        "CREDENTIALS.md",
        "BACKUP",
        "ARCHIVE",
    }
)
MAX_FILE_BYTES = 4_194_304
MAX_ENTRIES = 512


@dataclass(frozen=True)
class InventoryIssue:
    """Locate an inventory diagnosis without exposing received contents.

    Parameters
    ----------
    path : str
        Repository-relative input or fixed operation name.
    code : str
        Authored diagnosis.
    exit_code : int
        Refusal, unavailability or invocation/configuration failure.
    """

    path: str
    code: str
    exit_code: int = 2


@dataclass(frozen=True)
class InventoryReport:
    """Describe generation or independent complete-tree inspection.

    Parameters
    ----------
    reasons : tuple of InventoryIssue
        All fixed diagnoses, in deterministic order.
    operation : str
        Generate or verify; generation never qualifies the complete tree.
    """

    reasons: tuple[InventoryIssue, ...]
    operation: str

    @property
    def exit_code(self) -> int:
        """Return configuration, availability, refusal, then success precedence."""
        return max((x.exit_code for x in self.reasons), default=0)

    def as_dict(self) -> dict[str, object]:
        """Return only the requested repository-infrastructure result."""
        return {
            "gate": "repository_inventory",
            "scope": (
                "validated_metadata_generation"
                if self.operation == "generate"
                else "initial_repository_tree_and_index"
            ),
            "operation": self.operation,
            "status": {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[self.exit_code],
            "reasons": [{"path": x.path, "code": x.code} for x in self.reasons],
        }


def release_headings(text: str) -> list[tuple[str, str]] | None:
    """Return the name and the rest of every section heading of the changelog.

    Parameters
    ----------
    text : str
        The changelog source.

    Returns
    -------
    list of tuple of str, or None
        ``Unreleased`` or a version, and what follows its brackets, in the order of the file. None when a
        heading of the second level has another form.
    """
    prose = _FENCED.sub("", text)
    headings = [_BRACKETED.fullmatch(heading) for heading in _SECOND_LEVEL.findall(prose)]
    found = [(match.group(1), match.group(2)) for match in headings if match is not None]
    return found if len(found) == len(headings) else None


def changelog_fragments(root: Path) -> frozenset[str]:
    """Return the names of the changelog fragments that await the next release.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout.

    Returns
    -------
    frozenset of str
        Repository-relative names; empty without a fragment directory, whose absence the tree check reports. A
        directory that cannot be read is named itself, so every reader of the names refuses it.
    """
    try:
        names = [f"changelog.d/{path.name}" for path in (root / "changelog.d").iterdir()]
    except FileNotFoundError:
        return frozenset()
    except OSError:
        return frozenset({"changelog.d"})
    return frozenset(name for name in names if CHANGELOG_FRAGMENT.fullmatch(name))


def admit_root(root: Path) -> Path | InventoryIssue:
    """Normalize a caller root and refuse invalid names or linked ancestors.

    Parameters
    ----------
    root : pathlib.Path
        Caller-selected checkout.

    Returns
    -------
    pathlib.Path or InventoryIssue
        Absolute lexical path, or a controlled diagnostic.
    """
    try:
        str(root).encode("utf-8")
        if "\0" in str(root):
            raise ValueError("invalid name")
        root = Path(os.path.abspath(root))
        if any(p.is_symlink() for p in (root, *root.parents)):
            return InventoryIssue("repository_root", "root_link_refused")
    except (UnicodeError, ValueError):
        return InventoryIssue("invocation", "invalid_root", 4)
    return root


def read_inventory_input(root: Path, name: str) -> bytes | InventoryIssue:
    """Read one fixed regular input without following a linked parent.

    Parameters
    ----------
    root : pathlib.Path
        Admitted absolute repository.
    name : str
        Maintained relative input name, never a received path selector.

    Returns
    -------
    bytes or InventoryIssue
        At most four MiB, or a fixed located diagnosis.
    """
    path = root / name
    if any(p.is_symlink() for p in (path, *path.parents)):
        return InventoryIssue(name, "input_link_refused")
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return InventoryIssue(name, "input_not_regular")
        with path.open("rb") as stream:
            data = stream.read(MAX_FILE_BYTES + 1)
    except OSError:
        return InventoryIssue(name, "input_unavailable", 3)
    if len(data) > MAX_FILE_BYTES:
        return InventoryIssue(name, "input_limit_exceeded")
    return data


def inspect_repository_configuration(root: Path) -> tuple[InventoryIssue, ...]:
    """Verify selected initial ignore, file-attribute and update-policy bytes.

    Parameters
    ----------
    root : pathlib.Path
        Caller-selected checkout; no received configuration chooses policy.

    Returns
    -------
    tuple of InventoryIssue
        Every unavailable or unselected configuration input. Exact ignore-byte
        selection complements native probes, which alone cannot establish the
        ignore result for every possible private filename.
    """
    admitted = admit_root(root)
    if isinstance(admitted, InventoryIssue):
        return (admitted,)
    reasons: list[InventoryIssue] = []
    for name, digest in SELECTED_CONFIGURATION.items():
        raw = read_inventory_input(admitted, name)
        if isinstance(raw, InventoryIssue):
            reasons.append(raw)
        elif hashlib.sha256(raw).hexdigest() != digest:
            reasons.append(InventoryIssue(name, "configuration_not_selected"))
    return tuple(reasons)
