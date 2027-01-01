# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2027 Miroslav Šotek. All rights reserved.
# © Code 2020–2027 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — local repository metadata validation
"""Validate the source-selected local descriptor without granting domain acceptance."""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import stat
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, TextIO

from codemeta import CodemetaRefusal, encode, select_codemeta
from process_exit import run_main
from repository_policy import admit_root
from runtime_dependencies import declared_dependencies

REPOSITORY_NAME = "PROBANTIA-REGISTRY"
#: The lifecycle phases a published repository may declare, in order. A repository stays at
#: ``public_repository`` until its release transition; only ``release_or_deployment`` admits release surfaces.
LIFECYCLES = ("public_repository", "release_or_deployment")
#: This repository's phase: released packages with reproducible artefacts and release gates.
LIFECYCLE = "release_or_deployment"
#: The canonical public remote: the lower-case repository name under the owner account.
PUBLIC_REMOTE = "https://github.com/anulum/probantia-registry"
LOCK_SHA256 = "1cd3731003873e49ecf82a92db1771625c83d92d80f46814b94f375bf89dd5de"
MAX_INPUT_BYTES = 1_048_576


def _as_list(value: object) -> list[object]:
    """Return a list value, or an empty list for anything else."""
    return value if isinstance(value, list) else []


#: The schemas this repository plans to own and byte-host: seven of records in contract order, and
#: that of a draft.
PLANNED_OWNED_SCHEMA_IDS = (
    "probantia_registry.record_node.v1",
    "probantia_registry.freeze_chain.v1",
    "probantia_registry.attempt_index.v1",
    "probantia_registry.disposition_event.v1",
    "probantia_registry.intake_provenance.v1",
    "probantia_registry.roster.v1",
    "probantia_registry.public_projection.v1",
    "probantia_registry.graph_draft.v1",
)
#: The closed maturity order of design D3; nothing above ``computational_prototype`` exists yet.
MATURITY_ORDER = ("architecture_only", "computational_prototype")
#: The packages of this programme that the package needs at run time, by their names.
RUNTIME_DEPENDENCIES: tuple[str, ...] = ("probantia-admission",)
#: The implemented capabilities, selected in source like every other descriptor field.
CAPABILITIES: tuple[dict[str, object], ...] = (
    {
        "capability_id": "append-only-history",
        "evidence": {
            "coverage_scope": "src/probantia_registry",
            "test_modules": [
                "tests/test_history.py",
                "tests/test_history_properties.py",
                "tests/test_records.py",
                "tests/test_store_command.py",
            ],
            "validation_anchor": "append-only-history",
        },
        "maturity": "computational_prototype",
        "module": "probantia_registry.history",
        "public_entry_points": [
            "Change",
            "HistoryReport",
            "StoreState",
            "check_history",
            "state_at",
        ],
        "schema_ids_qualified": [],
    },
    {
        "capability_id": "evidence-graph",
        "evidence": {
            "coverage_scope": "src/probantia_registry",
            "test_modules": [
                "tests/test_graph_command.py",
                "tests/test_graph_draft_form.py",
                "tests/test_graph_properties.py",
            ],
            "validation_anchor": "evidence-graph",
        },
        "maturity": "computational_prototype",
        "module": "probantia_registry.graph_draft",
        "public_entry_points": [
            "DraftError",
            "DraftFileError",
            "GraphDraft",
            "read_draft",
            "resolve_draft",
        ],
        "schema_ids_qualified": ["probantia_registry.graph_draft.v1"],
    },
    {
        "capability_id": "record-queries",
        "evidence": {
            "coverage_scope": "src/probantia_registry",
            "test_modules": [
                "tests/test_query_command.py",
                "tests/test_question_properties.py",
                "tests/test_questions.py",
                "tests/test_records.py",
                "tests/test_support.py",
            ],
            "validation_anchor": "record-queries",
        },
        "maturity": "computational_prototype",
        "module": "probantia_registry.questions",
        "public_entry_points": ["QuestionError", "Questions"],
        "schema_ids_qualified": [],
    },
    {
        "capability_id": "record-store",
        "evidence": {
            "coverage_scope": "src/probantia_registry",
            "test_modules": [
                "tests/test_event_reference.py",
                "tests/test_store.py",
                "tests/test_store_add.py",
                "tests/test_store_states.py",
            ],
            "validation_anchor": "record-store",
        },
        "maturity": "computational_prototype",
        "module": "probantia_registry.store",
        "public_entry_points": ["Store", "Stored"],
        "schema_ids_qualified": [],
    },
    {
        "capability_id": "registration-order",
        "evidence": {
            "coverage_scope": "src/probantia_registry",
            "test_modules": [
                "tests/test_chronology.py",
                "tests/test_chronology_properties.py",
                "tests/test_evidence.py",
                "tests/test_log_proof.py",
            ],
            "validation_anchor": "registration-order",
        },
        "maturity": "computational_prototype",
        "module": "probantia_registry.chronology",
        "public_entry_points": [
            "Chronology",
            "OpeningOrder",
            "Trust",
            "TrustedHead",
            "chronology",
            "parse_trust",
        ],
        "schema_ids_qualified": [],
    },
    {
        "capability_id": "store-validation",
        "evidence": {
            "coverage_scope": "src/probantia_registry",
            "test_modules": [
                "tests/test_store_command.py",
                "tests/test_validation.py",
                "tests/test_validation_properties.py",
            ],
            "validation_anchor": "store-validation",
        },
        "maturity": "computational_prototype",
        "module": "probantia_registry.validation",
        "public_entry_points": ["StoreReport", "validate_store"],
        "schema_ids_qualified": [],
    },
)
#: Repository maturity follows from the capability inventory, never the reverse.
EVIDENCE_MATURITY = MATURITY_ORDER[1] if CAPABILITIES else MATURITY_ORDER[0]
#: The sorted union of every capability's qualified schema identifiers.
QUALIFIED_OWNED_SCHEMA_IDS = sorted(
    {str(item) for entry in CAPABILITIES for item in _as_list(entry["schema_ids_qualified"])}
)
#: The set of requirements reported: implemented capability once one exists.
SCOPE = "implemented_capability" if CAPABILITIES else "local_scaffold"


