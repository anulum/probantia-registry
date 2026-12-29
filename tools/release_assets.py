# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — release assets
"""Build and check the evidence assets of a release: the package SBOM and the PyPI provenance.

``sbom`` writes the CycloneDX 1.6 SBOM of one package release. It is built from
``pyproject.toml``, ``pylock.dev.toml`` and the manifest-verified distribution files only, so its
bytes are the same for every build of the same tag: it carries no timestamp, and its serial number
is derived from the package URL and the file digests. Each distribution file is named with its
SHA-256. The SBOM is validated against the CycloneDX 1.6 schema before it is written. A package that
this one needs at run time is named with the version and the wheel that the checks of the release ran
with. One in a form that this SBOM would not describe, such as an optional one, is refused.

``provenance`` checks the PEP 740 provenance that PyPI serves for each published file, as
downloaded from PyPI's integrity API. Each file needs exactly one attestation bundle, published by
this repository's ``publish.yml`` in the ``pypi`` environment, and every attestation in it must name
exactly that file and its SHA-256 under PyPI's publish predicate. PyPI verified each attestation's
signature against the trusted publisher before it accepted the upload. This check binds what PyPI
serves to the exact files and publisher; it does not repeat the Sigstore verification.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import tomllib
import uuid
from pathlib import Path
from typing import NoReturn, TextIO

from cyclonedx.schema import SchemaVersion
from cyclonedx.validation.json import JsonStrictValidator

from process_exit import run_main
from release_check import (
    PACKAGE,
    ReleaseRefusal,
    check_version,
    expected_files,
    read_input,
    read_manifest,
    verify_manifest,
)
from runtime_dependencies import DependencyRefusal, read_locked

REPOSITORY = "anulum/probantia-registry"
PUBLISHER = {
    "kind": "GitHub",
    "repository": REPOSITORY,
    "workflow": "publish.yml",
    "environment": "pypi",
}
STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
PUBLISH_PREDICATE = "https://docs.pypi.org/attestations/publish/v1"
BUNDLE_SUFFIX = ".provenance.json"


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate member")
        result[key] = value
    return result


def _reject_constant(_value: str) -> NoReturn:
    raise ValueError("nonfinite JSON constant")


def strict_json(data: bytes, name: str, code: str) -> object:
    """Read JSON without a repeated member, a constant outside the standard or text that is no UTF-8.

    Parameters
    ----------
    data : bytes
        The received document.
    name : str
        The name a refusal carries.
    code : str
        The reason a refusal carries.

    Returns
    -------
    object
        The decoded value.
    """
    try:
        value: object = json.loads(
            data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject_constant
        )
        # An escaped half of a surrogate pair decodes, but no document that quotes it can be written.
        json.dumps(value, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError) as error:
        raise ReleaseRefusal(name, code) from error
    return value


def project_metadata(root: Path) -> tuple[str, str, str]:
    """Read the name, licence and description that the inventory gives the distribution.

    Parameters
    ----------
    root : pathlib.Path
        Repository root.

    Returns
    -------
    tuple of str
        The three fields; a project table without one of them is refused.
    """
    try:
        project = tomllib.loads(
            read_input(root / "pyproject.toml", "pyproject.toml").decode("utf-8")
        ).get("project")
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError) as error:
        raise ReleaseRefusal("pyproject.toml", "project_metadata_not_selected") from error
    if not isinstance(project, dict):
        raise ReleaseRefusal("pyproject.toml", "project_metadata_not_selected")
    fields = [project.get(key) for key in ("name", "license", "description")]
    if not all(isinstance(field, str) and field for field in fields):
        raise ReleaseRefusal("pyproject.toml", "project_metadata_not_selected")
    name, licence, description = (str(field) for field in fields)
    return name, licence, description


def _needed(root: Path) -> list[dict[str, object]]:
    """Describe the pinned wheel of every package that this one needs at run time."""
    try:
        wheels = read_locked(root)
    except DependencyRefusal as refused:
        raise ReleaseRefusal(refused.path, refused.code, refused.exit_code) from refused
    return [
        {
            "type": "library",
            "bom-ref": f"pkg:pypi/{wheel.name}@{wheel.version}",
            "name": wheel.name,
            "version": wheel.version,
            "scope": "required",
            "hashes": [{"alg": "SHA-256", "content": wheel.sha256}],
            "purl": f"pkg:pypi/{wheel.name}@{wheel.version}",
        }
        for wheel in wheels
    ]


def package_sbom(root: Path, dist: Path, manifest: Path) -> dict[str, object]:
    """Build the CycloneDX 1.6 SBOM of the release the checkout declares.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout at the release tag.
    dist : pathlib.Path
        Directory holding exactly the release's distribution files.
    manifest : pathlib.Path
        The ``SHA256SUMS`` manifest of those files.

    Returns
    -------
    dict
        The SBOM document: the package with its licence, each distribution file with its SHA-256
        and every package that it needs at run time.
    """
    version = check_version(root)
    files = verify_manifest(dist, manifest)
    if files != expected_files(version):
        raise ReleaseRefusal("dist", "distribution_files_not_selected")
    digests = read_manifest(manifest)
    name, licence, description = project_metadata(Path(os.path.abspath(root)))
    needed = _needed(root)
    purl = f"pkg:pypi/{name}@{version}"
    serial = uuid.uuid5(uuid.NAMESPACE_URL, purl + "#" + ",".join(digests[f] for f in files))
    references: list[dict[str, object]] = [
        {"type": "vcs", "url": f"https://github.com/{REPOSITORY}"}
    ]
    references += [
        {
            "type": "distribution",
            "url": f"https://pypi.org/project/{name}/{version}/",
            "comment": file,
            "hashes": [{"alg": "SHA-256", "content": digests[file]}],
        }
        for file in files
    ]
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{serial}",
        "version": 1,
        "metadata": {
            "component": {
                "type": "library",
                "bom-ref": purl,
                "name": name,
                "version": version,
                "purl": purl,
                "description": description,
                "licenses": [{"expression": licence}],
                "externalReferences": references,
            }
        },
        "components": needed,
        "dependencies": [
            {"ref": purl, "dependsOn": [one["bom-ref"] for one in needed]},
            *({"ref": one["bom-ref"], "dependsOn": []} for one in needed),
        ],
    }


def validate_sbom(text: str) -> None:
    """Require an SBOM to be valid CycloneDX 1.6, checked against the schema the library bundles.

    Parameters
    ----------
    text : str
        The serialised SBOM.
    """
    if JsonStrictValidator(SchemaVersion.V1_6).validate_str(text) is not None:
        raise ReleaseRefusal("sbom", "sbom_not_schema_valid")


def write_sbom(root: Path, dist: Path, manifest: Path, output: Path) -> str:
    """Write the release's SBOM as a new file in ``output``.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout at the release tag.
    dist : pathlib.Path
        Directory holding exactly the release's distribution files.
    manifest : pathlib.Path
        The ``SHA256SUMS`` manifest of those files.
    output : pathlib.Path
        Directory for the SBOM; an existing SBOM file is never replaced.

    Returns
    -------
    str
        The SBOM file name, ``<package>-<version>.cdx.json``.
    """
    document = package_sbom(root, dist, manifest)
    text = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    validate_sbom(text)
    name = f"{PACKAGE}-{check_version(root)}.cdx.json"
    try:
        output.mkdir(parents=True, exist_ok=True)
        with (output / name).open("x", encoding="utf-8") as stream:
            stream.write(text)
    except OSError as error:
        raise ReleaseRefusal("sbom", "sbom_output_unavailable", 3) from error
    return name


def _statement(attestation: object, name: str) -> object:
    envelope = attestation.get("envelope") if isinstance(attestation, dict) else None
    statement = envelope.get("statement") if isinstance(envelope, dict) else None
    if not isinstance(statement, str):
        raise ReleaseRefusal(name, "provenance_statement_unreadable")
    try:
        data = base64.b64decode(statement, validate=True)
    except ValueError as error:
        raise ReleaseRefusal(name, "provenance_statement_unreadable") from error
    return strict_json(data, name, "provenance_statement_unreadable")


def _check_bundle(document: object, file: str, digest: str, name: str) -> None:
    if not isinstance(document, dict) or document.get("version") != 1:
        raise ReleaseRefusal(name, "provenance_not_selected")
    bundles = document.get("attestation_bundles")
    if set(document) != {"version", "attestation_bundles"} or not isinstance(bundles, list):
        raise ReleaseRefusal(name, "provenance_not_selected")
    if len(bundles) != 1 or not isinstance(bundles[0], dict):
        raise ReleaseRefusal(name, "provenance_bundles_not_one")
    if bundles[0].get("publisher") != PUBLISHER:
        raise ReleaseRefusal(name, "provenance_publisher_not_selected")
    attestations = bundles[0].get("attestations")
    if not isinstance(attestations, list) or not attestations:
        raise ReleaseRefusal(name, "provenance_attestations_missing")
    expected = {
        "_type": STATEMENT_TYPE,
        "subject": [{"name": file, "digest": {"sha256": digest}}],
        "predicateType": PUBLISH_PREDICATE,
        "predicate": None,
    }
    for attestation in attestations:
        if _statement(attestation, name) != expected:
            raise ReleaseRefusal(name, "provenance_subject_not_selected")


def check_provenance(dist: Path, manifest: Path, bundles: Path) -> list[str]:
    """Check the PyPI provenance of every distribution file against the file itself.

    Parameters
    ----------
    dist : pathlib.Path
        Directory holding exactly the published files.
    manifest : pathlib.Path
        The ``SHA256SUMS`` manifest of those files.
    bundles : pathlib.Path
        Directory holding exactly one ``<file>.provenance.json`` per file, as PyPI's integrity
        API serves it; a link is refused.

    Returns
    -------
    list of str
        The file names whose provenance was checked.
    """
    files = verify_manifest(dist, manifest)
    digests = read_manifest(manifest)
    if bundles.is_symlink():
        raise ReleaseRefusal("bundles", "bundles_link_refused")
    try:
        present = sorted(path.name for path in bundles.iterdir())
    except OSError as error:
        raise ReleaseRefusal("bundles", "bundles_unavailable", 3) from error
    if present != sorted(file + BUNDLE_SUFFIX for file in files):
        raise ReleaseRefusal("bundles", "bundles_not_selected")
    for file in files:
        name = file + BUNDLE_SUFFIX
        document = strict_json(read_input(bundles / name, name), name, "provenance_not_json")
        _check_bundle(document, file, digests[file], name)
    return files


class _Arguments(argparse.Namespace):
    command: str
    root: str
    dist: str
    manifest: str
    output_dir: str
    bundles: str


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("sbom", "provenance"):
        command = commands.add_parser(name, exit_on_error=False)
        command.add_argument("--dist", required=True)
        command.add_argument("--manifest", required=True)
        if name == "sbom":
            command.add_argument("--root", default=".")
            command.add_argument("--output-dir", required=True)
        else:
            command.add_argument("--bundles", required=True)
    return parser


def _run(args: _Arguments) -> dict[str, object]:
    dist, manifest = Path(args.dist), Path(args.manifest)
    if args.command == "sbom":
        return {"sbom": write_sbom(Path(args.root), dist, manifest, Path(args.output_dir))}
    return {"files": check_provenance(dist, manifest, Path(args.bundles))}


def main(argv: list[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run one release-asset command and write its scoped JSON report.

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
        document = {"gate": "release_assets", "status": "invalid", "reasons": ["invalid_arguments"]}
        code = 4
    else:
        try:
            result = _run(args)
        except ReleaseRefusal as refusal:
            code = refusal.exit_code
            document = {
                "gate": "release_assets",
                "command": args.command,
                "status": {2: "refused", 3: "unavailable", 4: "invalid"}[code],
                "reasons": [{"path": refusal.path, "code": refusal.code}],
            }
        else:
            code = 0
            document = {
                "gate": "release_assets",
                "command": args.command,
                "status": "pass",
                "reasons": [],
                **result,
            }
    destination = sys.stdout if output is None else output
    try:
        destination.write(json.dumps(document, sort_keys=True, indent=2) + "\n")
        destination.flush()
    except (OSError, ValueError):
        return max(3, code)
    return code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
