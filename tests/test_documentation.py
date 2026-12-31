# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — source and rendered documentation contract tests
"""Exercise genuine native artifacts, source changes, builds and public commands."""

from __future__ import annotations

import fcntl
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from check_documentation import (
    changelog_admitted,
    doi_declared,
    main,
    package_version,
    unsupported_claim,
    unsupported_link,
    validate_documentation,
)
from documentation_html import inspect_html
from documentation_policy import CONCEPT_DOI, DOI_LINKS, RELEASE_TAG_URL_PREFIX, SITE_PATH
from drawn_studies import RESTING
from project_environment import SETTING, environment_executable
from repository_policy import PUBLIC_PATHS

SOURCE = Path(__file__).resolve().parents[1]
SITE_LOCK = SOURCE / ".tool-cache/site.lock"


@contextmanager
def _site_lock(*, exclusive: bool) -> Iterator[None]:
    """Hold the source checkout's built site still while it is linked, or while it is rebuilt.

    Parallel test workers link files from the source site, and one test rebuilds that site in place.
    A shared lock for the readers and an exclusive one for the rebuild keep them apart.
    """
    SITE_LOCK.parent.mkdir(parents=True, exist_ok=True)
    with SITE_LOCK.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield


@pytest.fixture
def candidate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Supply actual source plus immutable native artifacts without duplicating binaries."""
    root = tmp_path / "checkout"
    root.mkdir()
    for path in [
        *SOURCE.glob("*.md"),
        SOURCE / "mkdocs.yml",
        SOURCE / "pyproject.toml",
        SOURCE / "CITATION.cff",
        SOURCE / ".zenodo.json",
        SOURCE / "Makefile",
        SOURCE / "LICENSE",
    ]:
        shutil.copyfile(path, root / path.name)
    for relative in sorted(
        name for name in PUBLIC_PATHS if name.startswith(("docs/", "src/", "tools/", "benchmarks/"))
    ):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / relative, target)
    with _site_lock(exclusive=False):
        for path in (SOURCE / ".tool-cache/site").rglob("*"):
            if path.is_file():
                target = root / path.relative_to(SOURCE)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.link(path, target)
    selected = SOURCE / environment_executable("python").parents[1]
    (root / ".venv").symlink_to(selected, target_is_directory=True)
    # A root-relative setting is read from each checkout root. Name the selected environment absolutely, so
    # that commands run in this checkout and in the source checkout both find it, whatever the setting was.
    monkeypatch.setenv(SETTING, str(selected))
    return root


def _write(path: Path, text: str | bytes) -> None:
    path.unlink()
    path.write_bytes(text.encode() if isinstance(text, str) else text)


def _codes(root: Path) -> tuple[int, set[str]]:
    actual = validate_documentation(root)
    assert actual.as_dict()["scope"] == "source_and_rendered_documentation"
    assert actual.as_dict()["builder_execution_attested"] is False
    return actual.exit_code, {x.code for x in actual.reasons}


def _invoke(root: Path, *args: str, python: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            str(python) if python is not None else sys.executable,
            "-m",
            "coverage",
            "run",
            "--parallel-mode",
            "--branch",
            "--source=tools",
            str(SOURCE / "tools/check_documentation.py"),
            "--root",
            str(root),
            *args,
        ],
        cwd=SOURCE,
        text=True,
        capture_output=True,
        timeout=300,
        check=False,
    )


def test_actual_api_cli_make_and_normal_docs_hook(candidate: Path) -> None:
    """Run genuine entry points and retain the read-only inspector/build distinction."""
    source = candidate / "README.md"
    original = source.read_bytes(), source.stat().st_mtime_ns
    assert _codes(candidate) == (0, set())
    first = _invoke(candidate, "--json")
    second = _invoke(candidate, "--json")
    assert first.returncode == second.returncode == 0
    assert first.stdout == second.stdout
    assert json.loads(first.stdout)["builder_execution_attested"] is False
    assert (source.read_bytes(), source.stat().st_mtime_ns) == original
    with _site_lock(exclusive=True):
        for cmd in [
            ["make", "docs"],
            [str(SOURCE / environment_executable("pre-commit")), "run", "docs", "--all-files"],
        ]:
            actual = subprocess.run(
                cmd, cwd=SOURCE, capture_output=True, text=True, timeout=300, check=False
            )
            assert actual.returncode == 0, actual.stdout + actual.stderr


@pytest.mark.parametrize(
    "symbol",
    [
        "check_repository_metadata.validate_repository_metadata",
        "check_repository_metadata.Report",
        "check_repository_metadata.Report.as_dict",
    ],
)
def test_missing_public_api_target_refuses_despite_valid_module_links(
    candidate: Path, symbol: str
) -> None:
    """Reject incomplete native API navigation even when every remaining link resolves."""
    path = candidate / ".tool-cache/site/validation-tooling/index.html"
    text = path.read_text()
    assert f'id="{symbol}"' in text
    changed = text.replace(f'id="{symbol}"', 'id="removed-public-target"').replace(
        f'href="#{symbol}"', 'href="#check_repository_metadata"'
    )
    _write(path, changed)
    code, reasons = _codes(candidate)
    assert code == 2
    assert "rendered_api_symbol_unavailable" in reasons
    actual = _invoke(candidate, "--json")
    assert actual.returncode == 2
    assert "rendered_api_symbol_unavailable" in actual.stdout


def test_changed_public_api_needs_a_fresh_native_documentation_build(candidate: Path) -> None:
    """Detect a real source API rename and accept its independently rendered new target."""
    path = candidate / "tools/check_repository_metadata.py"
    path.write_text(
        path.read_text().replace(
            "def validate_repository_metadata(", "def inspect_repository_metadata(", 1
        )
    )
    assert "rendered_api_symbol_unavailable" in _codes(candidate)[1]
    built = subprocess.run(
        ["make", "docs"],
        cwd=candidate,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert built.returncode == 0, built.stdout + built.stderr
    assert _codes(candidate) == (0, set())


@pytest.mark.parametrize("contents", [b"def invalid(\n", b"\xff"])
def test_invalid_documented_python_source_cannot_inherit_native_html(
    candidate: Path, contents: bytes
) -> None:
    """Refuse actual invalid source bytes while retaining the earlier valid native artifact."""
    (candidate / "tools/check_repository_metadata.py").write_bytes(contents)
    code, reasons = _codes(candidate)
    assert code == 2
    assert {"invalid_api_source", "invalid_document_utf8"} & reasons


def test_native_symbol_directive_does_not_replace_selected_module_policy(candidate: Path) -> None:
    """Keep the selected module scope even when the real renderer accepts a class target."""
    path = candidate / "docs/validation-tooling.md"
    path.write_text(path.read_text() + "\n::: check_repository_metadata.Report\n")
    built = subprocess.run(
        [str(SOURCE / environment_executable("mkdocs")), "build", "--strict", "--clean"],
        cwd=candidate,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert built.returncode == 0, built.stdout + built.stderr
    code, reasons = _codes(candidate)
    assert code == 2
    assert "api_reference_unavailable" in reasons


def test_real_renderer_failure_stops_make_before_final_inspection(candidate: Path) -> None:
    """Use a genuinely unresolved native API reference, not a fake failing executable."""
    path = candidate / "docs/validation-tooling.md"
    path.write_text(path.read_text() + "\n::: module_that_is_not_implemented\n")
    actual = subprocess.run(
        ["make", "docs"],
        cwd=candidate,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert actual.returncode != 0
    assert "module_that_is_not_implemented" in actual.stdout + actual.stderr
    assert "tools/check_documentation.py --root . --json" not in actual.stdout


def test_configuration_refusal_precedes_any_real_builder(candidate: Path) -> None:
    """Stop the native build chain before altered configuration could select another plugin."""
    path = candidate / "mkdocs.yml"
    path.write_text(path.read_text() + "\n")
    actual = subprocess.run(
        ["make", "docs"],
        cwd=candidate,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert actual.returncode != 0
    assert "documentation_configuration_not_selected" in actual.stdout
    assert "mkdocs build" not in actual.stdout


def test_existing_output_must_match_new_source_and_a_fresh_build_repairs_it(
    candidate: Path,
) -> None:
    """Reject stale native HTML, then exercise the real updated source-to-artifact path."""
    path = candidate / "docs/index.md"
    path.write_text(path.read_text() + "\n## Additional explanation\n\nCurrent source paragraph.\n")
    reference = candidate / "docs/validation-tooling.md"  # its page holds more than its source
    reference.write_text(reference.read_text() + "\nCurrent source paragraph.\n")
    issues = {(issue.path, issue.code) for issue in validate_documentation(candidate).reasons}
    assert issues == {
        ("docs/index.md", "rendered_headings_differ"),
        ("docs/index.md", "rendered_text_differs"),
        ("docs/validation-tooling.md", "rendered_text_differs"),
    }
    built = subprocess.run(
        ["make", "docs"],
        cwd=candidate,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert built.returncode == 0, built.stdout + built.stderr
    assert _codes(candidate) == (0, set())


@pytest.mark.parametrize(
    "reference,code",
    [
        ("missing.md", "local_link_unavailable"),
        ("README.md#absent-heading", "local_anchor_unavailable"),
        ("../outside.md", "local_link_outside_scope"),
        ("docs/internal/private.md", "private_document_link"),
        (".tool-cache/site/index.html", "private_document_link"),
        ("javascript:example", "unsupported_link_scheme"),
        ("http://[", "invalid_document_link"),
        ("https://", "invalid_document_link"),
        ("mailto:", "invalid_document_link"),
        ("%00", "invalid_document_link"),
    ],
)
def test_actual_source_links_refuse_invalid_targets(
    candidate: Path, reference: str, code: str
) -> None:
    """Inspect real Markdown/HTML links without following an external service."""
    path = candidate / "README.md"
    path.write_text(path.read_text() + '\n<a href="' + reference + '">example</a>\n')
    assert code in _codes(candidate)[1]


@pytest.mark.parametrize(
    ("reference", "code"),
    [
        ("/probantia-registry/package/", None),
        ("/probantia-registry/absent/", "local_link_unavailable"),
        ("/probantia-registry/%2e%2e/absent/", "local_link_outside_scope"),
        ("/package/", "local_link_outside_scope"),
        ("/probantia-registry", "local_link_outside_scope"),
    ],
)
def test_a_rendered_link_from_the_root_of_the_host_stays_in_the_site(
    candidate: Path, reference: str, code: str | None
) -> None:
    """Resolve a root-relative link of a rendered page from the site's path, never from the host's root."""
    page = candidate / ".tool-cache/site/404.html"
    text = page.read_text(encoding="utf-8")
    _write(page, text.replace("</body>", '<a href="' + reference + '">example</a></body>'))
    assert _codes(candidate)[1] == ({code} if code else set())


def test_the_site_path_is_the_one_the_renderer_uses() -> None:
    """The path the link check starts from is that of the configured address."""
    configured = re.findall(
        r"(?m)^site_url: https://anulum\.github\.io(/\S+)$",
        (SOURCE / "mkdocs.yml").read_text(encoding="utf-8"),
    )
    assert configured == [SITE_PATH]


@pytest.mark.parametrize(
    "reference",
    [
        "README.md#probantia-registry",
        "/README.md#probantia-registry",
        "https://example.invalid/not-queried",
        "http://example.invalid/not-queried",
        "//example.invalid/not-queried",
        "mailto:no-send@example.invalid",
    ],
)
def test_valid_local_or_external_link_syntax_is_not_external_availability(
    candidate: Path, reference: str
) -> None:
    """Accept syntax while performing no external URL request or mail operation."""
    path = candidate / "README.md"
    path.write_text(path.read_text() + '\n<a href="' + reference + '">example</a>\n')
    assert _codes(candidate) == (0, set())


@pytest.mark.parametrize(
    "body,code",
    [
        ("SPDX" + "-License-Identifier: AGPL-3.0-or-later", "private_or_provenance_text_visible"),
        ("<!-- user/terminal-example -->", "private_or_provenance_text_visible"),
        ("RWARCH-01", "private_or_provenance_text_visible"),
        ("10.99999/example", "unsupported_publication_claim"),
        ("probantia-registry append", "unsupported_publication_claim"),
        ("probantia-registry project", "unsupported_publication_claim"),
        ("PROBANTIA-REGISTRY WITHDRAW", "unsupported_publication_claim"),
        ("pip install probantia_registry", "unsupported_publication_claim"),
        (
            "https://github.com/anulum/probantia-registry/releases/tag/v9.9.9",
            "unsupported_publication_claim",
        ),
        (
            '<img src="https://img.shields.io/pypi/v/other-package">',
            "unsupported_publication_claim",
        ),
        ("pip install probantia-registry==9.9.9", "unsupported_publication_claim"),
        ("https://pypi.org/project/probantia-registry/", "unsupported_publication_claim"),
        (
            "[notes](https://github.com/anulum/probantia-registry/releases/tag/v0.1.0-rc1)",
            "unsupported_publication_claim",
        ),
        ("https://pypi.org/project/probantia_registry", "unsupported_publication_claim"),
        ("https://pypi.org/project/probantia-registry", "unsupported_publication_claim"),
        ("probantia-registry withdraw", "unsupported_publication_claim"),
        (
            '<img src="https://img.shields.io/badge/example-pass-green">',
            "unsupported_publication_claim",
        ),
        ("::: module_that_is_not_implemented", "api_reference_unavailable"),
        ("::: check_documentation", "api_reference_outside_renderer"),
    ],
)
def test_source_provenance_private_and_unimplemented_claims_refuse(
    candidate: Path, body: str, code: str
) -> None:
    """Refuse unsupported public statements without removing honest baseline nonclaims."""
    path = candidate / "README.md"
    path.write_text(path.read_text() + "\n\n" + body + "\n")
    assert code in _codes(candidate)[1]


SPONSOR_IMAGE = (
    "https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa"
    "?logo=githubsponsors&logoColor=white"
)
COFFEE_IMAGE = (
    "https://img.shields.io/badge/Buy%20Me%20a%20Coffee-anulum-ffdd00"
    "?logo=buymeacoffee&logoColor=black"
)
LICENCE_IMAGE = "https://img.shields.io/badge/License-AGPL_v3-blue.svg"
SUPPORT_BADGES = (
    "[![Sponsor](" + SPONSOR_IMAGE + ")](https://github.com/sponsors/anulum)",
    "[![Buy Me a Coffee](" + COFFEE_IMAGE + ")](https://buymeacoffee.com/anulum)",
    "[![License: AGPL v3](" + LICENCE_IMAGE + ")](LICENSE)",
)


@pytest.mark.parametrize("badge", SUPPORT_BADGES)
def test_exact_support_badges_are_accepted(candidate: Path, badge: str) -> None:
    """Accept the three static support badges with their targets."""
    path = candidate / "README.md"
    path.write_text(path.read_text() + "\n\n" + badge + "\n")
    assert _codes(candidate) == (0, set())


@pytest.mark.parametrize(
    "image",
    [
        LICENCE_IMAGE + "x",
        "https://img.shields.io/badge/License-MIT-blue.svg",
        SPONSOR_IMAGE + "&x=1",
        COFFEE_IMAGE.replace("anulum", "other"),
        "https://img.shields.io/badge/coverage-100%25-green",
    ],
)
def test_other_shields_images_stay_refused(candidate: Path, image: str) -> None:
    """Refuse every shields image other than the three exact support badges."""
    path = candidate / "README.md"
    badge = "[![badge](" + image + ")](https://example.invalid/)"
    path.write_text(path.read_text() + "\n\n" + badge + "\n")
    assert "unsupported_publication_claim" in _codes(candidate)[1]


def _checked_address(address: str) -> str:
    """Return the address the link check asks for a link, by the rule in its configuration."""
    (rule,) = tomllib.loads((SOURCE / "lychee.toml").read_text())["remap"]
    pattern, target = rule.split(" ")
    return re.sub(pattern, target.replace("$1", r"\1"), address)


def test_the_link_check_asks_for_the_public_record_of_each_named_identifier() -> None:
    """Every ORCID link of the contributors' page is checked at the interface made for programs."""
    links = re.findall(r"<(https://orcid\.org/([^>]+))>", (SOURCE / "CONTRIBUTORS.md").read_text())
    assert links
    for link, identifier in links:
        assert _checked_address(link) == f"https://pub.orcid.org/v3.0/{identifier}"


