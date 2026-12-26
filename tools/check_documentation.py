# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — source and rendered documentation
"""Inspect actual source and native-rendered documentation without running a builder."""

from __future__ import annotations

import argparse
import ast
import datetime
import json
import os
import re
import sys
import tomllib
from pathlib import Path
from typing import TextIO
from urllib.parse import unquote, urlsplit

from check_repository_metadata import LIFECYCLE
from documentation_html import HtmlDocument, inspect_html
from documentation_policy import (
    API_MODULES,
    BENCHMARK_MODULES,
    CONCEPT_DOI,
    DOI_LINKS,
    FORBIDDEN_TEXT,
    PRIVATE_PARTS,
    RELEASE_COMMANDS,
    RELEASE_LINKS,
    RELEASE_TAG_URL_PREFIX,
    RENDERED_ROOT_DOCUMENTS,
    ROOT_DOCUMENTS,
    SITE_PATH,
    UNSUPPORTED_CLAIM,
    DocumentationIssue,
    DocumentationReport,
    _linked,
    _read,
    validate_documentation_configuration,
)
from process_exit import run_main
from repository_policy import CHANGELOG_FRAGMENT, changelog_fragments, release_headings

_RELEASED = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
_RELEASE_DATE = re.compile(r" - [0-9]{4}-[0-9]{2}-[0-9]{2}")
_CITATION_DOI = re.compile(r"(?m)^doi: (\S+)$")


def changelog_admitted(text: str, package_version: str, lifecycle: str) -> bool:
    """Admit the changelog's release sections for the repository's lifecycle.

    ``[Unreleased]`` always comes first and only once. Released sections are admitted only in the
    ``release_or_deployment`` lifecycle, each as ``[X.Y.Z] - YYYY-MM-DD``, newest first, and none
    newer than the package version. Every release date must be a real calendar date.

    Parameters
    ----------
    text : str
        The changelog source.
    package_version : str
        The version in ``pyproject.toml``.
    lifecycle : str
        The repository's declared lifecycle.

    Returns
    -------
    bool
        Whether the section headings are admitted.
    """
    headings = release_headings(text)
    if not headings or headings[0][0] != "Unreleased":
        return False
    released = headings[1:]
    if not released:
        return True
    if lifecycle != "release_or_deployment":
        return False
    package = _RELEASED.match(package_version)
    if package is None:
        return False
    versions: list[tuple[int, ...]] = []
    for name, rest in released:
        match = _RELEASED.fullmatch(name)
        if match is None or not _RELEASE_DATE.fullmatch(rest):
            return False
        try:
            datetime.date.fromisoformat(rest[3:])
        except ValueError:
            return False
        versions.append(tuple(int(part) for part in match.groups()))
    ordered = all(newer > older for newer, older in zip(versions, versions[1:], strict=False))
    return ordered and versions[0] <= tuple(int(part) for part in package.groups())


# A whole install command: it starts the text or follows whitespace, an opening bracket or a quote, and
# it ends the text or is followed by whitespace, a closing bracket, a quote or sentence punctuation that
# itself ends the text or precedes whitespace. It may not go on, even after a space or an opening
# parenthesis, into a version specifier, an extra, a direct reference, an option or another line.
RELEASE_COMMAND = re.compile(
    r"(?<![^\s(`'\"])(?:"
    + "|".join(re.escape(command) for command in sorted(RELEASE_COMMANDS, key=len, reverse=True))
    + r")(?=\Z|[\s)`'\"]|[.,;:!?](?:\Z|\s))"
    + r"(?![^\S\n]*\(?[^\S\n]*[@<>=!~\[\\]|[^\S\n]+[\"'`]?--?[A-Za-z])"
)


def unsupported_claim(text: str, lifecycle: str, version: str) -> bool:
    """Report an unsupported publication claim in visible text.

    Parameters
    ----------
    text : str
        Visible text of a document, with the line breaks of its commands.
    lifecycle : str
        The repository's declared lifecycle.
    version : str
        The declared package version.

    Returns
    -------
    bool
        True when the text carries a claim the repository does not support. In the
        ``release_or_deployment`` lifecycle, with a declared version, each whole install command
        in ``RELEASE_COMMANDS`` is admitted first; release links are admitted only as links.
        Every other form is still refused.
    """
    if lifecycle == "release_or_deployment" and version:
        text = RELEASE_COMMAND.sub(" ", text)
    return UNSUPPORTED_CLAIM.search(text) is not None


