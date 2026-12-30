# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — statements that go with a release
"""Write the lifecycle and vulnerability statements of real tagged checkouts."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from release_assets import write_sbom
from release_check import ReleaseRefusal, check_version, expected_files, write_manifest
from release_statements import ANALYSES, SUPPORT, check_schema, lifecycle, main, vulnerabilities

ROOT = Path(__file__).resolve().parents[1]
SURFACES = [
    "pyproject.toml",
    "src/probantia_registry/__init__.py",
    "CHANGELOG.md",
    "CITATION.cff",
    ".zenodo.json",
    "codemeta.json",
    "repository-domain.json",
    "pylock.dev.toml",
    ANALYSES,
]
MOMENT = "2026-03-01T01:30:00+02:00"
VECTOR = "CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:N/VI:N/VA:L/SC:N/SI:N/SA:N"
ANALYSIS = {
    "id": "GHSA-0000-0000-0001",
    "source": "https://github.com/advisories/GHSA-0000-0000-0001",
    "cvss_v4": VECTOR,
    "severity": "medium",
    "ssvc": "Track",
    "state": "not_affected",
    "justification": "code_not_reachable",
    "detail": "The package never calls the reported function.",
}


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *arguments],
        cwd=root,
        env={"PATH": "/usr/bin:/bin", "GIT_COMMITTER_DATE": MOMENT, "GIT_AUTHOR_DATE": MOMENT},
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
    ).stdout


@pytest.fixture
def release(tmp_path: Path) -> Path:
    """Commit the actual release surfaces of this checkout at a fixed time."""
    root = tmp_path / "checkout"
    for name in SURFACES:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    _git(root.parent, "init", "-q", "--initial-branch=main", str(root))
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "release")
    return root


@pytest.fixture
def assets(release: Path, tmp_path: Path) -> Path:
    """Write the SBOM of the release's two files."""
    dist = tmp_path / "dist"
    dist.mkdir()
    for name in expected_files(check_version(release)):
        (dist / name).write_bytes(b"release file " + name.encode())
    manifest = tmp_path / "manifest/SHA256SUMS"
    write_manifest(release, dist, manifest)
    write_sbom(release, dist, manifest, tmp_path / "assets")
    return tmp_path / "assets"


def _sbom(assets: Path) -> Path:
    """Return the package SBOM; the vulnerability document beside it ends in ``.vex.cdx.json``."""
    return next(
        path for path in assets.glob("*.cdx.json") if not path.name.endswith(".vex.cdx.json")
    )


def _analyses(root: Path, *items: object) -> None:
    (root / ANALYSES).write_text(json.dumps({"analyses": list(items)}), encoding="utf-8")


def _run(*arguments: str) -> tuple[int, dict[str, Any]]:
    stream = io.StringIO()
    code = main(list(arguments), output=stream)
    report: dict[str, Any] = json.loads(stream.getvalue())
    assert report["gate"] == "release_statements"
    return code, report


def _changelog(root: Path, *earlier: str) -> None:
    """Name the present version and the given earlier ones as the releases of the changelog."""
    sections = [f"## [{version}] - 2026-02-28\n" for version in (check_version(root), *earlier)]
    text = "\n".join(["## [Unreleased]\n", *sections])
    (root / "CHANGELOG.md").write_text(text, encoding="utf-8")


def test_a_first_release_is_released_and_ends_nothing(release: Path) -> None:
    """State only the release itself, at the commit's time in UTC, when no earlier release exists."""
    _changelog(release)
    document: Any = lifecycle(release)
    when = "2026-02-28T23:30:00Z"
    assert document["updatedAt"] == when
    assert document["identifier"] == "pkg:pypi/" + "probantia_registry".replace("_", "-")
    assert document["events"] == [
        {
            "id": 1,
            "type": "released",
            "version": check_version(release),
            "effective": when,
            "published": when,
        }
    ]


