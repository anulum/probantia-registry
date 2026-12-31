# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — selected documentation configuration
"""Select documentation policy and inspect fixed inputs without executing them."""

from __future__ import annotations

import hashlib
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

MAX_BYTES = 2_097_152
SELECTED_INPUTS = {
    "mkdocs.yml": "f11e1282ea674112d706556cade77d7ea59cc945c29376a133866a751655b770",
    "tools/documentation_hooks.py": "1c3b9c36dbf88895ecb9f7f4c0e1f17b00444f5a052ab6b28a9755ab5c063ebd",
    "CITATION.cff": "54685a1735e8a7789618e903aff051c52025c568851abc0f301aa71a5229b316",
    ".zenodo.json": "f7b504a626df7343f6dae9c6fd0ad3a869f024cd7226e527cc5b20a6cdda34a8",
}
ROOT_DOCUMENTS = frozenset(
    {
        "ARCHITECTURE.md",
        "CHANGELOG.md",
        "CODE_OF_CONDUCT.md",
        "CONTRIBUTING.md",
        "CONTRIBUTORS.md",
        "GOVERNANCE.md",
        "MAINTAINERS.md",
        "NOTICE.md",
        "README.md",
        "RELEASING.md",
        "ROADMAP.md",
        "SECURITY.md",
        "SUPPORT.md",
        "VALIDATION.md",
    }
)
RENDERED_ROOT_DOCUMENTS = frozenset(
    {
        "CODE_OF_CONDUCT.md",
        "CONTRIBUTING.md",
        "CONTRIBUTORS.md",
        "GOVERNANCE.md",
        "MAINTAINERS.md",
        "SECURITY.md",
        "SUPPORT.md",
        "VALIDATION.md",
    }
)
API_MODULES = frozenset(
    {
        "ci_shards",
        "release_check",
        "release_assets",
        "codemeta",
        "api_diff",
        "shard_observations",
        "check_repository_metadata",
        "check_source_provenance",
        "bootstrap_native_tools",
        "osv_audit",
        "project_environment",
        "check_dependency_alignment",
        "check_workflow_policy",
        "workflow_rules",
        "site_workflow_rules",
        "scheduled_workflow_rules",
        "fuzz_checks",
        "release_statements",
        "release_workflow_rules",
        "measure",
        "workflow_yaml",
        "check_documentation",
        "check_accessibility",
        "check_commit_subject",
        "dead_code_report",
        "analysis_report",
        "link_report",
        "documentation_html",
        "documentation_policy",
        "documentation_hooks",
        "check_repository_inventory",
        "preflight",
        "preflight_checks",
        "command_runner",
        "process_exit",
        "repository_policy",
        "repository_tree",
        "repository_git",
        "capability_grounding",
        "wheel_boundary",
        "repro_build",
        "runtime_dependencies",
        "guard_mutation",
        "probantia_registry.describe",
        "probantia_registry.command",
        "probantia_registry.answers",
        "probantia_registry.chronology",
        "probantia_registry.event_reference",
        "probantia_registry.evidence",
        "probantia_registry.findings",
        "probantia_registry.graph_command",
        "probantia_registry.graph_draft",
        "probantia_registry.history",
        "probantia_registry.query_command",
        "probantia_registry.questions",
        "probantia_registry.records",
        "probantia_registry.store",
        "probantia_registry.store_command",
        "probantia_registry.validation",
    }
)
#: Documented modules that live in ``benchmarks``; every other bare name is a tool.
BENCHMARK_MODULES = frozenset({"measure"})
#: The path of the published site on its host; the renderer starts root-relative links with it.
SITE_PATH = "/probantia-registry/"
PRIVATE_PARTS = frozenset(
    {
        "internal",
        ".coordination",
        ".tool-cache",
        ".venv",
        "agentic-shared",
        "agentic_project_memory",
    }
)
FORBIDDEN_TEXT = re.compile(
    r"SPDX-License-Identifier:|© Concepts|© Code|docs/internal/|\.coordination/|"
    r"agentic-shared/|/home/anulum|/media/anulum|user/terminal-|"
    r"\b(?:codex|claude|openai|chatgpt|gemini)\b|\b(?:INFRA-|RWARCH-\d+\b)",
    re.IGNORECASE,
)
# The public README carries three static support badges with live targets: GitHub Sponsors,
# Buy Me a Coffee and the AGPL licence. After the release transition the PyPI version badge in
# RELEASE_LINKS joins them. Any other shields image is refused.
#
# An install command is looked for on one line, or on lines joined by a backslash: one of these installers, its options
# with their values, and then this package, by its name or from a Git address.
COMMAND_GAP = r"(?:[^\S\n]|\\[^\S\n]*\n)+"
_INSTALLER = (
    rf"(?:pip[\d.]*(?:{COMMAND_GAP}--?[\w-]+)*{COMMAND_GAP}install|pipx{COMMAND_GAP}(?:install|run)"
    rf"|uv{COMMAND_GAP}(?:add|tool{COMMAND_GAP}(?:install|run))|uvx"
    rf"|(?:conda|mamba){COMMAND_GAP}install|(?:poetry|pdm){COMMAND_GAP}add)"
)
_OPTIONS = rf"(?:{COMMAND_GAP}--?[\w-]+(?:(?:=|{COMMAND_GAP})[^\s-]\S*)?)*"
UNSUPPORTED_CLAIM = re.compile(
    r"10\.\d{4,9}/|doi\.org/|"
    r"img\.shields\.io/(?!badge/(?:"
    r"Sponsor-GitHub%20Sponsors-ea4aaa\?logo=githubsponsors&logoColor=white"
    r"|Buy%20Me%20a%20Coffee-anulum-ffdd00\?logo=buymeacoffee&logoColor=black"
    r"|License-AGPL_v3-blue\.svg)\Z)|/releases/tag/|"
    r"pypi\.org/project/probantia[-_]registry|"
    rf"{_INSTALLER}{_OPTIONS}{COMMAND_GAP}[\"'`]?(?:git\+\S+/)?"
    r"probantia[-_]registry|"
    r"probantia-registry\s+(?:append|project|withdraw)\b",
    re.IGNORECASE,
)

