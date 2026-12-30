# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — release assets
"""Build the package SBOM and check PyPI provenance against real files, manifests and bundles."""

from __future__ import annotations

import base64
import io
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from declared_dependencies import DECLARED
from release_assets import (
    PUBLISH_PREDICATE,
    PUBLISHER,
    STATEMENT_TYPE,
    check_provenance,
    main,
    package_sbom,
    project_metadata,
    validate_sbom,
    write_sbom,
)
from release_check import ReleaseRefusal, check_version, expected_files, write_manifest
from runtime_dependencies import read_locked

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
]


@pytest.fixture
def release(tmp_path: Path) -> Path:
    """Copy the actual release surfaces of this checkout."""
    root = tmp_path / "checkout"
    for name in SURFACES:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    return root


@pytest.fixture
def built(release: Path, tmp_path: Path) -> tuple[Path, Path]:
    """Write the two release files of the declared version and their manifest."""
    dist = tmp_path / "dist"
    dist.mkdir()
    for name in expected_files(check_version(release)):
        (dist / name).write_bytes(b"release file " + name.encode())
    manifest = tmp_path / "manifest/SHA256SUMS"
    write_manifest(release, dist, manifest)
    return dist, manifest


def _digests(manifest: Path) -> dict[str, str]:
    return {line.split("  ")[1]: line.split("  ")[0] for line in manifest.read_text().splitlines()}


def _attestation(name: str, digest: str, **change: object) -> dict[str, object]:
    statement: dict[str, object] = {
        "_type": STATEMENT_TYPE,
        "subject": [{"name": name, "digest": {"sha256": digest}}],
        "predicateType": PUBLISH_PREDICATE,
        "predicate": None,
    }
    statement.update(change)
    encoded = base64.b64encode(json.dumps(statement).encode()).decode()
    return {"version": 1, "envelope": {"statement": encoded, "signature": "c2ln"}}


def _bundle(name: str, digest: str) -> dict[str, object]:
    return {
        "version": 1,
        "attestation_bundles": [
            {"publisher": dict(PUBLISHER), "attestations": [_attestation(name, digest)]}
        ],
    }


@pytest.fixture
def bundles(built: tuple[Path, Path], tmp_path: Path) -> Path:
    """Write one faithful provenance bundle per release file."""
    directory = tmp_path / "bundles"
    directory.mkdir()
    for name, digest in _digests(built[1]).items():
        (directory / (name + ".provenance.json")).write_text(json.dumps(_bundle(name, digest)))
    return directory


def test_the_sbom_describes_the_release_and_is_reproducible(
    release: Path, built: tuple[Path, Path], tmp_path: Path
) -> None:
    """Write a schema-valid SBOM that names each file with its digest, the same bytes every time."""
    dist, manifest = built
    first = write_sbom(release, dist, manifest, tmp_path / "one")
    second = write_sbom(release, dist, manifest, tmp_path / "two")
    version = check_version(release)
    assert first == second == f"probantia_registry-{version}.cdx.json"
    text = (tmp_path / "one" / first).read_text()
    assert text == (tmp_path / "two" / second).read_text()
    validate_sbom(text)
    document = json.loads(text)
    component = document["metadata"]["component"]
    assert component["purl"] == f"pkg:pypi/probantia-registry@{version}"
    assert component["licenses"] == [{"expression": "AGPL-3.0-or-later"}]
    files = {
        reference["comment"]: reference["hashes"][0]["content"]
        for reference in component["externalReferences"]
        if reference["type"] == "distribution"
    }
    assert files == _digests(manifest)
    needed = [f"pkg:pypi/{wheel.name}@{wheel.version}" for wheel in read_locked(release)]
    assert document["dependencies"] == [
        {"ref": component["purl"], "dependsOn": needed},
        *({"ref": one, "dependsOn": []} for one in needed),
    ]
    assert "timestamp" not in json.dumps(document)
    with pytest.raises(ReleaseRefusal) as exists:
        write_sbom(release, dist, manifest, tmp_path / "one")
    assert (exists.value.code, exists.value.exit_code) == ("sbom_output_unavailable", 3)