@pytest.mark.parametrize(
    "address",
    [
        "https://orcid.org/",
        "https://orcid.org/signin",
        "https://orcid.org/0000-0002-1825-009",
        "https://orcid.org/0000-0002-1825-0097/works",
        "https://example.org/https://orcid.org/0000-0002-1825-0097",
    ],
)
def test_the_link_check_asks_for_every_other_address_itself(address: str) -> None:
    """Only the address of a whole identifier has a public record to ask for."""
    assert _checked_address(address) == address


@pytest.mark.parametrize("change", ["missing_unreleased", "undated_release"])
def test_a_changelog_of_another_form_is_refused(candidate: Path, change: str) -> None:
    """Refuse a changelog without its open section, and one with a release that has no date."""
    path = candidate / "CHANGELOG.md"
    text = path.read_text()
    if change == "missing_unreleased":
        text = text.replace("## [Unreleased]", "## Changes")
    else:
        text += "\n## [0.0.1]\n"
    path.write_text(text)
    assert "release_not_selected" in _codes(candidate)[1]


def test_required_initial_nonclaim_cannot_silently_disappear(candidate: Path) -> None:
    """Refuse removal of the current explicit unsupported runtime boundary."""
    path = candidate / "README.md"
    path.write_text(
        path.read_text().replace("There is no project or withdraw command", "Changed boundary")
    )
    assert "initial_nonclaim_missing" in _codes(candidate)[1]


