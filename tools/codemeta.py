# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — software metadata
"""Select ``codemeta.json``, the CodeMeta 2.0 description of this repository's software.

The document is selected from committed inputs only: ``pyproject.toml`` gives the version, the
description, the licence, the supported Python range, the runtime dependencies, the project links
and any declared keywords; ``CITATION.cff`` gives the name, the release date, the concept DOI and the authors, read
with fixed line rules; the descriptor gives the evidence maturity, which sets the development
status, and the public remote, which the repository link must equal. A term that no committed
input states is omitted. A value that cannot be stated honestly is refused: a runtime
dependency in a form that is not described, an evidence maturity without a development status, a
repository link that is not the public remote, a citation version that differs from the project
version.

The repository-metadata check requires the committed ``codemeta.json`` to equal this selection
byte for byte. ``write`` writes the selection; it is the only way the file is produced.
"""

from __future__ import annotations

import argparse
import datetime
import errno
import hashlib
import json
import os
import re
import stat
import sys
import tomllib
from pathlib import Path
from typing import NoReturn, TextIO

from process_exit import run_main
from runtime_dependencies import Dependency, DependencyRefusal, declared_dependencies

NAME = "codemeta.json"
#: CodeMeta 2.0, the context Software Heritage's metadata indexer reads; every term used here is in it.
CONTEXT = "https://doi.org/10.5063/schema/codemeta-2.0"
SPDX_LICENCE_URL = "https://spdx.org/licenses/"
#: The development status of each evidence maturity, as repostatus.org terms. A maturity that is
#: not listed has no status the evidence supports yet, so it is refused.
DEVELOPMENT_STATUS = {
    "architecture_only": "https://www.repostatus.org/#concept",
    "computational_prototype": "https://www.repostatus.org/#wip",
}
#: The CodeMeta term each project link fills. The changelog link has no CodeMeta term.
LINK_TERMS = {
    "Homepage": "url",
    "Repository": "codeRepository",
    "Documentation": "softwareHelp",
    "Issues": "issueTracker",
}
MAX_INPUT_BYTES = 1_048_576
READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
WRITE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC
CITATION_FIELDS = {
    "title": re.compile(r"(?m)^title: (\S.*)$"),
    "version": re.compile(r"(?m)^version: (\S+)$"),
    "date-released": re.compile(r"(?m)^date-released: '([0-9]{4}-[0-9]{2}-[0-9]{2})'$"),
    "doi": re.compile(r"(?m)^doi: (10\.[0-9]{4,9}/\S+)$"),
}
AUTHOR = re.compile(
    r"(?m)^  - family-names: (\S.*)\n    given-names: (\S.*)\n"
    r"    orcid: (https://orcid\.org/[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X])$"
)
AUTHOR_ENTRY = re.compile(r"(?m)^  - ")
SPDX_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+-]*")


class CodemetaRefusal(Exception):
    """Carry one controlled refusal with its located reason.

    Parameters
    ----------
    path : str
        Fixed input name the reason belongs to.
    code : str
        Authored diagnostic identifier.
    exit_code : int
        Refusal (2) or unavailable input or output (3).
    """

    def __init__(self, path: str, code: str, exit_code: int = 2) -> None:
        super().__init__(path, code)
        self.path = path
        self.code = code
        self.exit_code = exit_code