@dataclass(frozen=True)
class Issue:
    """Locate a controlled diagnostic without echoing supplied metadata.

    Parameters
    ----------
    path : str
        Fixed repository-relative input name.
    code : str
        Authored diagnostic identifier.
    exit_code : int
        Refusal (2), unavailable input (3), or invalid configuration (4).
    """

    path: str
    code: str
    exit_code: int


@dataclass(frozen=True)
class Report:
    """Describe only the complete named repository-metadata check.

    Parameters
    ----------
    reasons : tuple of Issue
        Every located diagnostic, retained in deterministic input order.
    """

    reasons: tuple[Issue, ...]

    @property
    def exit_code(self) -> int:
        """Return configuration, availability, refusal, then success precedence."""
        return max((issue.exit_code for issue in self.reasons), default=0)

    def as_dict(self) -> dict[str, object]:
        """Return the diagnostic report, with no scientific acceptance field.

        Returns
        -------
        dict
            Gate, scope, status and controlled located reasons.
        """
        status = {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[self.exit_code]
        return {
            "gate": "repository_metadata",
            "scope": SCOPE,
            "status": status,
            "reasons": [{"path": issue.path, "code": issue.code} for issue in self.reasons],
        }


def repository_schema() -> dict[str, object]:
    """Construct the selected closed local-governance schema.

    Returns
    -------
    dict
        Source-selected identity, empty claims, planned names and toolchain tuple.

    Notes
    -----
    This is a local repository descriptor, not a registered evidence schema.
    The returned object is fresh and cannot mutate a trusted global schema.
    """
    empty: dict[str, object] = {"type": "array", "maxItems": 0}
    identifier = "^[A-Za-z_][A-Za-z0-9_]*$"
    evidence = {
        "validation_anchor": {"type": "string", "pattern": "^[a-z0-9][a-z0-9-]*$"},
        "test_modules": {
            "type": "array",
            "minItems": 1,
            "uniqueItems": True,
            "items": {"type": "string", "pattern": "^tests/test_[a-z0-9_]+\\.py$"},
        },
        "coverage_scope": {"type": "string", "pattern": "^src/probantia_registry(/[a-z_]+)*$"},
    }
    capability = {
        "capability_id": {"type": "string", "pattern": "^[a-z][a-z0-9-]*$"},
        "module": {"type": "string", "pattern": "^probantia_registry(\\.[a-z_][a-z0-9_]*)+$"},
        "public_entry_points": {
            "type": "array",
            "minItems": 1,
            "uniqueItems": True,
            "items": {"type": "string", "pattern": identifier},
        },
        "schema_ids_qualified": {
            "type": "array",
            "uniqueItems": True,
            "items": {"enum": list(PLANNED_OWNED_SCHEMA_IDS)},
        },
        "evidence": {
            "type": "object",
            "additionalProperties": False,
            "required": sorted(evidence),
            "properties": evidence,
        },
        "maturity": {"enum": list(MATURITY_ORDER[1:])},
    }
    python = {
        "actual_version": {"const": "3.13.18"},
        "design_baseline": {"const": "3.13"},
        "supported_range": {"const": ">=3.13.16,<3.16"},
        "development_lock_sha256": {"const": LOCK_SHA256},
    }
    properties = {
        "repository_name": {"const": REPOSITORY_NAME},
        "owner_group": {"const": "SCIENTIFIC-DISCOVERY-AND-EXPERIMENTATION"},
        "lifecycle": {"enum": list(LIFECYCLES)},
        "public_remote": {"const": PUBLIC_REMOTE},
        "evidence_maturity": {"enum": list(MATURITY_ORDER)},
        "capabilities": {
            "type": "array",
            "uniqueItems": True,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": sorted(capability),
                "properties": capability,
            },
        },
        "claims": empty,
        "qualified_owned_schema_ids": {"const": list(QUALIFIED_OWNED_SCHEMA_IDS)},
        "domain_runtime_dependencies": (
            {"const": list(RUNTIME_DEPENDENCIES)} if RUNTIME_DEPENDENCIES else empty
        ),
        "planned_owned_schema_ids": {"const": list(PLANNED_OWNED_SCHEMA_IDS)},
        "tooling_python": {
            "type": "object",
            "additionalProperties": False,
            "required": sorted(python),
            "properties": python,
        },
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Probantia Registry local repository metadata",
        "type": "object",
        "additionalProperties": False,
        "required": sorted(properties),
        "properties": properties,
        "if": {"properties": {"capabilities": {"minItems": 1}}},
        "then": {"properties": {"evidence_maturity": {"const": MATURITY_ORDER[1]}}},
        "else": {"properties": {"evidence_maturity": {"const": MATURITY_ORDER[0]}}},
    }