def _recorded_state() -> tuple[str, bool, bool]:
    """Return the package's name, whether it is published and whether a capability is recorded."""
    name = tomllib.loads((SOURCE / "pyproject.toml").read_text())["project"]["name"]
    published = f"https://pypi.org/project/{name}/" in (SOURCE / "README.md").read_text()
    record = json.loads((SOURCE / "repository-domain.json").read_text())
    return name, published, bool(record["capabilities"])


@pytest.mark.parametrize("document", ["SUPPORT.md", "GOVERNANCE.md"])
def test_a_release_is_denied_only_while_there_is_none(document: str) -> None:
    """A published package is named, and an unpublished one is not presented as released."""
    name, published, _ = _recorded_state()
    text = (SOURCE / document).read_text()
    assert ("no released" in text) is not published
    assert (f"The package `{name}` is published on PyPI" in text) is published


def test_the_described_surface_holds_the_package_and_the_recorded_capability() -> None:
    """The architecture, the start page and the roadmap describe what the records hold."""
    name, _, implemented = _recorded_state()
    architecture = (SOURCE / "ARCHITECTURE.md").read_text()
    assert f"- the package `{name}`" in architecture
    assert f"the package `{name}`" in (SOURCE / "docs/index.md").read_text()
    assert ("No domain component" in architecture) is not implemented
    tooling = (SOURCE / "docs/validation-tooling.md").read_text()
    assert ("empty capability/claim population" in tooling) is not implemented
    assert ("empty capabilities/claims" in tooling) is not implemented
    roadmap = (SOURCE / "ROADMAP.md").read_text()
    assert ("capabilities and claims:** empty" in roadmap) is not implemented
    released = re.search(r"(?m)^## \[\d", (SOURCE / "CHANGELOG.md").read_text()) is not None
    assert ("public activation" in roadmap) is not released