def _project(
    pyproject: bytes,
) -> tuple[dict[str, str], dict[str, str], list[str], tuple[Dependency, ...]]:
    try:
        project = tomllib.loads(pyproject.decode("utf-8")).get("project")
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError) as error:
        raise CodemetaRefusal("pyproject.toml", "project_metadata_not_selected") from error
    if not isinstance(project, dict):
        raise CodemetaRefusal("pyproject.toml", "project_metadata_not_selected")
    fields = {
        key: project.get(key) for key in ("version", "description", "license", "requires-python")
    }
    selected = {key: value for key, value in fields.items() if isinstance(value, str) and value}
    if len(selected) != len(fields) or not SPDX_IDENTIFIER.fullmatch(selected["license"]):
        raise CodemetaRefusal("pyproject.toml", "project_metadata_not_selected")
    try:
        needed = declared_dependencies(project)
    except DependencyRefusal as refused:
        raise CodemetaRefusal(refused.path, refused.code) from refused
    urls = project.get("urls")
    links = {
        key: value
        for key in LINK_TERMS
        if isinstance(urls, dict)
        and isinstance(value := urls.get(key), str)
        and value.startswith("https://")
    }
    if len(links) != len(LINK_TERMS):
        raise CodemetaRefusal("pyproject.toml", "project_links_not_selected")
    keywords = project.get("keywords", [])
    if not isinstance(keywords, list) or not all(
        isinstance(keyword, str) and keyword for keyword in keywords
    ):
        raise CodemetaRefusal("pyproject.toml", "project_keywords_not_selected")
    return selected, links, keywords, needed


def _citation(citation: bytes) -> tuple[dict[str, str], list[dict[str, str]]]:
    try:
        text = citation.decode("utf-8")
    except UnicodeDecodeError as error:
        raise CodemetaRefusal("CITATION.cff", "citation_not_utf8") from error
    fields: dict[str, str] = {}
    for key, pattern in CITATION_FIELDS.items():
        found = pattern.findall(text)
        if len(found) != 1:
            raise CodemetaRefusal("CITATION.cff", "citation_field_not_selected")
        fields[key] = str(found[0])
    try:
        datetime.date.fromisoformat(fields["date-released"])
    except ValueError as error:
        raise CodemetaRefusal("CITATION.cff", "citation_date_invalid") from error
    authors = AUTHOR.findall(text)
    if not authors or len(authors) != len(AUTHOR_ENTRY.findall(text)):
        raise CodemetaRefusal("CITATION.cff", "citation_authors_not_selected")
    people = [
        {"@id": orcid, "@type": "Person", "familyName": family, "givenName": given}
        for family, given, orcid in authors
    ]
    return fields, people


def _requirement(dependency: Dependency) -> dict[str, str]:
    """State one package that this one needs at run time, with the versions that it accepts."""
    return {
        "@type": "SoftwareApplication",
        "identifier": f"https://pypi.org/project/{dependency.name}/",
        "name": dependency.name,
        "version": dependency.versions,
    }


def select_codemeta(
    pyproject: bytes, citation: bytes, evidence_maturity: str, public_remote: str
) -> dict[str, object]:
    """Select the CodeMeta document from the committed inputs.

    Parameters
    ----------
    pyproject : bytes
        The content of ``pyproject.toml``.
    citation : bytes
        The content of ``CITATION.cff``.
    evidence_maturity : str
        The evidence maturity the descriptor declares.
    public_remote : str
        The public remote the descriptor declares.

    Returns
    -------
    dict
        The CodeMeta 2.0 document.
    """
    project, links, keywords, needed = _project(pyproject)
    fields, people = _citation(citation)
    if fields["version"] != project["version"]:
        raise CodemetaRefusal("CITATION.cff", "citation_version_mismatch")
    if evidence_maturity not in DEVELOPMENT_STATUS:
        raise CodemetaRefusal("repository-domain.json", "development_status_not_selected")
    if links["Repository"] != public_remote:
        raise CodemetaRefusal("pyproject.toml", "repository_link_not_public_remote")
    document: dict[str, object] = {
        "@context": CONTEXT,
        "@type": "SoftwareSourceCode",
        "author": people,
        "datePublished": fields["date-released"],
        "description": project["description"],
        "developmentStatus": DEVELOPMENT_STATUS[evidence_maturity],
        "identifier": "https://doi.org/" + fields["doi"],
        "license": SPDX_LICENCE_URL + project["license"],
        "name": fields["title"],
        "programmingLanguage": "Python",
        "runtimePlatform": "Python " + project["requires-python"],
        "softwareRequirements": [_requirement(one) for one in needed],
        "version": project["version"],
    }
    for key, term in LINK_TERMS.items():
        document[term] = links[key]
    if keywords:
        document["keywords"] = keywords
    return document


