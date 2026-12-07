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

A release of this repository is a source archive: the tagged tree on GitHub and its copy on Zenodo. No package is published. A release is admitted only after the repository's release transition, the lifecycle `release_or_deployment` in `repository-domain.json`. Before it, every release surface refuses.

## One version everywhere

The newest released section of `CHANGELOG.md`, `CITATION.cff` and `.zenodo.json` declare the same version, and the tag is `v` followed by it. `tools/release_check.py version` refuses a mismatch and names the surface, and the preflight runs it on every change. The lifecycle is read from `repository-domain.json`. The changelog admits released sections only in this lifecycle, newest first, none ahead of the declared version and each dated with a real calendar date.

## Steps

1. Land the release commit on `main`: the version, the dated changelog section and the citation metadata. The hosted CI must be green on that commit.
2. Create the annotated tag `vX.Y.Z` on that commit. Before pushing it, `make release-tag RELEASE_TAG=vX.Y.Z RELEASE_REF=refs/tags/vX.Y.Z` must pass in a checkout of that commit: the tag is annotated and names the checked-out commit, which is on `main`, the tracked files are unchanged from that commit, and every surface declares the tag's version.
3. Push the tag and publish the GitHub Release on it, with the release notes and the list of files that do not yet meet the repository's requirements.
4. Zenodo archives the published release through its GitHub integration and assigns the version a DOI under the repository's concept DOI. Record the release with both DOIs. The README's DOI badge and the `doi` field of `CITATION.cff` carry the concept DOI, which always resolves to the newest archived release, so they do not change with a release.

## Recovery

- A version number is never reused. A fix is a new version with its own changelog section and tag.
- A Zenodo record cannot be withdrawn by this repository. A wrong release is corrected by a new release, never by moving a tag.