def test_additional_root_markdown_is_inspected(candidate: Path) -> None:
    """Inspect newly introduced root pages rather than only the original required names."""
    (candidate / "NEW-NOTE.md").write_text("# Note\n\nuser/terminal-example\n")
    assert "private_or_provenance_text_visible" in _codes(candidate)[1]


def test_private_source_is_excluded_but_never_linkable_or_publishable(candidate: Path) -> None:
    """Keep ignored internal material outside the source cohort and reject a rendered copy."""
    private = candidate / "docs/internal/note.md"
    private.parent.mkdir()
    private.write_text("user/terminal-example\n")
    assert _codes(candidate) == (0, set())
    leaked = candidate / ".tool-cache/site/internal/note.txt"
    leaked.parent.mkdir()
    leaked.write_text("not a public page")
    assert "private_rendered_path" in _codes(candidate)[1]


@pytest.mark.parametrize(
    "mutation,code",
    [
        ("utf8", "invalid_document_utf8"),
        ("oversized", "document_limit_exceeded"),
        ("directory", "document_not_regular"),
        ("empty", "document_content_empty"),
    ],
)
def test_actual_source_decoding_type_and_size_admission(
    candidate: Path, mutation: str, code: str
) -> None:
    """Refuse malformed source documents through actual files."""
    path = candidate / "SUPPORT.md"
    path.unlink()
    if mutation == "utf8":
        path.write_bytes(b"\xff")
    elif mutation == "oversized":
        path.write_bytes(b"x" * 2_097_153)
    elif mutation == "directory":
        path.mkdir()
    else:
        path.write_text("<!-- empty -->")
    assert code in _codes(candidate)[1]


def test_missing_source_directory_and_missing_native_page_remain_unavailable(
    candidate: Path,
) -> None:
    """Retain actual missing-input outcomes instead of claiming a complete inspected build."""
    shutil.rmtree(candidate / "docs")
    assert _codes(candidate)[0] == 3
    (candidate / ".tool-cache/site/index.html").unlink()
    assert "rendered_html_unavailable" not in _codes(candidate)[1]


@pytest.mark.parametrize("where", ["source", "rendered"])
def test_linked_document_directories_refuse(candidate: Path, where: str) -> None:
    """Reject linked source and native artifact directories before traversing them."""
    path = candidate / ("docs" if where == "source" else ".tool-cache/site")
    retained = path.with_name(path.name + "-retained")
    path.rename(retained)
    path.symlink_to(retained, target_is_directory=True)
    refused = {
        issue.path
        for issue in validate_documentation(candidate).reasons
        if issue.code == "documentation_link_refused"
    }
    assert path.relative_to(candidate).as_posix() in refused