def encode(document: dict[str, object]) -> bytes:
    """Return the one canonical byte form of a CodeMeta document.

    Parameters
    ----------
    document : dict
        A selected document.

    Returns
    -------
    bytes
        Sorted keys, two-space indentation, UTF-8 and a final newline.
    """
    return (json.dumps(document, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def _read(root: Path, name: str) -> bytes:
    try:
        descriptor = os.open(root / name, READ_FLAGS)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise CodemetaRefusal(name, "input_not_regular")
            with os.fdopen(descriptor, "rb") as stream:
                descriptor = -1
                data = stream.read(MAX_INPUT_BYTES + 1)
        finally:
            if descriptor >= 0:
                os.close(descriptor)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise CodemetaRefusal(name, "input_link_refused") from error
        raise CodemetaRefusal(name, "input_unavailable", 3) from error
    if len(data) > MAX_INPUT_BYTES:
        raise CodemetaRefusal(name, "input_limit_exceeded")
    return data


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate member")
        result[key] = value
    return result


def _reject_constant(_value: str) -> NoReturn:
    raise ValueError("nonfinite JSON constant")


def _descriptor(root: Path) -> tuple[str, str]:
    name = "repository-domain.json"
    try:
        document = json.loads(
            _read(root, name).decode("utf-8"),
            object_pairs_hook=_unique,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise CodemetaRefusal(name, "descriptor_not_json") from error
    values = [
        document.get(key) if isinstance(document, dict) else None
        for key in ("evidence_maturity", "public_remote")
    ]
    if not all(isinstance(value, str) for value in values):
        raise CodemetaRefusal(name, "descriptor_fields_missing")
    return str(values[0]), str(values[1])


def write_codemeta(root: Path) -> str:
    """Write the selected ``codemeta.json`` into the repository.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout.

    Returns
    -------
    str
        The SHA-256 of the written bytes.
    """
    evidence_maturity, public_remote = _descriptor(root)
    data = encode(
        select_codemeta(
            _read(root, "pyproject.toml"),
            _read(root, "CITATION.cff"),
            evidence_maturity,
            public_remote,
        )
    )
    try:
        descriptor = os.open(root / NAME, WRITE_FLAGS, 0o644)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise CodemetaRefusal(NAME, "output_link_refused") from error
        raise CodemetaRefusal(NAME, "output_unavailable", 3) from error
    return hashlib.sha256(data).hexdigest()


class _Arguments(argparse.Namespace):
    command: str
    root: str


def main(argv: list[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run the ``write`` command and write its JSON report.

    Parameters
    ----------
    argv : list of str or None
        Command arguments, or the current process arguments.
    output : text stream or None
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        Zero when written, 2 for refusal, 3 for unavailable input or output and 4 for invalid
        invocation. Help is informational.
    """
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("write", exit_on_error=False).add_argument("--root", default=".")
    document: dict[str, object]
    try:
        args, unknown = parser.parse_known_args(argv, namespace=_Arguments())
    except argparse.ArgumentError:
        unknown = ["invalid_arguments"]
    if unknown:
        document = {"gate": "codemeta", "status": "invalid", "reasons": ["invalid_arguments"]}
        code = 4
    else:
        try:
            digest = write_codemeta(Path(args.root))
        except CodemetaRefusal as refusal:
            code = refusal.exit_code
            document = {
                "gate": "codemeta",
                "status": {2: "refused", 3: "unavailable"}[code],
                "reasons": [{"path": refusal.path, "code": refusal.code}],
            }
        else:
            code = 0
            document = {"gate": "codemeta", "status": "written", "sha256": digest}
    destination = sys.stdout if output is None else output
    try:
        destination.write(json.dumps(document, sort_keys=True, indent=2) + "\n")
        destination.flush()
    except (OSError, ValueError):
        return max(3, code)
    return code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