def test_the_sbom_names_what_the_package_needs_at_run_time(
    release: Path, built: tuple[Path, Path]
) -> None:
    """Name a needed package of the real lock with the version and the wheel that were checked."""
    path = release / "pyproject.toml"
    declared = path.read_text().replace(DECLARED, 'dependencies = ["packaging>=20"]', 1)
    path.write_text(declared)
    (release / "pylock.dev.toml").unlink()
    with pytest.raises(ReleaseRefusal) as refused:
        package_sbom(release, *built)
    assert (refused.value.path, refused.value.exit_code) == ("pylock.dev.toml", 3)
    shutil.copyfile(ROOT / "pylock.dev.toml", release / "pylock.dev.toml")
    [wheel] = read_locked(release)
    document = package_sbom(release, *built)
    validate_sbom(json.dumps(document))
    purl = f"pkg:pypi/packaging@{wheel.version}"
    assert document["components"] == [
        {
            "type": "library",
            "bom-ref": purl,
            "name": "packaging",
            "version": wheel.version,
            "scope": "required",
            "hashes": [{"alg": "SHA-256", "content": wheel.sha256}],
            "purl": purl,
        }
    ]
    own = f"pkg:pypi/probantia-registry@{check_version(release)}"
    assert document["dependencies"] == [
        {"ref": own, "dependsOn": [purl]},
        {"ref": purl, "dependsOn": []},
    ]


def test_the_sbom_changes_with_any_file(
    release: Path, built: tuple[Path, Path], tmp_path: Path
) -> None:
    """Derive the serial number from the file digests, so another build is another SBOM."""
    dist, manifest = built
    before = package_sbom(release, dist, manifest)
    other = tmp_path / "other"
    shutil.copytree(dist, other)
    wheel = next(other.glob("*.whl"))
    wheel.write_bytes(wheel.read_bytes() + b"x")
    write_manifest(release, other, tmp_path / "other-manifest/SHA256SUMS")
    after = package_sbom(release, other, tmp_path / "other-manifest/SHA256SUMS")
    assert before["serialNumber"] != after["serialNumber"]


@pytest.mark.parametrize(
    ("line", "replacement", "code"),
    [
        (
            DECLARED,
            'dependencies = ["jsonschema"]',
            "runtime_dependencies_not_described",
        ),
        (
            DECLARED,
            f'{DECLARED}\noptional-dependencies = {{fast = ["orjson"]}}',
            "runtime_dependencies_not_described",
        ),
        ('license = "AGPL-3.0-or-later"', "license = 3", "project_metadata_not_selected"),
        ('name = "probantia-registry"', 'name = ""', "project_metadata_not_selected"),
    ],
)
def test_the_sbom_refuses_metadata_it_cannot_describe(
    release: Path, built: tuple[Path, Path], line: str, replacement: str, code: str
) -> None:
    """Refuse a runtime dependency or project metadata the SBOM would misstate."""
    path = release / "pyproject.toml"
    text = path.read_text()
    assert text.count(line) == 1
    path.write_text(text.replace(line, replacement))
    with pytest.raises(ReleaseRefusal) as refused:
        package_sbom(release, *built)
    assert (refused.value.path, refused.value.code) == ("pyproject.toml", code)


@pytest.mark.parametrize("text", ["[project", "project = 1\n", "deep = " + "[" * 100_000])
def test_the_sbom_refuses_unreadable_project_metadata(
    release: Path, built: tuple[Path, Path], text: str
) -> None:
    """Refuse a project table that is missing or not valid TOML, read after the version check."""
    (release / "pyproject.toml").write_text(text)
    with pytest.raises(ReleaseRefusal) as refused:
        project_metadata(release)
    assert refused.value.code == "project_metadata_not_selected"
    (release / "pyproject.toml").write_bytes(b"\xff")
    with pytest.raises(ReleaseRefusal) as encoding:
        project_metadata(release)
    assert encoding.value.code == "project_metadata_not_selected"


def test_the_sbom_refuses_a_distribution_other_than_the_release(
    release: Path, built: tuple[Path, Path], tmp_path: Path
) -> None:
    """Refuse files that differ from the manifest or that are not the declared version's files."""
    dist, manifest = built
    (dist / "extra.txt").write_bytes(b"x")
    with pytest.raises(ReleaseRefusal) as differs:
        package_sbom(release, dist, manifest)
    assert differs.value.code == "distribution_differs_from_manifest"
    other = tmp_path / "other"
    other.mkdir()
    (other / "probantia_registry-9.9.9.tar.gz").write_bytes(b"x")
    (tmp_path / "SHA256SUMS").write_text(
        "2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881  "
        "probantia_registry-9.9.9.tar.gz\n"
    )
    with pytest.raises(ReleaseRefusal) as selected:
        package_sbom(release, other, tmp_path / "SHA256SUMS")
    assert selected.value.code == "distribution_files_not_selected"
    (other / "probantia_registry-9.9.9-py3-none-any.whl").write_bytes(b"x")
    line = (tmp_path / "SHA256SUMS").read_text()
    both = line.replace("-9.9.9.tar.gz", "-9.9.9-py3-none-any.whl") + line
    (tmp_path / "SHA256SUMS").write_text(both)
    with pytest.raises(ReleaseRefusal) as another:
        package_sbom(release, other, tmp_path / "SHA256SUMS")
    assert another.value.code == "distribution_files_not_selected"