def _selected_metadata() -> dict[str, object]:
    """Construct the single source-selected descriptor without a runtime schema plugin."""
    return {
        "repository_name": REPOSITORY_NAME,
        "owner_group": "SCIENTIFIC-DISCOVERY-AND-EXPERIMENTATION",
        "lifecycle": LIFECYCLE,
        "public_remote": PUBLIC_REMOTE,
        "evidence_maturity": EVIDENCE_MATURITY,
        "capabilities": json.loads(json.dumps(CAPABILITIES)),
        "claims": [],
        "qualified_owned_schema_ids": list(QUALIFIED_OWNED_SCHEMA_IDS),
        "domain_runtime_dependencies": list(RUNTIME_DEPENDENCIES),
        "planned_owned_schema_ids": list(PLANNED_OWNED_SCHEMA_IDS),
        "tooling_python": {
            "actual_version": "3.13.18",
            "design_baseline": "3.13",
            "supported_range": ">=3.13.16,<3.16",
            "development_lock_sha256": LOCK_SHA256,
        },
    }


def capability_invariant_issues(value: object) -> tuple[Issue, ...]:
    """Check the monotone maturity invariant of design D3 on a received descriptor.

    Parameters
    ----------
    value : object
        The parsed descriptor, checked before and independently of the
        source-selected equality so that each violation has its own code.

    Returns
    -------
    tuple of Issue
        ``maturity_capability_mismatch`` when the repository maturity does not
        follow from the presence of capabilities,
        ``capability_maturity_exceeds_repository`` when a capability claims more
        than the repository, and ``qualified_schema_ids_not_union`` when the
        qualified identifiers are not the sorted union of the capabilities'
        identifiers within the planned set.
    """
    if not isinstance(value, dict):
        return ()
    name = "repository-domain.json"
    capabilities = [
        entry for entry in _as_list(value.get("capabilities")) if isinstance(entry, dict)
    ]
    maturity = value.get("evidence_maturity")
    issues: list[Issue] = []
    expected = MATURITY_ORDER[1] if capabilities else MATURITY_ORDER[0]
    if maturity != expected:
        issues.append(Issue(name, "maturity_capability_mismatch", 2))
    rank = MATURITY_ORDER.index(maturity) if maturity in MATURITY_ORDER else -1
    for entry in capabilities:
        own = entry.get("maturity")
        if own not in MATURITY_ORDER or MATURITY_ORDER.index(own) > rank:
            issues.append(Issue(name, "capability_maturity_exceeds_repository", 2))
            break
    union = sorted(
        {
            str(item)
            for entry in capabilities
            for item in _as_list(entry.get("schema_ids_qualified"))
        }
    )
    if value.get("qualified_owned_schema_ids") != union or not set(union) <= set(
        PLANNED_OWNED_SCHEMA_IDS
    ):
        issues.append(Issue(name, "qualified_schema_ids_not_union", 2))
    return tuple(issues)