# After the release transition (lifecycle release_or_deployment) exactly these release references are
# admitted. A link (href or src) is admitted only when its whole value is one of RELEASE_LINKS or this
# repository's release tag of the declared package version (RELEASE_TAG_URL_PREFIX plus ``v`` and the
# version). Visible text admits only the install commands in RELEASE_COMMANDS, each as a whole command
# without a version, extra, source or option. The other commands UNSUPPORTED_CLAIM knows stay refused. A second
# package after the name is not noticed: in a sentence it looks like the next word.
RELEASE_LINKS = (
    "https://img.shields.io/pypi/v/probantia-registry",
    "https://pypi.org/project/probantia-registry/",
)
RELEASE_TAG_URL_PREFIX = "https://github.com/anulum/probantia-registry/releases/tag/"
RELEASE_COMMANDS = ("uv pip install probantia-registry", "pip install probantia-registry")

# The repository's Zenodo concept DOI, which always resolves to its newest archived release. Once
# CITATION.cff declares it (``doi:`` followed by CONCEPT_DOI), a link (href or src) whose whole value
# is one of DOI_LINKS is admitted: the README's DOI badge image and its doi.org target. Every other
# DOI or doi.org reference, in a link or in visible text, stays refused.
CONCEPT_DOI = "10.5281/zenodo.24906279"
DOI_LINKS = (
    "https://zenodo.org/badge/DOI/" + CONCEPT_DOI + ".svg",
    "https://doi.org/" + CONCEPT_DOI,
)


@dataclass(frozen=True)
class DocumentationIssue:
    """Locate a documentation refusal without including received contents.

    Parameters
    ----------
    path : str
        Repository-relative document/input, optionally with a link index.
    code : str
        Fixed diagnostic identifier.
    exit_code : int
        Refusal (2), unavailable input/output (3), or invalid invocation (4).
    """

    path: str
    code: str
    exit_code: int = 2


@dataclass(frozen=True)
class DocumentationReport:
    """Describe source/rendered-document inspection, never builder execution.

    Parameters
    ----------
    reasons : tuple of DocumentationIssue
        Complete deterministic diagnoses.
    configuration_only : bool
        Whether only selected configuration and publication metadata were inspected.
    """

    reasons: tuple[DocumentationIssue, ...]
    configuration_only: bool = False

    @property
    def exit_code(self) -> int:
        """Return configuration, availability, refusal, then success precedence."""
        return max((x.exit_code for x in self.reasons), default=0)

    def as_dict(self) -> dict[str, object]:
        """Return the named content scope and actual located diagnoses."""
        return {
            "gate": "documentation",
            "scope": (
                "selected_documentation_configuration"
                if self.configuration_only
                else "source_and_rendered_documentation"
            ),
            "builder_execution_attested": False,
            "status": {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[self.exit_code],
            "reasons": [{"path": x.path, "code": x.code} for x in self.reasons],
        }


def _linked(root: Path, path: Path) -> bool:
    while path != root:
        if path.is_symlink():
            return True
        path = path.parent
    return root.is_symlink()


def _read(root: Path, name: str) -> bytes | DocumentationIssue:
    path = root / name
    if _linked(root, path):
        return DocumentationIssue(name, "documentation_link_refused")
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return DocumentationIssue(name, "document_not_regular")
        with path.open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
    except OSError:
        return DocumentationIssue(name, "document_unavailable", 3)
    if len(data) > MAX_BYTES:
        return DocumentationIssue(name, "document_limit_exceeded")
    return data


def validate_documentation_configuration(root: Path) -> DocumentationReport:
    """Inspect selected renderer/publication bytes before any native build.

    Parameters
    ----------
    root : pathlib.Path
        Caller-selected checkout; no builder or documented module is invoked.

    Returns
    -------
    DocumentationReport
        Configuration-only outcome. Success never inspects or qualifies HTML.
    """
    try:
        if b"\0" in os.fsencode(root):
            raise ValueError("invalid root")
    except ValueError:
        return DocumentationReport((DocumentationIssue("invocation", "invalid_root", 4),), True)
    root = Path(os.path.abspath(root))
    reasons: list[DocumentationIssue] = []
    for name, digest in SELECTED_INPUTS.items():
        data = _read(root, name)
        if isinstance(data, DocumentationIssue):
            reasons.append(data)
        elif hashlib.sha256(data).hexdigest() != digest:
            reasons.append(DocumentationIssue(name, "documentation_configuration_not_selected"))
    return DocumentationReport(tuple(reasons), True)