def unsupported_link(value: str, lifecycle: str, version: str, *, declared: bool = False) -> bool:
    """Report an unsupported publication claim in one document link.

    Parameters
    ----------
    value : str
        One href or src value of a document.
    lifecycle : str
        The repository's declared lifecycle.
    version : str
        The declared package version.
    declared : bool
        Whether ``CITATION.cff`` declares the repository's concept DOI.

    Returns
    -------
    bool
        True when the link carries a claim the repository does not support. In the
        ``release_or_deployment`` lifecycle, with a declared version, a link whose whole value is
        one of ``RELEASE_LINKS`` or this repository's release tag of that version is admitted.
        While the concept DOI is declared, a link whose whole value is one of ``DOI_LINKS`` is
        admitted. Every other link is checked like text.
    """
    if declared and value in DOI_LINKS:
        return False
    admitted = (*RELEASE_LINKS, RELEASE_TAG_URL_PREFIX + "v" + version)
    if lifecycle == "release_or_deployment" and version and value in admitted:
        return False
    return UNSUPPORTED_CLAIM.search(value) is not None


def doi_declared(root: Path) -> bool:
    """Report whether ``CITATION.cff`` declares exactly the repository's concept DOI.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout.

    Returns
    -------
    bool
        True only when the citation metadata is readable and its one ``doi`` field is
        ``CONCEPT_DOI``.
    """
    try:
        text = (root / "CITATION.cff").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return _CITATION_DOI.findall(text) == [CONCEPT_DOI]


def package_version(root: Path) -> str:
    """Return the version ``pyproject.toml`` declares, or an empty string when none is readable.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout.

    Returns
    -------
    str
        The declared package version, or ``""``.
    """
    try:
        with (root / "pyproject.toml").open("rb") as stream:
            project = tomllib.load(stream).get("project", {})
    except (OSError, ValueError, RecursionError):
        return ""
    version = project.get("version") if isinstance(project, dict) else None
    return version if isinstance(version, str) else ""


def _tree(root: Path, relative: str, limit: int) -> tuple[list[str], list[DocumentationIssue]]:
    pending = [root / relative]
    files: list[str] = []
    issues: list[DocumentationIssue] = []
    count = 0
    while pending:
        directory = pending.pop()
        name = directory.relative_to(root).as_posix()
        if _linked(root, directory):
            issues.append(DocumentationIssue(name, "documentation_link_refused"))
            continue
        try:
            for path in directory.iterdir():
                count += 1
                if count > limit:
                    return files, [*issues, DocumentationIssue(relative, "document_tree_limit")]
                child = path.relative_to(root).as_posix()
                if relative == "docs" and "internal" in path.relative_to(root / "docs").parts:
                    continue
                if path.is_symlink():
                    issues.append(DocumentationIssue(child, "documentation_link_refused"))
                elif path.is_dir():
                    pending.append(path)
                else:
                    files.append(child)
        except OSError:
            issues.append(DocumentationIssue(name, "document_directory_unavailable", 3))
    return sorted(files), issues


def _root_documents(root: Path) -> tuple[list[str], list[DocumentationIssue]]:
    names = set(ROOT_DOCUMENTS)
    try:
        for count, path in enumerate(root.iterdir(), start=1):
            if count > 512:
                return sorted(names), [DocumentationIssue("source_root", "document_tree_limit")]
            if path.suffix == ".md":
                names.add(path.name)
    except OSError:
        return sorted(names), [
            DocumentationIssue("source_root", "document_directory_unavailable", 3)
        ]
    return sorted(names), []


def _without_header(text: str) -> str:
    lines = text.splitlines()
    if len(lines) >= 9 and lines[0] == "<!--" and lines[8] == "-->":
        return "\n".join(lines[9:])
    return text


def _decode(root: Path, name: str) -> str | DocumentationIssue:
    raw = _read(root, name)
    if isinstance(raw, DocumentationIssue):
        return raw
    try:
        return raw.decode("utf-8")
    except UnicodeError:
        return DocumentationIssue(name, "invalid_document_utf8")


