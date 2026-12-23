# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — render original repository policies
"""Include maintained root policies in the native documentation file collection."""

from __future__ import annotations

from pathlib import Path

from mkdocs.config.defaults import MkDocsConfig
from mkdocs.exceptions import PluginError
from mkdocs.structure.files import File, Files

from documentation_policy import RENDERED_ROOT_DOCUMENTS, DocumentationIssue, _read

#: The reservation of text and data mining that NOTICE.md makes, as the TDM Reservation Protocol reads it from a
#: page. The files the protocol reads from the root of a host belong to the site of the domain, not to this one.
MINING_RESERVATION = '<meta name="tdm-reservation" content="1">'
#: Accessibility corrections of the theme, found by the accessibility check (WCAG 2.2 A and AA): the footer notice at
#: the theme's readable footer contrast, links inside text underlined so colour is not their only mark, and code
#: blocks wrapped so no region needs keyboard scrolling; the highlighter's muted colours (comments, generic output,
#: operators, punctuation, variables) take #5c6670, 5.37:1 on the code background #f5f5f5, because the theme's
#: light foreground misses the 4.5:1 that WCAG AA requires for text.
ACCESSIBILITY_STYLE = (
    "<style>"
    ".md-copyright{color:var(--md-footer-fg-color--light)}"
    ".md-typeset a{text-decoration:underline}"
    ".md-typeset pre>code{white-space:pre-wrap;overflow-wrap:anywhere}"
    ":root,[data-md-color-scheme=default]{--md-code-hl-comment-color:#5c6670;--md-code-hl-generic-color:#5c6670;"
    "--md-code-hl-operator-color:#5c6670;--md-code-hl-punctuation-color:#5c6670;--md-code-hl-variable-color:#5c6670}"
    "</style>"
)


def on_files(files: Files, *, config: MkDocsConfig) -> Files:
    """Render selected policies from their original repository files.

    Parameters
    ----------
    files : mkdocs.structure.files.Files
        Native collection produced from the configured documentation directory.
    config : mkdocs.config.defaults.MkDocsConfig
        Loaded native configuration whose path identifies the repository root.

    Returns
    -------
    mkdocs.structure.files.Files
        The same collection with fixed root policy sources added, without
        copying their content or admitting arbitrary repository files.

    Raises
    ------
    mkdocs.exceptions.PluginError
        A policy is unavailable, linked, oversized or has a colliding route.
    """
    root = Path(config.config_file_path).parent
    for name in sorted(RENDERED_ROOT_DOCUMENTS):
        if files.get_file_from_path(name) is not None:
            raise PluginError(f"Repository policy route already exists: {name}")
        source = _read(root, name)
        if isinstance(source, DocumentationIssue):
            raise PluginError(f"Repository policy unavailable: {name} ({source.code})")
        files.append(File(name, str(root), config.site_dir, config.use_directory_urls))
    return files


def on_post_page(output: str, *, page: object, config: MkDocsConfig) -> str:
    """Add the mining reservation and the theme's accessibility corrections to every rendered page.

    Parameters
    ----------
    output : str
        The rendered page.
    page : object
        The page, a ``mkdocs.structure.pages.Page``; unused.
    config : mkdocs.config.defaults.MkDocsConfig
        The loaded configuration; unused.

    Returns
    -------
    str
        The page with both as the last elements of its head.

    Raises
    ------
    mkdocs.exceptions.PluginError
        The page has no single head end.
    """
    return _styled(output)


def on_post_template(output_content: str, *, template_name: str, config: MkDocsConfig) -> str:
    """Add the same elements to the not-found page, which the theme renders as a template.

    Parameters
    ----------
    output_content : str
        The rendered template.
    template_name : str
        The template's name; only ``404.html`` is a page.
    config : mkdocs.config.defaults.MkDocsConfig
        The loaded configuration; unused.

    Returns
    -------
    str
        The not-found page with both elements; any other template unchanged.

    Raises
    ------
    mkdocs.exceptions.PluginError
        The not-found page has no single head end.
    """
    return _styled(output_content) if template_name == "404.html" else output_content


def _styled(output: str) -> str:
    if output.count("</head>") != 1:
        raise PluginError("Rendered page without a single head end")
    return output.replace("</head>", MINING_RESERVATION + ACCESSIBILITY_STYLE + "</head>")


def _pages(entries: object) -> list[tuple[int, str, str]]:
    """Flatten a native navigation configuration into depth, title and source path."""
    found: list[tuple[int, str, str]] = []
    pending: list[tuple[int, object]] = [
        (0, item) for item in reversed(entries if isinstance(entries, list) else [])
    ]
    while pending:
        depth, item = pending.pop()
        if not isinstance(item, dict):
            continue
        for title, value in item.items():
            if isinstance(value, str):
                found.append((depth, str(title), value))
            else:
                found.append((depth, str(title), ""))
                pending.extend(
                    (depth + 1, child)
                    for child in reversed(value if isinstance(value, list) else [])
                )
    return found


def on_post_build(*, config: MkDocsConfig) -> None:
    """Write ``llms.txt``, a plain index of the built site for language-model readers.

    The file follows the llms.txt convention: the site name as the title, the
    site description as a quotation, then every navigation page as a Markdown
    link to its built route, nested as the navigation is. It is generated at
    every build from the same configuration, so it cannot drift from the site.

    Parameters
    ----------
    config : mkdocs.config.defaults.MkDocsConfig
        Loaded native configuration of the finished build.
    """
    lines = ["# " + config.site_name, ""]
    if config.site_description:
        lines += ["> " + config.site_description, ""]
    lines += ["## Documentation", ""]
    for depth, title, path in _pages(config.nav):
        indent = "  " * depth
        if path:
            route = (
                File(path, config.docs_dir, config.site_dir, config.use_directory_urls).url or "./"
            )
            lines.append(f"{indent}- [{title}]({route})")
        else:
            lines.append(f"{indent}- {title}")
    Path(config.site_dir, "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
