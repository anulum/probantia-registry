# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — software metadata contracts
"""Exercise the CodeMeta selection on the actual inputs and on each refused input."""

from __future__ import annotations

import io
import json
import os
import resource
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from check_repository_metadata import EVIDENCE_MATURITY, PUBLIC_REMOTE
from codemeta import (
    CONTEXT,
    DEVELOPMENT_STATUS,
    CodemetaRefusal,
    encode,
    main,
    select_codemeta,
    write_codemeta,
)
from declared_dependencies import DECLARED

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ("pyproject.toml", "CITATION.cff", "repository-domain.json", "codemeta.json")


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Copy the actual inputs and the committed document to an owned checkout."""
    root = tmp_path / "checkout"
    root.mkdir()
    for name in INPUTS:
        shutil.copyfile(ROOT / name, root / name)
    return root


def _select(root: Path, maturity: str = EVIDENCE_MATURITY) -> dict[str, object]:
    return select_codemeta(
        (root / "pyproject.toml").read_bytes(),
        (root / "CITATION.cff").read_bytes(),
        maturity,
        PUBLIC_REMOTE,
    )


def _refusal(root: Path, maturity: str = EVIDENCE_MATURITY) -> tuple[str, str]:
    with pytest.raises(CodemetaRefusal) as refused:
        _select(root, maturity)
    return refused.value.path, refused.value.code


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_the_committed_document_is_the_selection(checkout: Path) -> None:
    """Hold the committed codemeta.json equal to the selection from its inputs."""
    document = _select(checkout)
    assert encode(document) == (ROOT / "codemeta.json").read_bytes()
    assert document["@context"] == CONTEXT
    assert document["developmentStatus"] == DEVELOPMENT_STATUS[EVIDENCE_MATURITY]
    assert document["codeRepository"] == PUBLIC_REMOTE
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    requirements = document["softwareRequirements"]
    assert isinstance(requirements, list)
    stated = [one["name"] + one["version"] for one in requirements]
    assert stated == project["dependencies"]


def test_write_reproduces_the_committed_bytes(checkout: Path) -> None:
    """Write the same bytes again from the inputs, and nothing else, also over a longer document."""
    committed = (checkout / "codemeta.json").read_bytes()
    (checkout / "codemeta.json").unlink()
    write_codemeta(checkout)
    assert (checkout / "codemeta.json").read_bytes() == committed
    (checkout / "codemeta.json").write_bytes(committed + b"{}\n")
    write_codemeta(checkout)
    assert (checkout / "codemeta.json").read_bytes() == committed
    assert sorted(path.name for path in checkout.iterdir()) == sorted(INPUTS)


def test_the_canonical_form_keeps_text_and_sorts_keys() -> None:
    """Encode with sorted keys, two-space indentation, UTF-8 text and a final newline."""
    assert encode({"b": "Š", "a": []}) == '{\n  "a": [],\n  "b": "Š"\n}\n'.encode()


@pytest.mark.parametrize(
    ("old", "new", "code"),
    [
        ("[project]", "[project", "project_metadata_not_selected"),
        ('description = "', 'description = "" #', "project_metadata_not_selected"),
        ('license = "AGPL-3.0-or-later"', 'license = "AGPL 3"', "project_metadata_not_selected"),
        ('license = "AGPL-3.0-or-later"', "license = 3", "project_metadata_not_selected"),
        (DECLARED, 'dependencies = ["x"]', "runtime_dependencies_not_described"),
        (
            DECLARED,
            f'{DECLARED}\noptional-dependencies = {{fast = ["x"]}}',
            "runtime_dependencies_not_described",
        ),
        ("[project.urls]", "[project.links]", "project_links_not_selected"),
        ("Issues = ", "Tracker = ", "project_links_not_selected"),
        ('Issues = "https://', 'Issues = "http://', "project_links_not_selected"),
        ("Issues = ", "Issues = 3 #", "project_links_not_selected"),
    ],
)
def test_project_metadata_refusals(checkout: Path, old: str, new: str, code: str) -> None:
    """Refuse project metadata the document cannot state from a committed input."""
    _edit(checkout / "pyproject.toml", old, new)
    assert _refusal(checkout) == ("pyproject.toml", code)


def test_a_runtime_dependency_is_stated_with_its_range(checkout: Path) -> None:
    """State the packages that this one needs at run time, by name and with the accepted versions."""
    _edit(
        checkout / "pyproject.toml",
        DECLARED,
        'dependencies = ["example-needed>=1.2,<2", "another==3"]',
    )
    assert _select(checkout)["softwareRequirements"] == [
        {
            "@type": "SoftwareApplication",
            "identifier": f"https://pypi.org/project/{name}/",
            "name": name,
            "version": versions,
        }
        for name, versions in (("another", "==3"), ("example-needed", ">=1.2,<2"))
    ]


def test_declared_keywords_are_carried_and_absent_keywords_omitted(checkout: Path) -> None:
    """Carry pyproject keywords as CodeMeta keywords, and state none that are not declared."""
    assert "keywords" not in _select(checkout)
    _edit(checkout / "pyproject.toml", DECLARED, f'{DECLARED}\nkeywords = ["a", "b"]')
    assert _select(checkout)["keywords"] == ["a", "b"]


@pytest.mark.parametrize("keywords", ['"a"', '["a", ""]', '["a", 3]'])
def test_malformed_keywords_are_refused(checkout: Path, keywords: str) -> None:
    """Refuse keywords that are not a list of non-empty strings."""
    _edit(
        checkout / "pyproject.toml",
        DECLARED,
        f"{DECLARED}\nkeywords = {keywords}",
    )
    assert _refusal(checkout) == ("pyproject.toml", "project_keywords_not_selected")


@pytest.mark.parametrize(
    "content", [b"\xff", b"[tool.other]\n", b'project = "text"\n', b"deep = " + b"[" * 100_000]
)
def test_project_metadata_must_be_a_utf8_project_table(checkout: Path, content: bytes) -> None:
    """Refuse a project file that is not UTF-8 or has no project table."""
    (checkout / "pyproject.toml").write_bytes(content)
    assert _refusal(checkout) == ("pyproject.toml", "project_metadata_not_selected")


@pytest.mark.parametrize(
    ("old", "new", "code"),
    [
        ("\ntitle: ", "\ntitles: ", "citation_field_not_selected"),
        ("\ndoi: ", "\ndoi: 10.1234/x\ndoi: ", "citation_field_not_selected"),
        (
            "\ndate-released: '",
            "\ndate-released: '2026-02-30'\nreleased: '",
            "citation_date_invalid",
        ),
        ("  - family-names: ", "  - family: ", "citation_authors_not_selected"),
        ("\nlicense: ", "\n  - name: other\nlicense: ", "citation_authors_not_selected"),
        ("\nversion: ", "\nversion: 9", "citation_version_mismatch"),
    ],
)
def test_citation_refusals(checkout: Path, old: str, new: str, code: str) -> None:
    """Refuse citation fields that are absent, repeated, invalid or inconsistent."""
    _edit(checkout / "CITATION.cff", old, new)
    assert _refusal(checkout) == ("CITATION.cff", code)


def test_citation_must_be_utf8(checkout: Path) -> None:
    """Refuse a citation file that is not UTF-8."""
    (checkout / "CITATION.cff").write_bytes(b"\xff")
    assert _refusal(checkout) == ("CITATION.cff", "citation_not_utf8")


def test_a_maturity_without_a_status_is_refused(checkout: Path) -> None:
    """Claim no development status the evidence maturity does not support."""
    assert _refusal(checkout, "qualified") == (
        "repository-domain.json",
        "development_status_not_selected",
    )


def test_the_repository_link_must_be_the_public_remote(checkout: Path) -> None:
    """Refuse a repository link that differs from the public remote."""
    _edit(
        checkout / "pyproject.toml", f'Repository = "{PUBLIC_REMOTE}"', 'Repository = "https://x"'
    )
    assert _refusal(checkout) == ("pyproject.toml", "repository_link_not_public_remote")


def _write_refusal(root: Path) -> tuple[str, str, int]:
    with pytest.raises(CodemetaRefusal) as refused:
        write_codemeta(root)
    return refused.value.path, refused.value.code, refused.value.exit_code


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"{", "descriptor_not_json"),
        (b"\xff", "descriptor_not_json"),
        (b'{"public_remote": "a", "public_remote": "a"}', "descriptor_not_json"),
        (b'{"evidence_maturity": NaN}', "descriptor_not_json"),
        (b"[]", "descriptor_fields_missing"),
        (b'{"evidence_maturity": "architecture_only"}', "descriptor_fields_missing"),
    ],
)
def test_descriptor_refusals(checkout: Path, content: bytes, code: str) -> None:
    """Read the descriptor strictly and require its two fields."""
    (checkout / "repository-domain.json").write_bytes(content)
    assert _write_refusal(checkout) == ("repository-domain.json", code, 2)


def test_inputs_are_regular_bounded_files_never_links(checkout: Path, tmp_path: Path) -> None:
    """Refuse a linked, non-regular or oversized input and report a missing one as unavailable."""
    citation = checkout / "CITATION.cff"
    original = citation.read_bytes()
    citation.unlink()
    assert _write_refusal(checkout) == ("CITATION.cff", "input_unavailable", 3)
    citation.mkdir()
    assert _write_refusal(checkout) == ("CITATION.cff", "input_not_regular", 2)
    citation.rmdir()
    elsewhere = tmp_path / "elsewhere.cff"
    elsewhere.write_bytes(original)
    citation.symlink_to(elsewhere)
    assert _write_refusal(checkout) == ("CITATION.cff", "input_link_refused", 2)
    citation.unlink()
    citation.write_bytes(original + b"#" * 1_048_576)
    assert _write_refusal(checkout) == ("CITATION.cff", "input_limit_exceeded", 2)


def test_the_output_is_never_written_through_a_link(checkout: Path, tmp_path: Path) -> None:
    """Refuse a linked output and report an output that cannot be opened as unavailable."""
    output = checkout / "codemeta.json"
    output.unlink()
    target = tmp_path / "target.json"
    output.symlink_to(target)
    assert _write_refusal(checkout) == ("codemeta.json", "output_link_refused", 2)
    assert not target.exists()
    output.unlink()
    output.mkdir()
    assert _write_refusal(checkout) == ("codemeta.json", "output_unavailable", 3)


def test_an_output_that_does_not_take_the_document_is_unavailable(checkout: Path) -> None:
    """Report a write the system refuses in the middle, here by the process's limit of file size."""
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (16, limits[1]))
    try:
        refusal = _write_refusal(checkout)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limits)
    assert refusal == ("codemeta.json", "output_unavailable", 3)