def _schema_bytes() -> bytes:
    return (json.dumps(repository_schema(), sort_keys=True, indent=2) + "\n").encode("utf-8")


def _open_beneath(root: Path, relative: str, flags: int) -> int:
    """Open a fixed relative path beneath ``root`` without following a link in any component."""
    *parents, name = relative.split("/")
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for part in parents:
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        return os.open(name, flags, dir_fd=directory)
    finally:
        os.close(directory)


def _read(root: Path, relative: str, invalid_exit: int) -> bytes | Issue:
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    try:
        descriptor = _open_beneath(root, relative, flags)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                return Issue(relative, "input_not_regular", invalid_exit)
            with os.fdopen(descriptor, "rb") as stream:
                descriptor = -1
                data = stream.read(MAX_INPUT_BYTES + 1)
        finally:
            if descriptor >= 0:
                os.close(descriptor)
    except OSError as error:
        if error.errno == errno.ELOOP:
            return Issue(relative, "input_link_refused", invalid_exit)
        return Issue(relative, "required_input_unavailable", 3)
    if len(data) > MAX_INPUT_BYTES:
        return Issue(relative, "input_limit_exceeded", invalid_exit)
    return data


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate member")
        result[key] = value
    return result


def _reject_constant(_value: str) -> NoReturn:
    raise ValueError("nonfinite JSON constant")