def api_source_name(module: str) -> str:
    """Return the repository path of a documented module.

    Parameters
    ----------
    module : str
        A dotted package module, which lives under ``src``, or the bare name of a tool
        or benchmark.

    Returns
    -------
    str
        ``src/<package>/<module>.py`` for a dotted name, else ``tools/<name>.py`` or
        ``benchmarks/<name>.py``.
    """
    if "." in module:
        return "src/" + module.replace(".", "/") + ".py"
    return ("benchmarks/" if module in BENCHMARK_MODULES else "tools/") + module + ".py"


def _api_anchors(root: Path, module: str) -> frozenset[str] | DocumentationIssue:
    name = api_source_name(module)
    source = _decode(root, name)
    if isinstance(source, DocumentationIssue):
        return source
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return DocumentationIssue(name, "invalid_api_source")
    symbols: set[str] = set()
    definitions = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    for node in tree.body:
        if isinstance(node, definitions) and not node.name.startswith("_"):
            qualified = module + "." + node.name
            symbols.add(qualified)
            if isinstance(node, ast.ClassDef):
                symbols.update(
                    qualified + "." + method.name
                    for method in node.body
                    if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and not method.name.startswith("_")
                )
    return frozenset(symbols)


def _link_issues(
    root: Path,
    name: str,
    document: HtmlDocument,
    anchors: dict[Path, frozenset[str]],
    version: str,
    declared: bool,
    base: str = "/",
) -> list[DocumentationIssue]:
    reasons: list[DocumentationIssue] = []
    for index, value in enumerate(document.links):
        location = name + ":link[" + str(index) + "]"
        if unsupported_link(value, LIFECYCLE, version, declared=declared):
            reasons.append(DocumentationIssue(location, "unsupported_publication_claim"))
        try:
            link = urlsplit(value)
        except ValueError:
            reasons.append(DocumentationIssue(location, "invalid_document_link"))
            continue
        if (link.scheme in {"https", "http"} and not link.netloc) or (
            link.scheme == "mailto" and not link.path
        ):
            reasons.append(DocumentationIssue(location, "invalid_document_link"))
            continue
        if link.scheme in {"https", "http", "mailto"} or (not link.scheme and link.netloc):
            continue
        if link.scheme:
            reasons.append(DocumentationIssue(location, "unsupported_link_scheme"))
            continue
        decoded = unquote(link.path)
        if "\0" in decoded:
            reasons.append(DocumentationIssue(location, "invalid_document_link"))
            continue
        target = Path(os.path.abspath(root / name)).parent / decoded
        if not link.path:
            target = root / name
        elif decoded.startswith("/"):
            if not decoded.startswith(base):
                reasons.append(DocumentationIssue(location, "local_link_outside_scope"))
                continue
            target = root / decoded.removeprefix(base).lstrip("/")
        target = Path(os.path.abspath(target))
        try:
            relative = target.relative_to(root)
        except ValueError:
            reasons.append(DocumentationIssue(location, "local_link_outside_scope"))
            continue
        if any(part in PRIVATE_PARTS for part in relative.parts):
            reasons.append(DocumentationIssue(location, "private_document_link"))
            continue
        if _linked(root, target):
            reasons.append(DocumentationIssue(location, "documentation_link_refused"))
            continue
        if target.is_dir():
            target /= "index.html"
        if not target.is_file():
            reasons.append(DocumentationIssue(location, "local_link_unavailable"))
        elif link.fragment and unquote(link.fragment) not in anchors.get(target, frozenset()):
            reasons.append(DocumentationIssue(location, "local_anchor_unavailable"))
    return reasons


def _page_issues(
    root: Path, name: str, doc: HtmlDocument, built: HtmlDocument, *, api: bool
) -> list[DocumentationIssue]:
    """Compare one rendered page with its source."""
    reasons: list[DocumentationIssue] = []
    if not doc.headings <= built.anchors:
        reasons.append(DocumentationIssue(name, "rendered_headings_differ"))
    # The article of a page without API reference holds its source and nothing else.
    if not api and built.article_text != "".join(doc.visible_text.split()):
        reasons.append(DocumentationIssue(name, "rendered_text_differs"))
    for fragment, preformatted in doc.text:
        fragment = " ".join(fragment.split())
        if not preformatted and fragment.startswith(":::"):
            module = fragment.removeprefix(":::").strip()
            if module not in built.anchors:
                reasons.append(DocumentationIssue(name, "rendered_api_unavailable"))
            elif module in API_MODULES:
                expected = _api_anchors(root, module)
                if isinstance(expected, DocumentationIssue):
                    reasons.append(expected)
                elif not expected <= built.anchors:
                    reasons.append(DocumentationIssue(name, "rendered_api_symbol_unavailable"))
        elif fragment not in built.visible_text:
            reasons.append(DocumentationIssue(name, "rendered_text_differs"))
    return reasons