def test_cli_reports_written_refused_invalid_and_unwritable(checkout: Path) -> None:
    """Report each outcome as scoped JSON with the fixed exit codes."""
    stream = io.StringIO()
    assert main(["write", "--root", str(checkout)], output=stream) == 0
    report = json.loads(stream.getvalue())
    assert (report["gate"], report["status"]) == ("codemeta", "written")
    assert len(report["sha256"]) == 64
    (checkout / "CITATION.cff").unlink()
    stream = io.StringIO()
    assert main(["write", "--root", str(checkout)], output=stream) == 3
    assert json.loads(stream.getvalue())["reasons"] == [
        {"path": "CITATION.cff", "code": "input_unavailable"}
    ]
    shutil.copyfile(ROOT / "CITATION.cff", checkout / "CITATION.cff")
    _edit(checkout / "pyproject.toml", DECLARED, 'dependencies = ["x"]')
    stream = io.StringIO()
    assert main(["write", "--root", str(checkout)], output=stream) == 2
    assert json.loads(stream.getvalue())["status"] == "refused"
    for arguments in (["write", "--unknown"], ["other"], []):
        stream = io.StringIO()
        assert main(arguments, output=stream) == 4
        assert json.loads(stream.getvalue())["reasons"] == ["invalid_arguments"]
    closed = io.StringIO()
    closed.close()
    assert main(["write", "--root", str(checkout)], output=closed) == 3


def test_the_command_runs_as_its_own_process(checkout: Path) -> None:
    """Run the real command line under coverage, as a release unit runs it."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            "--parallel-mode",
            "--source=tools",
            str(ROOT / "tools/codemeta.py"),
            "write",
            "--root",
            str(checkout),
        ],
        cwd=ROOT,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["status"] == "written"
    assert (checkout / "codemeta.json").read_bytes() == (ROOT / "codemeta.json").read_bytes()