def test_link_target_and_linked_api_source_refuse(candidate: Path) -> None:
    """Keep local assets and native API sources inside the maintained regular-file tree."""
    path = candidate / "linked.txt"  # no page, so only the link to it can be refused
    path.symlink_to(SOURCE / "README.md")
    readme = candidate / "README.md"
    readme.write_text(readme.read_text() + "\n[linked](linked.txt)\n")
    assert "documentation_link_refused" in _codes(candidate)[1]
    api = candidate / "tools/check_dependency_alignment.py"
    api.unlink()
    api.symlink_to(SOURCE / "tools/check_dependency_alignment.py")
    assert "api_reference_unavailable" in _codes(candidate)[1]


@pytest.mark.parametrize(
    "mutation,code",
    [
        ("missing_page", "rendered_page_unavailable"),
        ("missing_api", "rendered_api_unavailable"),
        ("invalid_utf8", "invalid_document_utf8"),
        ("private_text", "private_or_provenance_text_visible"),
        ("fake_doi", "unsupported_publication_claim"),
    ],
)
def test_actual_native_output_is_inspected(candidate: Path, mutation: str, code: str) -> None:
    """Change disposable genuine rendered artifacts while preserving the source originals."""
    path = candidate / ".tool-cache/site/validation-tooling/index.html"
    text = path.read_text()
    if mutation == "missing_page":
        path.unlink()
    elif mutation == "missing_api":
        _write(path, text.replace('id="check_dependency_alignment"', 'id="changed-api"'))
    elif mutation == "invalid_utf8":
        _write(path, b"\xff")
    elif mutation == "private_text":
        _write(path, text + "<p>user/terminal-example</p>")
    else:
        _write(path, text + "<p>10.99999/example</p>")
    assert code in _codes(candidate)[1]


def test_all_absent_native_html_cannot_pass(candidate: Path) -> None:
    """Require actual native HTML, not just an existing output directory."""
    for path in (candidate / ".tool-cache/site").rglob("*.html"):
        path.unlink()
    assert _codes(candidate)[0] == 3
    assert "rendered_html_unavailable" in _codes(candidate)[1]


@pytest.mark.parametrize("where,number", [("docs", 513), (".tool-cache/site", 1025), (".", 513)])
def test_source_root_and_native_output_tree_walks_are_bounded(
    candidate: Path, where: str, number: int
) -> None:
    """Refuse excessive actual directory entries rather than silently truncating a passing cohort."""
    for index in range(number):
        (candidate / where / f"entry-limit-{index}.txt").touch()
    assert "document_tree_limit" in _codes(candidate)[1]


def test_plain_text_invalid_arguments_help_and_unavailable_report_streams(candidate: Path) -> None:
    """Preserve authored diagnostics and real output failures for public command operations."""
    output = io.StringIO()
    assert main(["--root", str(candidate)], stdout=output) == 0
    assert output.getvalue().startswith("documentation: pass")
    for args in [["--root"], ["--json=received"], ["--unknown"]]:
        target = io.StringIO()
        assert main(["--json", *args], stdout=target) == 4
        assert json.loads(target.getvalue())["status"] == "invalid"
    output.close()
    assert main(["--root", str(candidate)], stdout=output) == 3
    assert main(["--unknown"], stdout=output) == 4
    with (candidate / "README.md").open("r") as readonly:
        assert main(["--root", str(candidate)], stdout=readonly) == 3
    help_result = _invoke(candidate, "--help")
    assert help_result.returncode == 0 and "--configuration-only" in help_result.stdout


def test_configuration_only_cli_is_not_a_full_inspection(candidate: Path) -> None:
    """Keep explicit pre-build success separate from absent rendered output."""
    shutil.rmtree(candidate / ".tool-cache/site")
    actual = _invoke(candidate, "--configuration-only", "--json")
    assert actual.returncode == 0
    assert json.loads(actual.stdout)["scope"] == "selected_documentation_configuration"
    assert _invoke(candidate, "--json").returncode == 3


@pytest.mark.parametrize("value", ["\0", "\ud800"])
def test_invalid_root_arguments_refuse_without_interpreter_errors(value: str) -> None:
    """Exercise fixed diagnostics through both public API and CLI argument parsing."""
    assert _codes(Path(value)) == (4, {"invalid_root"})
    output = io.StringIO()
    assert main(["--root", value, "--json"], stdout=output) == 4


def test_actual_missing_markdown_library_is_unavailable(candidate: Path, tmp_path: Path) -> None:
    """Use a real isolated interpreter with coverage installed and no Markdown package."""
    environment = tmp_path / "without-docs-library"
    uv = str(SOURCE / environment_executable("uv"))
    for command in [
        [uv, "venv", "--python", sys.executable, str(environment)],
        [
            uv,
            "pip",
            "sync",
            "--offline",
            "--require-hashes",
            "--python",
            str(environment / "bin/python"),
            str(SOURCE / "requirements-rejection.txt"),
        ],
    ]:
        actual = subprocess.run(command, capture_output=True, text=True, timeout=300, check=False)
        assert actual.returncode == 0, actual.stdout + actual.stderr
    result = _invoke(candidate, "--json", python=environment / "bin/python")
    assert result.returncode == 3
    assert "renderer_library_unavailable" in result.stdout
    shutil.rmtree(environment)


@pytest.mark.parametrize("where", ["source", "rendered"])
def test_total_document_bytes_are_bounded(candidate: Path, where: str) -> None:
    """Refuse excessive real source or artifact bytes before retaining an unbounded cohort."""
    content = "# Heading\n\n<!--" + "x" * 2_000_000 + "-->"
    root = candidate if where == "source" else candidate / ".tool-cache/site"
    suffix = ".md" if where == "source" else ".html"
    for number in range(9):
        (root / ("cohort-limit-" + str(number) + suffix)).write_text(content)
    assert "document_cohort_limit" in _codes(candidate)[1]