def validate_documentation(root: Path) -> DocumentationReport:
    """Inspect source pages, publication metadata and actual rendered HTML.

    Parameters
    ----------
    root : pathlib.Path
        Read-only caller-selected checkout. Native output must already exist at
        .tool-cache/site from the separate strict build.

    Returns
    -------
    DocumentationReport
        Actual content/link/projection results, with every failure preserved.

    Notes
    -----
    This function never invokes or certifies a builder. The Make/docs hook first
    runs the actual strict MkDocs command and only then calls this inspection.
    Direct inspection checks the existing artifact against source; it does not
    attest its producer, external URL availability or domain capabilities.
    """
    configuration = validate_documentation_configuration(root)
    if configuration.exit_code:
        return DocumentationReport(configuration.reasons)
    root = Path(os.path.abspath(root))
    version = package_version(root)
    declared = doi_declared(root)
    reasons: list[DocumentationIssue] = []
    try:
        import markdown
    except ImportError:
        return DocumentationReport(
            tuple([*reasons, DocumentationIssue("markdown", "renderer_library_unavailable", 3)])
        )
    sources, issues = _tree(root, "docs", 512)
    reasons.extend(issues)
    sources = [name for name in sources if name.endswith(".md")]
    roots, issues = _root_documents(root)
    reasons.extend(issues)
    sources.extend(roots)
    sources.extend(sorted(changelog_fragments(root)))
    site = root / ".tool-cache/site"
    rendered, issues = _tree(root, ".tool-cache/site", 1024)
    reasons.extend(issues)
    remaining_bytes = 16_777_216
    documents: dict[str, HtmlDocument] = {}
    html: dict[str, HtmlDocument] = {}
    for name in sources:
        text = _decode(root, name)
        if isinstance(text, DocumentationIssue):
            reasons.append(text)
            continue
        remaining_bytes -= len(text.encode("utf-8"))
        if remaining_bytes < 0:
            return DocumentationReport(
                tuple(
                    [*reasons, DocumentationIssue("documentation_cohort", "document_cohort_limit")]
                )
            )
        doc = inspect_html(markdown.markdown(text, extensions=["fenced_code", "tables", "toc"]))
        documents[name] = doc
        if not doc.headings and not CHANGELOG_FRAGMENT.fullmatch(name):
            reasons.append(DocumentationIssue(name, "document_content_empty"))
        if FORBIDDEN_TEXT.search(doc.visible_text) or FORBIDDEN_TEXT.search(_without_header(text)):
            reasons.append(DocumentationIssue(name, "private_or_provenance_text_visible"))
        if unsupported_claim(doc.command_text, LIFECYCLE, version):
            reasons.append(DocumentationIssue(name, "unsupported_publication_claim"))
        if name == "CHANGELOG.md" and not changelog_admitted(text, version, LIFECYCLE):
            reasons.append(DocumentationIssue(name, "release_not_selected"))
    for name in rendered:
        relative = Path(name).relative_to(".tool-cache/site")
        if any(part in PRIVATE_PARTS for part in relative.parts):
            reasons.append(DocumentationIssue(name, "private_rendered_path"))
        if name.endswith(".html"):
            text = _decode(root, name)
            if isinstance(text, DocumentationIssue):
                reasons.append(text)
            else:
                remaining_bytes -= len(text.encode("utf-8"))
                if remaining_bytes < 0:
                    return DocumentationReport(
                        tuple(
                            [
                                *reasons,
                                DocumentationIssue("documentation_cohort", "document_cohort_limit"),
                            ]
                        )
                    )
                html[name] = inspect_html(text)
                if FORBIDDEN_TEXT.search(html[name].visible_text):
                    reasons.append(DocumentationIssue(name, "private_or_provenance_text_visible"))
                if unsupported_claim(html[name].command_text, LIFECYCLE, version):
                    reasons.append(DocumentationIssue(name, "unsupported_publication_claim"))
    if not html:
        reasons.append(DocumentationIssue(".tool-cache/site", "rendered_html_unavailable", 3))
    source_anchors = {root / name: doc.anchors for name, doc in documents.items()}
    site_anchors = {root / name: doc.anchors for name, doc in html.items()}
    for name, doc in documents.items():
        reasons.extend(_link_issues(root, name, doc, source_anchors, version, declared))
        directives = [
            fragment.removeprefix(":::").strip()
            for fragment, pre in doc.text
            if not pre and fragment.strip().startswith(":::")
        ]
        for module in directives:
            path = root / api_source_name(module)
            if module not in API_MODULES or not path.is_file() or _linked(root, path):
                reasons.append(DocumentationIssue(name, "api_reference_unavailable"))
        if not name.startswith("docs/"):
            if directives:
                reasons.append(DocumentationIssue(name, "api_reference_outside_renderer"))
            if name not in RENDERED_ROOT_DOCUMENTS:
                continue
            relative = Path(name).with_suffix("")
        else:
            relative = Path(name).relative_to("docs").with_suffix("")
        output = (
            relative.parent / "index.html" if relative.name == "index" else relative / "index.html"
        )
        built = html.get(".tool-cache/site/" + output.as_posix())
        if built is None:
            reasons.append(DocumentationIssue(name, "rendered_page_unavailable", 3))
            continue
        reasons.extend(_page_issues(root, name, doc, built, api=bool(directives)))
    for name, doc in html.items():
        reasons.extend(
            _link_issues(
                site,
                str(Path(name).relative_to(".tool-cache/site")),
                doc,
                site_anchors,
                version,
                declared,
                SITE_PATH,
            )
        )
    required_text = {
        "README.md": "There is no append, project or withdraw command, no registered record format, and no stored record, roster or public projection.",
        "docs/index.md": "It has no append, project or withdraw command, no registered record format and no stored record.",
    }
    for name, text in required_text.items():
        if name in documents and text not in documents[name].visible_text:
            reasons.append(DocumentationIssue(name, "initial_nonclaim_missing"))
    return DocumentationReport(
        tuple(sorted(set(reasons), key=lambda x: (x.path, x.code, x.exit_code)))
    )


