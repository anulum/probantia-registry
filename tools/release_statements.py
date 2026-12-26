# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — statements that go with a release
"""Write the two statements that go with a release: its lifecycle and its known vulnerabilities.

``lifecycle`` writes an ECMA-428 document (Common Lifecycle Enumeration 1.0.0). ``SECURITY.md`` says that security fixes
go into the newest release only, and the document says the same for programs: the version is released at the time of its
commit, and every earlier version is out of support from that moment.

``vulnerabilities`` writes a CycloneDX 1.6 VEX document for the release's SBOM from ``vulnerability-analyses.json``, the
reviewed analyses of vulnerabilities somebody reported. An empty list means that the maintainers know of none at the time
of the release. Each analysis carries a CVSS v4.0 vector with its severity, an SSVC decision and a state in which a
release may go out; any other state refuses, so the release stops.

Both documents depend only on the tagged source and the SBOM, so a second run at the same tag writes the same bytes.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from jsonschema import Draft202012Validator, SchemaError

from process_exit import run_main
from release_assets import REPOSITORY, strict_json, validate_sbom
from release_check import (
    PACKAGE,
    ReleaseRefusal,
    check_version,
    earlier_versions,
    read_input,
    repository_query,
)

ANALYSES = "vulnerability-analyses.json"
CLE_SCHEMA = "https://tc54.org/schemas/cle/cle-1.0.0.schema.json"
SUPPORT = "newest-release"
#: The states in which a release may go out, and the reasons CycloneDX admits for ``not_affected``.
STATES = frozenset({"false_positive", "not_affected", "resolved", "resolved_with_pedigree"})
JUSTIFICATIONS = frozenset(
    {
        "code_not_present",
        "code_not_reachable",
        "protected_at_perimeter",
        "protected_at_runtime",
        "protected_by_compiler",
        "protected_by_mitigating_control",
        "requires_configuration",
        "requires_dependency",
        "requires_environment",
    }
)
SEVERITIES = frozenset({"critical", "high", "low", "medium", "none"})
SSVC_DECISIONS = frozenset({"Act", "Attend", "Track", "Track*"})
#: The vector string of https://www.first.org/cvss/cvss-v4.0.json: each optional metric once, in the published order.
CVSS_V4 = re.compile(
    r"CVSS:4\.0/AV:[NALP]/AC:[LH]/AT:[NP]/PR:[NLH]/UI:[NPA]/VC:[HLN]/VI:[HLN]/VA:[HLN]/SC:[HLN]/SI:[HLN]/SA:[HLN]"
    r"(?:/E:[XAPU])?(?:/CR:[XHML])?(?:/IR:[XHML])?(?:/AR:[XHML])?(?:/MAV:[XNALP])?(?:/MAC:[XLH])?(?:/MAT:[XNP])?"
    r"(?:/MPR:[XNLH])?(?:/MUI:[XNPA])?(?:/MVC:[XNLH])?(?:/MVI:[XNLH])?(?:/MVA:[XNLH])?(?:/MSC:[XNLH])?"
    r"(?:/MSI:[XNLHS])?(?:/MSA:[XNLHS])?(?:/S:[XNP])?(?:/AU:[XNY])?(?:/R:[XAUI])?(?:/V:[XDC])?(?:/RE:[XLMH])?"
    r"(?:/U:(?:X|Clear|Green|Amber|Red))?"
)
_FIELDS = {"cvss_v4", "detail", "id", "justification", "severity", "source", "ssvc", "state"}


def lifecycle(root: Path) -> dict[str, object]:
    """Describe the release's lifecycle, from the checked-out commit and the releases its changelog names.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout at the release tag.

    Returns
    -------
    dict
        The CLE 1.0.0 document: the release and, after the first one, the end of support of every earlier version.
    """
    version = check_version(root)
    # Git writes the state of a signature before the date when the user's settings ask for it.
    query = ("log", "-1", "--no-show-signature", "--format=%cI")
    moment = datetime.fromisoformat(repository_query(root, *query))
    when = moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    common = {"effective": when, "published": when}
    events: list[dict[str, object]] = [{"id": 1, "type": "released", "version": version, **common}]
    if earlier_versions(root, version):
        ended = {"versions": [{"range": f"vers:semver/<{version}"}], "supportId": SUPPORT}
        events.insert(0, {"id": 2, "type": "endOfSupport", **ended, **common})
    policy = {
        "id": SUPPORT,
        "description": "Security fixes go into the newest release; an earlier one is not supported.",
        "url": f"https://github.com/{REPOSITORY}/blob/v{version}/SECURITY.md",
    }
    return {
        "$schema": CLE_SCHEMA,
        "identifier": "pkg:pypi/" + PACKAGE.replace("_", "-"),
        "updatedAt": when,
        "definitions": {"support": [policy]},
        "events": events,
    }


def vulnerabilities(root: Path, sbom: Path) -> dict[str, object]:
    """Describe the known vulnerabilities of the release an SBOM describes.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout at the release tag.
    sbom : pathlib.Path
        The release's CycloneDX SBOM.

    Returns
    -------
    dict
        The CycloneDX 1.6 VEX document, whose entries refer to the package in that SBOM.
    """
    version = check_version(root)
    described = strict_json(read_input(sbom, "sbom"), "sbom", "sbom_not_json")
    purl = f"pkg:pypi/{PACKAGE.replace('_', '-')}@{version}"
    serial = _package_serial(described, purl)
    entries = [_vulnerability(item, f"urn:cdx:{serial}/1#{purl}") for item in _analyses(root)]
    text = json.dumps(entries, sort_keys=True)
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, purl + '#vex#' + text)}",
        "version": 1,
        "metadata": {
            "component": {
                "type": "library",
                "bom-ref": purl,
                "name": PACKAGE.replace("_", "-"),
                "version": version,
                "purl": purl,
            }
        },
        "vulnerabilities": entries,
    }


def _package_serial(document: object, purl: str) -> str:
    """Return the serial number of an SBOM whose package is the release."""
    if isinstance(document, dict):
        metadata = document.get("metadata")
        component = metadata.get("component") if isinstance(metadata, dict) else None
        serial = document.get("serialNumber")
        if (
            isinstance(component, dict)
            and component.get("purl") == purl
            and isinstance(serial, str)
            and serial.startswith("urn:uuid:")
        ):
            return serial.removeprefix("urn:uuid:")
    raise ReleaseRefusal("sbom", "sbom_describes_another_release")


def _analyses(root: Path) -> list[dict[str, str]]:
    document = strict_json(read_input(root / ANALYSES, ANALYSES), ANALYSES, "analyses_not_json")
    items = document.get("analyses") if isinstance(document, dict) else None
    if not isinstance(items, list):
        raise ReleaseRefusal(ANALYSES, "analyses_not_a_list")
    checked = [_checked(item) for item in items]
    names = [item["id"] for item in checked]
    if names != sorted(set(names)):
        raise ReleaseRefusal(ANALYSES, "analyses_not_in_order")
    return checked


def _checked(item: object) -> dict[str, str]:
    if not isinstance(item, dict) or set(item) != _FIELDS:
        raise ReleaseRefusal(ANALYSES, "analysis_fields_not_selected")
    values = {str(key): value for key, value in item.items() if isinstance(value, str)}
    if set(values) != _FIELDS:
        raise ReleaseRefusal(ANALYSES, "analysis_fields_not_selected")
    reasoned = values["justification"] in JUSTIFICATIONS
    accepted = {
        "analysis_id_or_source_missing": bool(values["id"])
        and values["source"].startswith("https://"),
        "analysis_detail_missing": bool(values["detail"].strip()),
        "cvss_v4_vector_not_valid": CVSS_V4.fullmatch(values["cvss_v4"]) is not None,
        "severity_not_selected": values["severity"] in SEVERITIES,
        "ssvc_decision_not_selected": values["ssvc"] in SSVC_DECISIONS,
        "state_does_not_admit_a_release": values["state"] in STATES,
        "justification_not_selected": reasoned
        if values["state"] == "not_affected"
        else not values["justification"],
    }
    for code, holds in accepted.items():
        if not holds:
            raise ReleaseRefusal(ANALYSES, code)
    return values


def _vulnerability(item: dict[str, str], reference: str) -> dict[str, object]:
    source = {"url": item["source"]}
    analysis = {"state": item["state"], "detail": item["detail"]}
    if item["justification"]:
        analysis["justification"] = item["justification"]
    rating = {"method": "CVSSv4", "severity": item["severity"], "vector": item["cvss_v4"]}
    return {
        "id": item["id"],
        "source": source,
        "ratings": [
            {"source": source, **rating},
            {"source": source, "method": "SSVC", "justification": item["ssvc"]},
        ],
        "analysis": analysis,
        "affects": [{"ref": reference}],
    }


def check_schema(document: dict[str, object], schema: Path) -> None:
    """Require a document to meet a JSON schema.

    Parameters
    ----------
    document : dict
        The document to check.
    schema : pathlib.Path
        The JSON schema, draft 2020-12.
    """
    definition = strict_json(read_input(schema, "schema"), "schema", "schema_not_json")
    if not isinstance(definition, dict):
        raise ReleaseRefusal("schema", "schema_not_json")
    try:
        Draft202012Validator.check_schema(definition)
    except SchemaError as error:
        raise ReleaseRefusal("schema", "schema_not_valid") from error
    if not Draft202012Validator(definition).is_valid(document):
        raise ReleaseRefusal("lifecycle", "lifecycle_not_schema_valid")


def write(document: dict[str, object], output: Path, name: str) -> str:
    """Write a statement as a new file.

    Parameters
    ----------
    document : dict
        The statement.
    output : pathlib.Path
        Directory for the file; an existing file is never replaced.
    name : str
        The file name.

    Returns
    -------
    str
        The file name.
    """
    text = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    try:
        output.mkdir(parents=True, exist_ok=True)
        with (output / name).open("x", encoding="utf-8") as stream:
            stream.write(text)
    except OSError as error:
        raise ReleaseRefusal("output", "statement_output_unavailable", 3) from error
    return name


class _Arguments(argparse.Namespace):
    command: str
    root: str
    assets: str
    schema: str


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("lifecycle", "vulnerabilities"):
        command = commands.add_parser(name, exit_on_error=False)
        command.add_argument("--root", default=".")
        command.add_argument("--assets", required=True)
        if name == "lifecycle":
            command.add_argument("--schema", required=True)
    return parser


def _run(args: _Arguments) -> str:
    root, assets = Path(args.root), Path(args.assets)
    prefix = f"{PACKAGE}-{check_version(root)}"
    if args.command == "lifecycle":
        document = lifecycle(root)
        check_schema(document, Path(args.schema))
        return write(document, assets, prefix + ".cle.json")
    document = vulnerabilities(root, assets / (prefix + ".cdx.json"))
    validate_sbom(json.dumps(document))
    return write(document, assets, prefix + ".vex.cdx.json")


def main(argv: list[str] | None = None, *, output: TextIO | None = None) -> int:
    """Write one release statement and its scoped JSON report.

    Parameters
    ----------
    argv : list of str or None
        Command arguments, or the current process arguments.
    output : text stream or None
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        Zero on success, 2 for refusal, 3 for unavailable input or output and 4 for invalid
        invocation. Help is informational.
    """
    document: dict[str, object]
    try:
        args, unknown = _parser().parse_known_args(argv, namespace=_Arguments())
    except argparse.ArgumentError:
        unknown = ["invalid_arguments"]
    if unknown:
        code, document = 4, {"status": "invalid", "reasons": ["invalid_arguments"]}
    else:
        try:
            code, document = 0, {"status": "pass", "reasons": [], "file": _run(args)}
        except ReleaseRefusal as refusal:
            code = refusal.exit_code
            document = {
                "status": {2: "refused", 3: "unavailable", 4: "invalid"}[code],
                "reasons": [{"path": refusal.path, "code": refusal.code}],
            }
        document["command"] = args.command
    destination = sys.stdout if output is None else output
    try:
        destination.write(
            json.dumps({"gate": "release_statements", **document}, sort_keys=True, indent=2) + "\n"
        )
        destination.flush()
    except (OSError, ValueError):
        return max(3, code)
    return code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