def test_linked_entry_inside_document_tree_is_refused(candidate: Path) -> None:
    """Refuse a real linked asset entry before reading or publishing its target."""
    path = candidate / "docs/assets/linked.png"
    path.symlink_to(SOURCE / "docs/assets/anulum_logo.png")
    assert "documentation_link_refused" in _codes(candidate)[1]


def test_unlistable_owned_root_is_not_a_complete_source_inspection(candidate: Path) -> None:
    """Retain directory-read failure even when named configuration files remain readable."""
    mode = candidate.stat().st_mode & 0o777
    candidate.chmod(0o111)
    try:
        code, reasons = _codes(candidate)
        assert code == 3
        assert "document_directory_unavailable" in reasons
    finally:
        candidate.chmod(mode)


def test_missing_actual_documented_api_cannot_inherit_existing_html(candidate: Path) -> None:
    """Refuse a source API that disappeared while its earlier native page still exists."""
    (candidate / "tools/check_dependency_alignment.py").unlink()
    assert "api_reference_unavailable" in _codes(candidate)[1]


@pytest.mark.parametrize("name", ["CONTRIBUTING", "GOVERNANCE", "SUPPORT", "SECURITY"])
def test_missing_rendered_root_policy_cannot_pass_source_inspection(
    candidate: Path, name: str
) -> None:
    """Require actual policy pages rather than accepting root Markdown alone."""
    (candidate / ".tool-cache/site" / name / "index.html").unlink()
    code, reasons = _codes(candidate)
    assert code == 3
    assert "rendered_page_unavailable" in reasons


def test_changed_root_policy_requires_a_fresh_native_build(candidate: Path) -> None:
    """Reject stale policy HTML and recover through the ordinary build chain."""
    path = candidate / "GOVERNANCE.md"
    text = path.read_text()
    path.write_text(text[: text.rindex("\n", 0, len(text) - 1)] + "\n")
    assert _codes(candidate) == (2, {"rendered_text_differs"}), (
        "a removed line is still on the page"
    )
    path.write_text(text + "\n## Review ownership\n\nRetain source responsibility.\n")
    assert {"rendered_headings_differ", "rendered_text_differs"} <= _codes(candidate)[1]
    built = subprocess.run(
        ["make", "docs"], cwd=candidate, capture_output=True, text=True, timeout=300, check=False
    )
    assert built.returncode == 0, built.stdout + built.stderr
    assert _codes(candidate) == (0, set())


@pytest.mark.parametrize(
    ("text", "version", "lifecycle", "admitted"),
    [
        ("## [Unreleased]\n", "0.1.0", "public_repository", True),
        ("## [Unreleased]\n\n## [0.1.0] - 2026-12-05\n", "0.1.0", "release_or_deployment", True),
        (
            "## [Unreleased]\n\n## [0.1.0] - 2026-12-05\n",
            "0.2.0.dev0",
            "release_or_deployment",
            True,
        ),
        ("## [Unreleased]\n\n## [0.1.0] - 2026-12-05\n", "0.1.0", "public_repository", False),
        ("## [0.1.0] - 2026-12-05\n", "0.1.0", "release_or_deployment", False),
        ("No release headings.\n", "0.1.0", "release_or_deployment", False),
        ("## [Unreleased]\n## [0.2.0] - 2026-12-06\n", "0.1.0", "release_or_deployment", False),
        (
            "## [Unreleased]\n## [0.1.0] - 2026-12-05\n## [0.2.0] - 2026-12-01\n",
            "0.2.0",
            "release_or_deployment",
            False,
        ),
        ("## [Unreleased]\n## [0.1.0]\n", "0.1.0", "release_or_deployment", False),
        (
            "## [Unreleased]\n## 9.9.9 - 2099-01-01\n## [0.1.0] - 2026-12-05\n",
            "0.1.0",
            "release_or_deployment",
            False,
        ),
        ("## [Unreleased]\n## [v0.1.0] - 2026-12-05\n", "0.1.0", "release_or_deployment", False),
        ("## [Unreleased]\n## [0.1.0] - 2026-12-05\n", "", "release_or_deployment", False),
        ("## [Unreleased]\n## [0.1.0] - 2026-02-30\n", "0.1.0", "release_or_deployment", False),
        ("## [Unreleased]\n## [0.1.0] - 2026-99-99\n", "0.1.0", "release_or_deployment", False),
        ("## [Unreleased]\n\n```sh\n## build\n```\n", "0.1.0", "public_repository", True),
        ("## [Unreleased]\n\n```sh\n```\n## build\n", "0.1.0", "public_repository", False),
        ("## [Unreleased]\n   ## build\n", "0.1.0", "public_repository", False),
        ("## [Unreleased]\n##\n", "0.1.0", "public_repository", False),
        ("##[Unreleased]\n", "0.1.0", "public_repository", False),
    ],
)
def test_changelog_release_sections_follow_the_lifecycle(
    text: str, version: str, lifecycle: str, admitted: bool
) -> None:
    """Admit released sections only after the release transition, newest first, none ahead."""
    assert changelog_admitted(text, version, lifecycle) is admitted


def test_package_version_is_read_or_empty(tmp_path: Path) -> None:
    """Read the declared version, and report an absent or unreadable one as empty."""
    assert package_version(tmp_path) == ""
    (tmp_path / "pyproject.toml").write_text("not = [toml")
    assert package_version(tmp_path) == ""
    (tmp_path / "pyproject.toml").write_text('project = "text"\n')
    assert package_version(tmp_path) == ""
    (tmp_path / "pyproject.toml").write_bytes(b"\xff")
    assert package_version(tmp_path) == ""
    (tmp_path / "pyproject.toml").write_text("deep = " + "[" * 100_000)
    assert package_version(tmp_path) == ""
    (tmp_path / "pyproject.toml").write_text("[project]\nversion = 1\n")
    assert package_version(tmp_path) == ""
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.1.0"\n')
    assert package_version(tmp_path) == "0.1.0"