@pytest.mark.parametrize("earlier", [("0.0.0",), ("0.0.1", "0.0.0")])
def test_a_later_release_ends_the_support_of_every_earlier_one(
    release: Path, earlier: tuple[str, ...]
) -> None:
    """End the support of the versions below the release, newest event first."""
    _changelog(release, *earlier)
    document: Any = lifecycle(release)
    version = check_version(release)
    assert [(event["id"], event["type"]) for event in document["events"]] == [
        (2, "endOfSupport"),
        (1, "released"),
    ]
    assert document["events"][0]["versions"] == [{"range": f"vers:semver/<{version}"}]
    assert document["events"][0]["supportId"] == SUPPORT
    policy = document["definitions"]["support"][0]
    assert (policy["id"], policy["url"].rpartition("/")[2]) == (SUPPORT, "SECURITY.md")


def test_the_tags_of_a_clone_change_nothing(release: Path) -> None:
    """Write the same document in a clone with every tag and in one that fetched none."""
    _changelog(release, "0.0.0")
    without = lifecycle(release)
    for tag in ("v0.0.0", "v" + check_version(release), "v99.0.0", "nightly"):
        _git(release, "tag", tag)
    assert lifecycle(release) == without


def test_a_signature_shown_by_the_user_s_settings_changes_nothing(release: Path) -> None:
    """Read the date of a signed commit although the settings let Git write about its signature first."""
    expected = lifecycle(release)
    head, message = _git(release, "cat-file", "commit", "HEAD").split("\n\n", 1)
    signature = "gpgsig -----BEGIN SSH SIGNATURE-----\n AAAA\n -----END SSH SIGNATURE-----"
    (release.parent / "signed").write_text(f"{head}\n{signature}\n\n{message}", encoding="utf-8")
    signed = _git(release, "hash-object", "-t", "commit", "-w", str(release.parent / "signed"))
    _git(release, "reset", "-q", "--soft", signed.strip())
    _git(release, "config", "log.showSignature", "true")
    assert _git(release, "log", "-1", "--format=%cI").startswith("No signature\n")
    assert lifecycle(release) == expected


def test_a_checkout_without_history_has_no_lifecycle(release: Path) -> None:
    """Refuse a source tree whose commit git cannot name."""
    shutil.rmtree(release / ".git")
    (release / ".git").write_text("gitdir: absent\n", encoding="utf-8")
    with pytest.raises(ReleaseRefusal) as refused:
        lifecycle(release)
    assert (refused.value.code, refused.value.exit_code) == ("git_query_refused", 3)


def test_a_release_without_a_known_vulnerability_says_so(release: Path, assets: Path) -> None:
    """Write a valid document with an empty list, equal at every run."""
    _analyses(release)
    code, report = _run("vulnerabilities", "--root", str(release), "--assets", str(assets))
    assert (code, report["status"]) == (0, "pass")
    text = (assets / report["file"]).read_text(encoding="utf-8")
    assert json.loads(text)["vulnerabilities"] == []
    (assets / report["file"]).unlink()
    assert _run("vulnerabilities", "--root", str(release), "--assets", str(assets))[0] == 0
    assert (assets / report["file"]).read_text(encoding="utf-8") == text


def test_an_analysed_vulnerability_refers_to_the_package_in_the_sbom(
    release: Path, assets: Path
) -> None:
    """Carry both ratings, the state with its reason and a link into the SBOM."""
    resolved = ANALYSIS | {"id": "GHSA-0000-0000-0002", "state": "resolved", "justification": ""}
    _analyses(release, ANALYSIS, resolved)
    code, report = _run("vulnerabilities", "--root", str(release), "--assets", str(assets))
    assert code == 0
    first, second = json.loads((assets / report["file"]).read_text())["vulnerabilities"]
    described = json.loads(_sbom(assets).read_text())
    serial = described["serialNumber"].removeprefix("urn:uuid:")
    purl = described["metadata"]["component"]["bom-ref"]
    assert first["affects"] == [{"ref": f"urn:cdx:{serial}/1#{purl}"}]
    assert [rating["method"] for rating in first["ratings"]] == ["CVSSv4", "SSVC"]
    assert first["analysis"]["justification"] == "code_not_reachable"
    assert "justification" not in second["analysis"]