class _Arguments(argparse.Namespace):
    root: str
    json: bool
    configuration_only: bool


def main(argv: list[str] | None = None, *, stdout: TextIO | None = None) -> int:
    """Run read-only documentation inspection with fixed caller diagnostics.

    Parameters
    ----------
    argv : list of str or None
        Explicit arguments, or process arguments when None.
    stdout : text stream or None
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        Zero for the named inspection, 2 for refusal, 3 for unavailable input or
        output, and 4 for invalid invocation. Help does not inspect a build.
    """
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    parser.add_argument("--root", default=".", help="Read-only source and native output root.")
    parser.add_argument("--json", action="store_true", help="Emit a JSON report.")
    parser.add_argument(
        "--configuration-only",
        action="store_true",
        help="Check selected inputs before a build; do not inspect HTML.",
    )
    try:
        args, unknown = parser.parse_known_args(argv, namespace=_Arguments())
    except argparse.ArgumentError:
        report = DocumentationReport((DocumentationIssue("invocation", "invalid_arguments", 4),))
        json_output = True
    else:
        json_output = args.json
        report = (
            DocumentationReport((DocumentationIssue("invocation", "unknown_arguments", 4),))
            if unknown
            else (
                validate_documentation_configuration(Path(args.root))
                if args.configuration_only
                else validate_documentation(Path(args.root))
            )
        )
    document = report.as_dict()
    text = (
        json.dumps(document, sort_keys=True, indent=2) + "\n"
        if json_output
        else "documentation: "
        + str(document["status"])
        + "\n"
        + "".join(f"{x.path}: {x.code}\n" for x in report.reasons)
    )
    destination = sys.stdout if stdout is None else stdout
    try:
        destination.write(text)
        destination.flush()
    except (OSError, ValueError):
        return max(3, report.exit_code)
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