RELEASE_LINKS_ADMITTED = (
    "https://img.shields.io/pypi/v/probantia-registry",
    "https://pypi.org/project/probantia-registry/",
    "https://github.com/anulum/probantia-registry/releases/tag/v0.1.0",
)
RELEASE_COMMANDS_ADMITTED = (
    "pip install probantia-registry",
    "uv pip install probantia-registry",
)


@pytest.mark.parametrize("value", RELEASE_LINKS_ADMITTED)
def test_release_links_are_admitted_only_as_links_after_the_release_transition(value: str) -> None:
    """Admit the exact release links of the declared version only as links in the release lifecycle."""
    assert not unsupported_link(value, "release_or_deployment", "0.1.0")
    assert unsupported_link(value, "public_repository", "0.1.0")
    assert unsupported_link(value, "release_or_deployment", "")
    assert unsupported_claim(value, "release_or_deployment", "0.1.0")


@pytest.mark.parametrize("text", RELEASE_COMMANDS_ADMITTED)
def test_install_commands_are_admitted_only_after_the_release_transition(text: str) -> None:
    """Admit the whole install commands in visible text only in the release lifecycle."""
    assert not unsupported_claim(text, "release_or_deployment", "0.1.0")
    assert unsupported_claim(text, "public_repository", "0.1.0")
    assert unsupported_claim(text, "release_or_deployment", "")


RELEASE_LINK_BYPASSES = (
    "https://github.com/anulum/probantia-registry/releases/tag/v0.1.0-rc1",
    "https://github.com/anulum/probantia-registry/releases/tag/v0.1.0.post1",
    "https://github.com/anulum/probantia-registry/releases/tag/v0.1.01",
    "https://github.com/anulum/probantia-registry/releases/tag/v0.1.0+local",
    "https://github.com/other-org/other-repo/releases/tag/v0.1.0",
    "https://img.shields.io/pypi/v/probantia-registry-other",
    "https://img.shields.io/pypi/v/probantia-registry/9.9.9",
    "https://pypi.org/project/probantia-registry/9.9.9/",
    "https://pypi.org/project/probantia-registry/?x=1",
    "https://pypi.org/project/probantia-registry/#history",
    "https://pypi.org/project/probantia-registry/)/9.9.9",
    "https://pypi.org/project/probantia-registry",
    "http://pypi.org/project/probantia-registry/",
    " https://pypi.org/project/probantia-registry/",
    "git+https://pypi.org/project/probantia-registry/",
    "https://evil.example/pypi.org/project/probantia-registry/",
    "https://evil.example/img.shields.io/pypi/v/probantia-registry",
)


@pytest.mark.parametrize("value", RELEASE_LINK_BYPASSES)
def test_a_near_release_link_is_refused_after_the_release_transition(value: str) -> None:
    """Refuse a link that is not exactly a release link: another name, version, path, query or host."""
    assert unsupported_link(value, "release_or_deployment", "0.1.0")


RELEASE_COMMAND_BYPASSES = (
    "pip install probantia-registry-other",
    "pip install probantia-registry.post1",
    "pip install probantia-registry/",
    "pip install probantia-registry*",
    "pip install probantia-registry==9.9.9",
    "pip install probantia-registry ==9.9.9",
    "pip install probantia-registry>=9.9.9",
    "pip install probantia-registry>9",
    "pip install probantia-registry<9",
    "pip install probantia-registry~=9.9",
    "pip install probantia-registry!=0.1.0",
    "pip install probantia-registry (>=9.9)",
    "pip install probantia-registry[extra]",
    "pip install probantia-registry @ git+https://evil.example/x",
    "xpip install probantia-registry",
    'pip install "probantia-registry==9.9.9"',
    "pip install 'probantia-registry[extra]'",
    "pip install --pre probantia-registry",
    "pip install probantia-registry --index-url https://evil.example/simple",
    "pip install probantia-registry -i https://evil.example/simple",
    "pip install --index-url https://evil.example/simple probantia-registry",
    "pipx install probantia-registry",
    "uv tool install probantia-registry",
    "uv add probantia-registry",
    "PIP INSTALL probantia-registry",
    "pip install probantia-registry \\\n    --pre",
    'pip install probantia-registry "--pre"',
    "pip install --pre \\\n    probantia-registry",
    "pip --no-cache-dir install probantia-registry",
    "pip3.14 install --upgrade probantia-registry",
    "pip install git+https://github.com/anulum/probantia-registry",
    "pipx run probantia-registry",
    "uv tool run probantia-registry",
    "conda install -c conda-forge probantia-registry",
    "poetry add probantia-registry",
    "pdm add probantia-registry",
)


@pytest.mark.parametrize("text", RELEASE_COMMAND_BYPASSES)
def test_a_near_install_command_is_refused_after_the_release_transition(text: str) -> None:
    """Refuse a command with another installer, version, extra or source, or with an option."""
    assert unsupported_claim(text, "release_or_deployment", "0.1.0")


def test_install_commands_are_admitted_inside_prose() -> None:
    """Admit whole commands followed by punctuation, a closing bracket or the next sentence."""
    prose = (
        "Run pip install probantia-registry. Or (uv pip install probantia-registry), then "
        "pip install probantia-registry probantia-registry describe --help"
    )
    assert not unsupported_claim(prose, "release_or_deployment", "0.1.0")