def validate_repository_metadata(root: Path) -> Report:
    """Validate all selected inputs independently of a generated inventory.

    Parameters
    ----------
    root : pathlib.Path
        Caller-selected repository containing the fixed input paths.

    Returns
    -------
    Report
        Complete metadata-only outcome with all input diagnostics preserved.

    Notes
    -----
    Inputs are read-only and bounded to one MiB each. Neither input fields nor
    an on-disk schema can select a different validator or policy. This check
    checks the executing interpreter version, without qualifying the complete
    installed package graph or domain behaviour.
    Invalid UTF-8 or NUL-containing root names return an invocation diagnosis, and a linked root
    or ancestor is refused. Each input must be a regular file, never a link.
    """
    admitted = admit_root(root)
    if not isinstance(admitted, Path):
        return Report((Issue(admitted.path, admitted.code, admitted.exit_code),))
    root = admitted
    reasons: list[Issue] = []
    if sys.version_info != (3, 13, 18, "final", 0):
        reasons.append(Issue("tooling_python", "interpreter_not_selected", 3))
    schema = _read(root, "schemas/repository-domain.schema.json", 4)
    if isinstance(schema, Issue):
        reasons.append(schema)
    elif schema != _schema_bytes():
        reasons.append(Issue("schemas/repository-domain.schema.json", "schema_not_selected", 4))
    descriptor = _read(root, "repository-domain.json", 2)
    if isinstance(descriptor, Issue):
        reasons.append(descriptor)
    else:
        try:
            value: object = json.loads(
                descriptor.decode("utf-8"),
                object_pairs_hook=_unique_object,
                parse_constant=_reject_constant,
            )
        except (UnicodeError, ValueError, RecursionError):
            reasons.append(Issue("repository-domain.json", "invalid_metadata_json", 2))
        else:
            reasons.extend(capability_invariant_issues(value))
            if value != _selected_metadata():
                reasons.append(Issue("repository-domain.json", "metadata_not_selected", 2))
    lock = _read(root, "requirements-dev.txt", 2)
    if isinstance(lock, Issue):
        reasons.append(lock)
    elif hashlib.sha256(lock).hexdigest() != LOCK_SHA256:
        reasons.append(Issue("requirements-dev.txt", "development_lock_changed", 2))
    reasons.extend(_codemeta_issues(root))
    return Report(tuple(reasons))


def _codemeta_issues(root: Path) -> list[Issue]:
    """Require ``codemeta.json`` to be the selection from its committed inputs, byte for byte."""
    inputs = [_read(root, name, 2) for name in ("pyproject.toml", "CITATION.cff", "codemeta.json")]
    issues = [value for value in inputs if isinstance(value, Issue)]
    if issues:
        return issues
    pyproject, citation, committed = (value for value in inputs if isinstance(value, bytes))
    try:
        selected = select_codemeta(pyproject, citation, EVIDENCE_MATURITY, PUBLIC_REMOTE)
        declared = declared_dependencies(tomllib.loads(pyproject.decode("utf-8"))["project"])
    except CodemetaRefusal as refusal:
        return [Issue(refusal.path, refusal.code, refusal.exit_code)]
    if tuple(one.name for one in declared) != RUNTIME_DEPENDENCIES:
        return [Issue("pyproject.toml", "runtime_dependencies_not_in_the_descriptor", 2)]
    if committed != encode(selected):
        return [Issue("codemeta.json", "codemeta_not_selected", 2)]
    return []


class _Arguments(argparse.Namespace):
    root: str
    json: bool


def main(argv: list[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run the public metadata command with deterministic safe diagnostics.

    Parameters
    ----------
    argv : list of str or None, optional
        Explicit command arguments, or the current process arguments.
    output : text stream or None, optional
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        Zero for this metadata gate only, 2 for refusal, 3 for unavailable
        inputs or output, and 4 for invalid invocation or configuration.
        Help is a separate informational operation and exits zero.
    """
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    parser.add_argument("--root", default=".", help="Repository root; inputs are never modified.")
    parser.add_argument("--json", action="store_true", help="Emit the diagnostic JSON report.")
    try:
        args, unknown = parser.parse_known_args(argv, namespace=_Arguments())
    except argparse.ArgumentError:
        report = Report((Issue("invocation", "invalid_arguments", 4),))
        json_output = True
    else:
        json_output = args.json
        report = (
            Report((Issue("invocation", "unknown_arguments", 4),))
            if unknown
            else validate_repository_metadata(Path(args.root))
        )
    document = report.as_dict()
    text = (
        json.dumps(document, sort_keys=True, indent=2) + "\n"
        if json_output
        else "repository_metadata: "
        + str(document["status"])
        + "\n"
        + "".join(f"{issue.path}: {issue.code}\n" for issue in report.reasons)
    )
    destination = sys.stdout if output is None else output
    try:
        destination.write(text)
        destination.flush()
    except (OSError, ValueError):
        return max(3, report.exit_code)
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