def test_an_invalid_sbom_is_refused() -> None:
    """Refuse a document the CycloneDX 1.6 schema does not admit."""
    with pytest.raises(ReleaseRefusal) as refused:
        validate_sbom(json.dumps({"bomFormat": "other", "specVersion": "1.6"}))
    assert refused.value.code == "sbom_not_schema_valid"


def test_faithful_provenance_passes(built: tuple[Path, Path], bundles: Path) -> None:
    """Accept one bundle per file from this repository's publisher naming that file's digest."""
    dist, manifest = built
    assert check_provenance(dist, manifest, bundles) == sorted(_digests(manifest))


Mutation = Callable[[dict[str, Any], str], dict[str, Any]]


def _rewrite(bundles: Path, mutate: Mutation) -> None:
    path = sorted(bundles.iterdir())[-1]  # the first one is damaged in the test of strict reading
    document = json.loads(path.read_text())
    path.write_text(json.dumps(mutate(document, path.name.removesuffix(".provenance.json"))))


def _other_publisher(document: dict[str, Any], _name: str) -> dict[str, Any]:
    document["attestation_bundles"][0]["publisher"]["workflow"] = "other.yml"
    return document


def _other_repository(document: dict[str, Any], _name: str) -> dict[str, Any]:
    document["attestation_bundles"][0]["publisher"]["repository"] = "another/project"
    return document


def _two_bundles(document: dict[str, Any], _name: str) -> dict[str, Any]:
    document["attestation_bundles"] *= 2
    return document


def _no_attestations(document: dict[str, Any], _name: str) -> dict[str, Any]:
    document["attestation_bundles"][0]["attestations"] = []
    return document


def _other_digest(document: dict[str, Any], name: str) -> dict[str, Any]:
    document["attestation_bundles"][0]["attestations"].append(_attestation(name, "0" * 64))
    return document


def _other_file(document: dict[str, Any], _name: str) -> dict[str, Any]:
    document["attestation_bundles"][0]["attestations"] = [_attestation("other.whl", "0" * 64)]
    return document


def _other_predicate(document: dict[str, Any], name: str) -> dict[str, Any]:
    digest = json.loads(
        base64.b64decode(
            document["attestation_bundles"][0]["attestations"][0]["envelope"]["statement"]
        )
    )["subject"][0]["digest"]["sha256"]
    document["attestation_bundles"][0]["attestations"] = [
        _attestation(name, digest, predicateType="https://example.invalid/other")
    ]
    return document


def _not_base64(document: dict[str, Any], _name: str) -> dict[str, Any]:
    envelope = document["attestation_bundles"][0]["attestations"][0]["envelope"]
    envelope["statement"] = "!" + envelope["statement"]  # faithful to a reader that skips the sign
    return document


def _not_ascii(document: dict[str, Any], _name: str) -> dict[str, Any]:
    document["attestation_bundles"][0]["attestations"][0]["envelope"]["statement"] = "é"
    return document


def _no_envelope(document: dict[str, Any], _name: str) -> dict[str, Any]:
    document["attestation_bundles"][0]["attestations"][0] = {"version": 1}
    return document


def _statement_not_json(document: dict[str, Any], _name: str) -> dict[str, Any]:
    envelope = document["attestation_bundles"][0]["attestations"][0]["envelope"]
    envelope["statement"] = base64.b64encode(b"{").decode()
    return document


def _version_two(document: dict[str, Any], _name: str) -> dict[str, Any]:
    document["version"] = 2
    return document


def _extra_member(document: dict[str, Any], _name: str) -> dict[str, Any]:
    document["extra"] = True
    return document