@pytest.mark.parametrize(
    "page",
    [
        "<pre>python -m pip install .\nprobantia-registry --help</pre>",
        "<pre>pip install --require-hashes -r requirements-dev.txt\nprobantia-registry --help</pre>",
        "<pre><b>pip</b> install -r <i>requirements-dev.txt</i>\n<b>cd</b> probantia-registry</pre>",
        "<pre><b>uv tool install</b> <i>ruff</i><b>\n</b><b>probantia-registry</b> --help</pre>",
        "<p>Run <code>pipx install pre-commit</code>.\nThe probantia-registry package has hooks.</p>",
    ],
)
def test_commands_that_install_something_else_are_no_claim(page: str) -> None:
    """Admit a page whose install command ends before the name of this package comes."""
    assert not unsupported_claim(inspect_html(page).command_text, "public_repository", "0.1.0")


def test_an_install_command_is_found_across_the_marks_of_a_code_block() -> None:
    """Refuse the command although the page sets each word apart and breaks the line."""
    page = "<pre><b>pip</b><i> </i>install<i> </i><b>\\</b>\n  <b>--pre</b><i> </i>probantia-registry</pre>"
    assert unsupported_claim(inspect_html(page).command_text, "public_repository", "0.1.0")


def test_a_release_tag_of_another_version_is_refused() -> None:
    """Refuse a release tag that is not the declared version, even after the release transition."""
    other = "https://github.com/anulum/probantia-registry/releases/tag/v0.2.0"
    assert unsupported_link(other, "release_or_deployment", "0.1.0")
    assert not unsupported_link(other, "release_or_deployment", "0.2.0")


DOI_BADGE = "[![DOI](" + DOI_LINKS[0] + ")](" + DOI_LINKS[1] + ")"


def test_the_citation_and_readme_carry_the_declared_concept_doi(candidate: Path) -> None:
    """Accept the concept DOI badge and its link while the citation declares that DOI."""
    assert doi_declared(SOURCE) is True
    assert DOI_BADGE in (candidate / "README.md").read_text()
    assert _codes(candidate) == (0, set())


@pytest.mark.parametrize(
    "body",
    [
        "[![DOI](" + DOI_LINKS[0] + ")](https://doi.org/10.5281/zenodo.1)",
        "[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.1.svg)](" + DOI_LINKS[1] + ")",
        "[![DOI](" + DOI_LINKS[0] + "?style=flat)](" + DOI_LINKS[1] + ")",
        "[![DOI](" + DOI_LINKS[0] + ")](" + DOI_LINKS[1] + "/)",
        "[![DOI](" + DOI_LINKS[0] + ")](" + DOI_LINKS[1] + "1)",
        "[![DOI](" + DOI_LINKS[0] + ")](" + DOI_LINKS[1].replace("https:", "http:") + ")",
        "[![DOI](" + DOI_LINKS[0].replace("DOI", "doi") + ")](" + DOI_LINKS[1] + ")",
        "[DOI](" + DOI_LINKS[1] + "#latest)",
        "Cite " + CONCEPT_DOI + ".",
        DOI_LINKS[1],
    ],
)
def test_every_other_doi_form_stays_refused(candidate: Path, body: str) -> None:
    """Refuse another DOI, any near form of the two admitted links and the DOI in visible text."""
    path = candidate / "README.md"
    path.write_text(path.read_text() + "\n\n" + body + "\n")
    assert "unsupported_publication_claim" in _codes(candidate)[1]


def test_the_doi_links_are_admitted_only_while_declared(tmp_path: Path) -> None:
    """Admit the two DOI links only while the citation declares exactly the concept DOI."""
    assert doi_declared(tmp_path) is False
    (tmp_path / "CITATION.cff").write_bytes(b"\xff")
    assert doi_declared(tmp_path) is False
    (tmp_path / "CITATION.cff").write_text("doi: " + CONCEPT_DOI + "\ndoi: " + CONCEPT_DOI + "\n")
    assert doi_declared(tmp_path) is False
    (tmp_path / "CITATION.cff").write_text("doi: 10.5281/zenodo.1\n")
    assert doi_declared(tmp_path) is False
    (tmp_path / "CITATION.cff").write_text("cff-version: 1.2.0\ndoi: " + CONCEPT_DOI + "\n")
    assert doi_declared(tmp_path) is True
    released = ("release_or_deployment", "0.1.1")
    admitted = [unsupported_link(link, *released, declared=True) for link in DOI_LINKS]
    assert admitted == [False, False]
    assert [unsupported_link(link, *released) for link in DOI_LINKS] == [True, True]
    assert unsupported_link("https://doi.org/10.5281/zenodo.1", *released, declared=True) is True
    assert unsupported_link(DOI_LINKS[1], "public_repository", "", declared=True) is False


@pytest.mark.parametrize(
    "link",
    [DOI_BADGE, "[Release notes](" + RELEASE_TAG_URL_PREFIX + "v" + package_version(SOURCE) + ")"],
)
def test_admitted_links_pass_on_a_rendered_documentation_page(candidate: Path, link: str) -> None:
    """Admit the declared DOI badge and the release tag on a documentation page and in its rendered HTML."""
    path = candidate / "docs/index.md"
    path.write_text(path.read_text() + "\n" + link + "\n")
    built = subprocess.run(
        ["make", "docs"],
        cwd=candidate,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert built.returncode == 0, built.stdout + built.stderr
    assert _codes(candidate) == (0, set())


def test_the_questions_page_names_the_end_that_rests_on_the_other() -> None:
    """Compare the table of the page with the one by which the tests judge every drawn store."""
    page = (SOURCE / "docs/api/questions.md").read_text(encoding="utf-8")
    rows = ([cell.strip() for cell in row.strip("|").split("|")] for row in page.splitlines())
    table = {
        row[0]: tuple(row[1].replace("`", "").split(", "))
        for row in rows
        if len(row) == 2 and row[0].startswith("The ") and row[1].startswith("`")
    }
    assert table == RESTING
