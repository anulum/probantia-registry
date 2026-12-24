<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

# Releasing

The Python package is published from this repository to PyPI. A release is admitted only after the repository's release transition, the lifecycle `release_or_deployment` in `repository-domain.json`. Before it, every release surface refuses.

## One version everywhere

`pyproject.toml`, `src/probantia_registry/__init__.py`, the newest released section of `CHANGELOG.md`, `CITATION.cff`, `.zenodo.json` and `codemeta.json` declare the same version, and the tag is `v` followed by it. `codemeta.json` is never edited by hand: after the version and the citation metadata change, `python tools/codemeta.py write` selects it again. `tools/release_check.py version` refuses a mismatch and names the surface, and the preflight runs it on every change. The lifecycle is read from `repository-domain.json`, and every changelog release date must be a real calendar date.

## Steps

1. Land the release commit on `main`: the version, the dated changelog section and the citation metadata. `make changelog VERSION=X.Y.Z` compiles the fragments of `changelog.d` into the new section and removes them; entries still written under `[Unreleased]` move there by hand. A tag is refused while a fragment is left. The hosted CI must be green on that commit.
2. The owner creates the annotated tag `vX.Y.Z` on that commit and publishes the GitHub Release in the GitHub interface. Publishing starts the `Package publication` workflow (`release: published`).
3. The workflow calls `release-build.yml` at its pinned commit. The build job requires the run's ref to be an annotated tag that names the checked-out commit, the tracked files to be unchanged from that commit, that commit to be on `main` and the pinned build definition to be the tag's own. It then runs `make dist` and `make release-statements`. A second job builds the tag again on another machine and requires the same bytes, and a third job signs the build provenance of every file.
4. The publish job waits for the owner's approval of the `pypi` environment, which admits only tags `v*`. It verifies the downloaded files against the manifest and uploads exactly those files with PyPI trusted publishing. The upload also sends PEP 740 attestations.
5. Afterwards, compare the file digests PyPI reports with the build job's `SHA256SUMS`, and record the release. After the first package release, `SECURITY.md`, `SECURITY-INSIGHTS.yml`, `SUPPORT.md` and `GOVERNANCE.md` name the package on PyPI. Zenodo archives the published release through its GitHub integration and assigns the version a DOI under the repository's concept DOI; record both DOIs. The README's DOI badge and the `doi` field of `CITATION.cff` carry the concept DOI, which always resolves to the newest archived release, so they do not change with a release.
6. Attach the release assets to the GitHub Release (see below), after checking each one.

**Fallback.** A Release created by a workflow with the repository token starts no other workflow. Then dispatch `Package publication` by hand on the tag itself (choose the tag as the ref) and enter the same tag as the input. The build job refuses any other ref.

## Reproducible artefacts

`make dist` refuses to start when `.tool-cache/release` already exists, so no earlier build can mix into a release; remove that directory yourself before building again locally. It exports the Git index twice, at paths of different lengths, and moves every file time of the second export. From each export it builds the source archive and the wheel with the locked offline toolchain and `SOURCE_DATE_EPOCH`. Both builds must be byte-identical, and `SHA256SUMS` records the result. Finally `tools/wheel_boundary.py --dist` installs the built wheel, and a wheel rebuilt from the unpacked source archive, each outside the checkout, and runs every boundary case on both; its report is `.tool-cache/release/boundary.json`.

`SOURCE_DATE_EPOCH` is set in one place, `tools/wheel_boundary.py`. `make dist` reads it through `tools/release_check.py source-date-epoch`, and the reproducible-build check imports it.

## Release assets

Every release carries these assets on its GitHub Release:

- `probantia_registry-X.Y.Z.cdx.json`, the package SBOM. The build job writes it with `make dist` and hands it over with the distribution and manifest. Before it is attached, `tools/release_assets.py sbom` run on the published files at the tag must write the same bytes.
- `<file>.provenance.json` for each published file: the PEP 740 provenance PyPI serves at `https://pypi.org/integrity/probantia-registry/X.Y.Z/<file>/provenance`. Before it is attached, `tools/release_assets.py provenance` must pass on the published files and these bundles.
- `probantia_registry-X.Y.Z.cle.json`, the lifecycle document, and `probantia_registry-X.Y.Z.vex.cdx.json`, the known vulnerabilities. The build job writes both; `make release-statements` at the tag must write the same bytes.
- `probantia_registry-X.Y.Z.sigstore.json`, the signed build provenance of the published files, the SBOM and both statements, from the run's `release-provenance` artefact. Before it is attached, `gh attestation verify FILE --repo anulum/probantia-registry --signer-workflow anulum/probantia-registry/.github/workflows/release-build.yml` must pass for each of these files.
- `SHA256SUMS`, the manifest of the published files.

The release notes carry the list of files that do not yet meet the repository's requirements. Assets are added to a published release only; a published file or tag is never replaced. A release published before an asset existed gets that asset the same way, built by the current tool from the release's own tag and published files.

## Recovery

- A broken release is yanked on PyPI by the owner, with the reason. It stays available to exact pins.
- A version number is never reused. A fix is a new version with its own changelog section and tag.
- A failed publish job may be re-run in the same workflow run while the build job's artefacts are intact. Otherwise publish again through the fallback on the same tag.

## Visibility

The repository is public, so build provenance needs no settle window. If it were private at release time, it would have to be public at least 300 seconds before the publish run.