def test_every_optional_metric_is_admitted_in_the_published_order(
    release: Path, assets: Path
) -> None:
    """Admit a vector with threat, environmental and supplemental metrics."""
    optional = (
        "/E:A/CR:H/IR:M/AR:L/MAV:P/MAC:H/MAT:P/MPR:H/MUI:A/MVC:H/MVI:L/MVA:N/MSC:H/MSI:S/MSA:S"
    )
    _analyses(release, ANALYSIS | {"cvss_v4": VECTOR + optional + "/S:P/AU:Y/R:U/V:C/RE:M/U:Amber"})
    assert _run("vulnerabilities", "--root", str(release), "--assets", str(assets))[0] == 0


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"id": ""}, "analysis_id_or_source_missing"),
        ({"source": "a letter"}, "analysis_id_or_source_missing"),
        ({"detail": " "}, "analysis_detail_missing"),
        ({"cvss_v4": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:L"}, "cvss_v4_vector_not_valid"),
        ({"cvss_v4": VECTOR + "/ZZ:nonsense"}, "cvss_v4_vector_not_valid"),
        ({"cvss_v4": VECTOR + "/AV:P"}, "cvss_v4_vector_not_valid"),
        ({"cvss_v4": VECTOR + "/CR:H/E:A"}, "cvss_v4_vector_not_valid"),
        ({"severity": "urgent"}, "severity_not_selected"),
        ({"ssvc": "Ignore"}, "ssvc_decision_not_selected"),
        ({"state": "exploitable"}, "state_does_not_admit_a_release"),
        ({"state": "in_triage"}, "state_does_not_admit_a_release"),
        ({"justification": ""}, "justification_not_selected"),
        ({"state": "resolved"}, "justification_not_selected"),
        ({"ssvc": 1}, "analysis_fields_not_selected"),
        ({"note": "x"}, "analysis_fields_not_selected"),
    ],
)
def test_an_incomplete_analysis_stops_the_release(
    release: Path, assets: Path, change: dict[str, object], code: str
) -> None:
    """Refuse a missing reason, another rating system and any state a release may not carry."""
    _analyses(release, ANALYSIS | change)
    status, report = _run("vulnerabilities", "--root", str(release), "--assets", str(assets))
    assert (status, report["reasons"]) == (2, [{"path": ANALYSES, "code": code}])
    assert [path.name for path in assets.iterdir()] == [_sbom(assets).name]


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"[]", "analyses_not_a_list"),
        (b'{"analyses": {}}', "analyses_not_a_list"),
        (b'{"analyses": ["x"]}', "analysis_fields_not_selected"),
        (b'{"analyses": [], "analyses": []}', "analyses_not_json"),
        (json.dumps({"analyses": [ANALYSIS, ANALYSIS]}).encode(), "analyses_not_in_order"),
        (json.dumps({"analyses": [ANALYSIS | {"id": "\ud800"}]}).encode(), "analyses_not_json"),
    ],
)
def test_a_malformed_list_of_analyses_is_refused(
    release: Path, assets: Path, data: bytes, code: str
) -> None:
    """Refuse another shape, a repeated member and a repeated report."""
    (release / ANALYSES).write_bytes(data)
    with pytest.raises(ReleaseRefusal) as refused:
        vulnerabilities(release, _sbom(assets))
    assert refused.value.code == code


@pytest.mark.parametrize(
    "described",
    [
        [],
        {"metadata": []},
        {"metadata": {"component": {"purl": "pkg:pypi/other@1.0.0"}}, "serialNumber": "urn:uuid:x"},
        {"metadata": {"component": {}}},
    ],
)
def test_an_sbom_of_something_else_is_refused(
    release: Path, assets: Path, described: object
) -> None:
    """Refer only to the SBOM of this very release."""
    _sbom(assets).write_text(json.dumps(described), encoding="utf-8")
    with pytest.raises(ReleaseRefusal) as refused:
        vulnerabilities(release, _sbom(assets))
    assert refused.value.code == "sbom_describes_another_release"