def _bundle_not_object(document: dict[str, Any], _name: str) -> dict[str, Any]:
    document["attestation_bundles"] = ["x"]
    return document


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (_other_publisher, "provenance_publisher_not_selected"),
        (_other_repository, "provenance_publisher_not_selected"),
        (_two_bundles, "provenance_bundles_not_one"),
        (_bundle_not_object, "provenance_bundles_not_one"),
        (_no_attestations, "provenance_attestations_missing"),
        (_other_digest, "provenance_subject_not_selected"),
        (_other_file, "provenance_subject_not_selected"),
        (_other_predicate, "provenance_subject_not_selected"),
        (_not_base64, "provenance_statement_unreadable"),
        (_not_ascii, "provenance_statement_unreadable"),
        (_no_envelope, "provenance_statement_unreadable"),
        (_statement_not_json, "provenance_statement_unreadable"),
        (_version_two, "provenance_not_selected"),
        (_extra_member, "provenance_not_selected"),
    ],
)
def test_unfaithful_provenance_is_refused(
    built: tuple[Path, Path], bundles: Path, mutate: Mutation, code: str
) -> None:
    """Refuse another publisher, bundle count, file, digest or predicate, and unreadable statements."""
    _rewrite(bundles, mutate)
    with pytest.raises(ReleaseRefusal) as refused:
        check_provenance(*built, bundles)
    assert refused.value.code == code


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ('{"version": 1, "version": 1}', "provenance_not_json"),
        ('{"version": NaN}', "provenance_not_json"),
        ("[" * 100_000, "provenance_not_json"),
        ("[]", "provenance_not_selected"),
    ],
)
def test_bundle_files_are_read_strictly(
    built: tuple[Path, Path], bundles: Path, text: str, code: str
) -> None:
    """Refuse duplicate members, non-finite numbers, unbounded nesting and a non-object bundle."""
    path = sorted(bundles.iterdir())[0]
    path.write_text(text)
    with pytest.raises(ReleaseRefusal) as refused:
        check_provenance(*built, bundles)
    assert refused.value.code == code


def test_the_bundle_directory_holds_exactly_one_bundle_per_file(
    built: tuple[Path, Path], bundles: Path, tmp_path: Path
) -> None:
    """Refuse a missing or extra bundle, a linked or missing directory and a non-regular bundle."""
    (bundles / "extra.json").write_text("{}")
    with pytest.raises(ReleaseRefusal) as extra:
        check_provenance(*built, bundles)
    assert extra.value.code == "bundles_not_selected"
    (bundles / "extra.json").unlink()
    linked = tmp_path / "linked"
    linked.symlink_to(bundles, target_is_directory=True)
    with pytest.raises(ReleaseRefusal) as link:
        check_provenance(*built, linked)
    assert link.value.code == "bundles_link_refused"
    with pytest.raises(ReleaseRefusal) as missing:
        check_provenance(*built, tmp_path / "absent")
    assert (missing.value.code, missing.value.exit_code) == ("bundles_unavailable", 3)
    path = sorted(bundles.iterdir())[0]
    path.unlink()
    os.mkfifo(path)
    with pytest.raises(ReleaseRefusal) as fifo:
        check_provenance(*built, bundles)
    assert fifo.value.code == "input_not_regular"


def test_cli_reports_each_command(
    release: Path, built: tuple[Path, Path], bundles: Path, tmp_path: Path
) -> None:
    """Report pass, refusal and invalid invocation as scoped JSON with the fixed exit codes."""
    dist, manifest = built
    stream = io.StringIO()
    arguments = ["--dist", str(dist), "--manifest", str(manifest)]
    sbom = ["sbom", "--root", str(release), *arguments, "--output-dir", str(tmp_path / "out")]
    assert main(sbom, output=stream) == 0
    assert json.loads(stream.getvalue())["sbom"].endswith(".cdx.json")
    stream = io.StringIO()
    assert main(["provenance", *arguments, "--bundles", str(bundles)], output=stream) == 0
    assert json.loads(stream.getvalue())["files"] == sorted(_digests(manifest))
    stream = io.StringIO()
    assert main(sbom, output=stream) == 3
    assert json.loads(stream.getvalue())["status"] == "unavailable"
    stream = io.StringIO()
    assert main(["provenance", *arguments], output=stream) == 4
    assert json.loads(stream.getvalue())["reasons"] == ["invalid_arguments"]
    stream = io.StringIO()
    assert main(["sbom", *arguments, "--output-dir", "x", "--unknown"], output=stream) == 4
    closed = io.StringIO()
    closed.close()
    assert main(["provenance", *arguments, "--bundles", str(bundles)], output=closed) == 3


def test_the_command_runs_as_its_own_process(built: tuple[Path, Path], bundles: Path) -> None:
    """Run the real command line under coverage, as the release manager runs it."""
    dist, manifest = built
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            "--parallel-mode",
            "--source=tools",
            str(ROOT / "tools/release_assets.py"),
            "provenance",
            "--dist",
            str(dist),
            "--manifest",
            str(manifest),
            "--bundles",
            str(bundles),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["status"] == "pass"