def test_an_sbom_needs_its_serial_number(release: Path, assets: Path) -> None:
    """Refuse an SBOM of this release that nothing can refer to."""
    described = json.loads(_sbom(assets).read_text())
    for serial in (None, "3e671687"):
        described["serialNumber"] = serial
        _sbom(assets).write_text(json.dumps(described), encoding="utf-8")
        with pytest.raises(ReleaseRefusal) as refused:
            vulnerabilities(release, _sbom(assets))
        assert refused.value.code == "sbom_describes_another_release"


def test_the_lifecycle_is_written_once_and_only_when_the_schema_admits_it(
    release: Path, tmp_path: Path
) -> None:
    """Write the document that meets the schema, refuse one that does not, and never replace a file."""
    schema = tmp_path / "schema.json"
    schema.write_text(json.dumps({"required": ["events", "identifier"]}), encoding="utf-8")
    arguments = ["--root", str(release), "--assets", str(tmp_path / "a"), "--schema", str(schema)]
    code, report = _run("lifecycle", *arguments)
    assert (code, report["file"]) == (0, f"probantia_registry-{check_version(release)}.cle.json")
    assert json.loads((tmp_path / "a" / report["file"]).read_text()) == lifecycle(release)
    code, report = _run("lifecycle", *arguments)
    assert (code, report["reasons"][0]["code"]) == (3, "statement_output_unavailable")
    schema.write_text(json.dumps({"required": ["absent"]}), encoding="utf-8")
    code, report = _run("lifecycle", *arguments)
    assert (code, report["reasons"][0]["code"]) == (2, "lifecycle_not_schema_valid")


@pytest.mark.parametrize(
    ("data", "code"),
    [(b"{", "schema_not_json"), (b"[]", "schema_not_json"), (b'{"type": 1}', "schema_not_valid")],
)
def test_a_damaged_schema_is_refused(tmp_path: Path, data: bytes, code: str) -> None:
    """Refuse a schema that is not JSON, not an object or not a schema."""
    schema = tmp_path / "schema.json"
    schema.write_bytes(data)
    with pytest.raises(ReleaseRefusal) as refused:
        check_schema({}, schema)
    assert refused.value.code == code


def test_invalid_arguments_help_and_a_closed_output(
    release: Path, assets: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Report an unknown argument and a missing one, print the help and survive a closed output."""
    assert _run("lifecycle")[0] == 4
    assert _run("vulnerabilities", "--assets", "a", "--extra")[1]["status"] == "invalid"
    code, report = _run("vulnerabilities", "--root", "\udcff", "--assets", "a")
    assert (code, report["status"]) == (4, "invalid")
    with pytest.raises(SystemExit) as stopped:
        main(["--help"])
    assert stopped.value.code == 0
    assert "SECURITY.md" in capsys.readouterr().out
    closed = io.StringIO()
    closed.close()
    assert main(["lifecycle"], output=closed) == 4
    arguments = ["vulnerabilities", "--root", str(release), "--assets", str(assets)]
    assert main(arguments, output=closed) == 3
    assert main(arguments) == 3
    assert "statement_output_unavailable" in capsys.readouterr().out


def test_the_repository_s_own_list_is_admitted(release: Path, assets: Path) -> None:
    """Read the committed list of analyses as the release does, and find every entry in the document."""
    committed = json.loads((ROOT / ANALYSES).read_text(encoding="utf-8"))["analyses"]
    document: Any = vulnerabilities(release, _sbom(assets))
    assert [entry["id"] for entry in document["vulnerabilities"]] == [
        entry["id"] for entry in committed
    ]


def test_the_command_line_entry_point_reports_through_the_process_status(
    release: Path, assets: Path
) -> None:
    """Run the tool as a script, as the Make target does, and read its status and report."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--parallel-mode",
            "--branch",
            "--source=tools",
            str(ROOT / "tools/release_statements.py"),
            "vulnerabilities",
            "--root",
            str(release),
            "--assets",
            str(assets),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert (report["status"], (assets / report["file"]).is_file()) == ("pass", True)
