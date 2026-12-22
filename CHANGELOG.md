<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

# Changelog

## [Unreleased]

### Changed

- The development inputs mkdocs-material 9.8.2 → 9.8.3, mypy 2.4.1 → 2.5.0, PyYAML 6.0.4 → 6.0.5, ruff 0.17.7 →
  0.17.8 and uv 0.13.15 → 0.14.0 move, Dependabot's proposal taken by this repository's own commit: the lock is
  recompiled from its inputs with the other pins as preferences, the CI and the development container install uv 0.14.0
  by the size and digest of its release archive, and the receipts record the new artefacts. PyYAML 6.0.5 bounds the
  parsing of base-60 integers (CVE-2026-142207); mkdocs-material 9.8.3 repairs two advisories of its privacy plugin,
  which this documentation does not use.
- The CodeQL action (`init` and `analyze`) moves v4.39.5 → v4.39.6, Dependabot's monthly actions proposal taken by this
  repository's own commit; its pinned commit, tag and source record move together, the action file, licence and the
  selected CodeQL bundle 2.27.6 are unchanged.
- The local preflight allows the complete serial test suite 1800 seconds instead of 900, the limit the guard-mutation
  check already has: on a loaded machine the suite exceeded 900 seconds and the preflight reported the check as
  unavailable. The tests, the 100 % coverage gate and the sharded CI are unchanged.
- A child process started by a test may take 300 seconds instead of 10 to 60: on a loaded machine a real documentation
  build exceeded 30 seconds and its test failed although nothing hung. The limit only ends a hung child; the test that
  asserts an expired limit keeps its half second.
- The development inputs pytest-xdist 3.8.0 → 3.9.0, ruff 0.17.6 → 0.17.7 and uv 0.13.14 → 0.13.15 move, Dependabot's
  monthly proposal taken by this repository's own commit: the lock is recompiled from its inputs with the other pins as
  preferences, the CI and the development container install uv 0.13.15 by the size and digest of its release archive,
  the receipts record the new artefacts, and the code is formatted by the new ruff.
- Dependabot proposes version updates once a month instead of weekly, with the minor and patch updates of each
  ecosystem in one pull request; a major update stays on its own. Security updates are unaffected and still arrive
  as soon as an advisory applies. The group environment sets the tool versions; kept updates land through the
  repository's own commits.
- The tool environment is one setting. Every make target, hook and maintained command runs its tools from `.venv` in the checkout, or from the virtual environment the `PROJECT_ENVIRONMENT` variable names, so one environment can serve several checkouts that pin the same development lock. The dependency check still compares that environment's installed metadata with the checkout's own lock. The workflows and the development container are unchanged: they leave the variable unset.
- Harden-Runner now blocks network egress instead of only recording it. Every job with recorded audit runs may reach only the endpoints its class of job contacted in every one of those runs; the result-comparing job may reach none. The workflow policy holds each hardening step to its exact name, mode and endpoint list. The two package publication jobs, which have no recorded run yet, stay in audit mode until a release run records them, and the workflow receipt says so.
- The brand marks in `docs/assets` are the shared brand kit's files, byte for byte: each raster was replaced only after its decoded pixels were checked identical, so only metadata changes. The ANULUM logo, the ANULUM company logo and the Fortis Studio logo are now recorded under `LicenseRef-Owner-Supplied-Emblem`, as the owner's own marks, in REUSE.toml and the licence text; the source-provenance pins follow.
- The images carry only the house metadata set: title, author, description, copyright and licence from REUSE, creation time where the file has one, and a comment with the repository URL. Tool names, generic tool metadata and private master digests are removed. Only metadata changes: the decoded pixels of every image are unchanged, and the source-provenance pins follow the new files.
- The development inputs types-Markdown 3.11.4.20261128 → 3.11.4.20261206, types-PyYAML 6.0.12.20261122 → 6.0.12.20261206 and uv 0.13.12 → 0.13.14 move, each lock entry recompiled from its input with the other pins kept. The CI workflows and the development container install uv 0.13.14 by its release archive digest, and the dependency and workflow receipts record the new artefacts.

### Added

- `make accessibility` and a step of the documentation workflow check every page of the built site against WCAG 2.0, 2.1 and 2.2 at levels A and AA with axe-core, in headless Chrome with no network; axe-core 4.14.1 is vendored, byte for byte as published, and checked by its SHA-256 before use. Any violation is refused, and so is a page that asks for a remote resource. The documentation hook adds the corrections the check found: a readable footer contrast, underlined links in text and wrapped code blocks. The site no longer loads web fonts from a font service.
- A weekly workflow, also run on dispatch, and `make link-check` check every external web link of the tracked Markdown with lychee 0.24.2, whose release archive and executable are checked against their SHA-256 before use. A link that still fails after three retries fails the run; a 429 answer counts as reachable. The link check keeps the runner's egress in audit mode, since it reaches whichever hosts the documentation links to; a workflow without a selected egress class is refused. Local links stay checked offline on every change.
- A development container reproduces the CI environment: the Ubuntu 24.04 development-container base image, the release the CI runners use, pinned by digest; the environment the CI workflows set; the uv release CI uses, checked against the same SHA-256 before it is unpacked; and CI's own environment commands. A test keeps the container's values equal to the workflow policy's. Shell scripts join the source files whose headers are checked.
- The dependency audits also run osv-scanner on both hash-pinned locks against the OSV database. The scanner is a selected native tool: its release executable and the licence from its release commit are pinned by size and SHA-256 in native-tool-provenance.json, and the bootstrap now installs a bare executable as well as an archive member. The audit reads no ignore list, passes only when the scanner parsed exactly the pinned packages and found no known vulnerability, and counts a failed or unreachable scanner as unavailable. `make dependency-audits` verifies the scanner's identity first.
- Every CI job starts with Harden-Runner in egress-audit mode, pinned to one release commit and recorded in the workflow receipt with its action file and licence; the workflow policy admits only that input. It records each job's outbound connections and blocks none yet; the allow-list that blocks every other destination follows from those records.
- `codemeta.json` describes the software in CodeMeta 2.0, selected by `tools/codemeta.py` from pyproject.toml, CITATION.cff and the descriptor and never written by hand. The development status follows the evidence maturity, and a value no committed input supports is refused. The repository-metadata check requires the file to equal the selection byte for byte, and the release gates read its version as a seventh release surface.

### Fixed

- The accessibility check keeps the browser's profile, and with it Chrome's singleton socket, in a directory whose
  path fits the Unix socket limit: the temporary directory, the user's runtime directory or the platform's own
  temporary directory. The documentation job sets its temporary directory inside the checkout, and with longer
  repository names Chrome aborted with "Socket path too long" on every page; when no short directory exists the
  check is unavailable, never a pass.
- When headless Chrome exits with an error, the accessibility check now writes the browser's exit status and the
  end of its standard error to its own standard error, so the CI log shows why a page could not be rendered.
- Combining the CI test shards now requires complete evidence for every case. Each shard records the options
  that could narrow its run, every collected case and its exit status. The combine and record jobs refuse a shard
  that did not finish cleanly or ran with a deselection, keyword, marker, last-failed, failed-first or
  maximum-failure option, and any collected case without exactly one passed setup, call and teardown in that
  order, as well as a phase of a case that was not collected. The checks report must state pass, check_passed and
  exit code zero for every check, and only the tests may be deferred to the shards. Previously a missing case, a
  missing teardown, swapped phases or a check that contradicted itself could still combine to 100 % coverage.
- The documentation tests can run in parallel. The test that rebuilds the built site in the source checkout now holds an exclusive lock on `.tool-cache/site.lock`, and the tests that link or read that site hold a shared one, so parallel workers no longer see a half-built site; the tests themselves are unchanged. The validation-tooling page no longer gives a count of the required paths, which no check kept equal to the policy (it said 74).

<!-- towncrier release notes start -->

## [0.0.2] - 2026-12-08

### Added

- The README shows the repository's concept DOI badge and says that each release is archived on Zenodo; the concept DOI always resolves to the newest archived release. CITATION.cff declares that DOI, and RELEASING.md says it does not change with a release. The README's non-claims and VALIDATION's limits no longer name a DOI. The documentation check admits exactly the badge image and its doi.org target, each as a whole link value and only while CITATION.cff declares that DOI; every other DOI or doi.org reference, in a link or in visible text, is still refused.
- The package `probantia-registry`, release 0.0.2, at architecture-only maturity. Its one command, `probantia-registry describe`, prints the repository's declared design from the descriptor the package ships: the repository, the lifecycle, no capability and no claim, the planned record schemas, the public remote and the concept DOI. It reads the descriptor strictly and refuses one that says more. The package declares no runtime dependency. The release builds it twice, byte for byte the same, writes its manifest and SBOM, and installs and exercises the wheel and a wheel rebuilt from the source archive outside the checkout; guard mutation covers the package. The publication workflow uploads it with PyPI trusted publishing and PEP 740 attestations after the build is verified. 0.0.1 stays the source archive with its DOI.

### Fixed

- A directory given where the release check or the metadata check expects a file is refused as not regular instead of unavailable: the file type is checked on the opened descriptor before it is read. The release check reads .zenodo.json strictly, refusing duplicate members and non-finite numbers, as it reads the repository descriptor. The metadata check opens each input beneath the root without following a link in any component, so a linked schemas directory is refused.

## [0.0.1] - 2026-12-06

### Added

- Repository foundation at architecture-only maturity: identity and legal texts, governance, architecture and threat model, native documentation, the seven repository validation controls, the single process launcher and seven bounded workflows.
- Seven planned record schemas, declared by name only; none is registered or qualified.
- The README shows the OpenSSF Scorecard badge. It reads the result that the Scorecard workflow publishes from the main branch and links to that result in the Scorecard viewer.
- Release 0.0.1, the foundation release: a source archive of the repository's design and validation tooling, without a package. The repository moves to the release_or_deployment lifecycle. `tools/release_check.py` requires one version in the newest released changelog section, CITATION.cff and .zenodo.json, and a release tag that names the checked-out commit on main; the changelog admits released sections, newest first and none ahead of that version.

### Changed

- The whole development dependency chain moves to its newest compatible versions: babel 2.18.0 → 2.19.0, backrefs 8.0 → 8.3.1, cachecontrol 0.14.4 → 0.15.0, certifi 2026.10.19 → 2026.11.20, chardet 7.6.0 → 7.7.0, charset-normalizer 3.5.2 → 3.5.3, click 8.5.0 → 8.5.1, coverage 7.17.3 → 7.18.0, cyclonedx-bom 9.0.0 → 9.0.2, cyclonedx-python-lib 11.12.0 → 11.14.0, distlib 0.4.3 → 0.4.4, filelock 4.2.1 → 4.3.2, griffelib 2.3.0 → 2.4.1, iniconfig 2.3.0 → 2.3.1, jsonpointer 3.1.1 → 3.12, librt 0.16.0 → 0.17.0, lxml 6.1.3 → 6.2.1, markdown 3.11 → 3.11.4, markdown-it-py 4.2.0 → 4.3.0, markupsafe 3.0.3 → 3.0.4, mkdocs-autorefs 1.4.4 → 1.4.5, mkdocs-material 9.8.1 → 9.8.2, mkdocstrings 1.0.6 → 1.0.8, mkdocstrings-python 2.0.9 → 2.0.11, msgpack 1.2.3 → 1.2.4, mypy-extensions 1.1.0 → 1.2.0, nodeenv 1.11.0 → 1.12.0, packaging 26.3 → 26.4, pip 26.2.1 → 26.3, platformdirs 4.12.2 → 4.14.9, pluggy 1.6.0 → 1.7.0, py-serializable 2.1.0 → 2.2.0, pymdown-extensions 12.1 → 13.1.2, pytest 9.1.1 → 9.2.0, python-dateutil 2.9.0.post0 → 4.0.0, python-discovery 1.6.1 → 1.9.9, pyyaml 6.0.3 → 6.0.4, reuse 6.2.0 → 6.3.0, rpds-py 2026.6.3 → 2026.9.1, ruff 0.16.10 → 0.17.6, stevedore 5.9.1 → 5.10.0, tomli 2.4.1 → 2.5.0, tomlkit 0.15.1 → 0.15.3, types-jsonschema 4.26.0.20260518 → 4.26.0.20261006, types-markdown 3.10.2.20260712 → 3.11.4.20261128, types-pyyaml 6.0.12.20261113 → 6.0.12.20261122, tzdata 2026.4 → 2026.6, uv 0.13.4 → 0.13.12, virtualenv 21.14.13 → 21.15.14, watchdog 6.0.0 → 7.1.1 and zizmor 1.30.1 → 1.33.1. The rejection lock moves coverage 7.17.3 → 7.18.0. Both locks are recompiled from their inputs with the current pins as preferences, the dependency receipt records each moved package, and the CI uv moves with the locked uv (0.13.12).
- The workflows pin astral-sh/setup-uv at v10.4.2, the Scorecard image of ossf/scorecard-action v2.6.0 and the CodeQL bundle 2.27.6; the workflow receipt records each new source, digest and size.
- The Scorecard workflow publishes its result to the OpenSSF Scorecard service, which the Scorecard badge reads. Its one job is the single exception to the read-only workflow rule: it holds an identity token (`id-token: write`) besides `contents: read`, runs on pushes to main and a weekly schedule, has no environment, defaults or run step, and calls the commit-pinned Scorecard action, which fails the run if the service rejects the result. The workflow policy admits exactly that job and refuses its action or an identity token anywhere else. The workflow receipt now names the image tag the pinned action runs, v2.6.0; it had recorded v2.5.0.
- CI runs the tests in four duration-balanced shards beside the repository checks. A plan job assigns every test module to exactly one shard, longest first, from the durations recorded on main. The checks run in their own scope without tests. A combine job states full acceptance only after it verifies that each shard ran exactly its planned modules, each test once, with no failure or skip, and that the shards' raw coverage combines to 100 %. The correctness workflow's jobs are held to an exact contract, and the artifact and cache actions they use have source receipts. Each shard first builds the native documentation site its documentation tests inspect, as the serial preflight's documentation check does before the tests. Locally, make ci still runs the full serial preflight.
- Each test shard's observations open with the interpreter profile: the optimisation level, pytest's assertion mode, the Python and pytest versions and the loaded plugins. The combine job refuses a missing, malformed, optimised, non-rewriting or disagreeing profile and states the common profile with the result. pytest turns its warning about an optimised interpreter into an error, so an optimised run refuses before any test.
- Before this release, the release gates are tightened after an independent debug audit. The preflight runs the release version check. The lifecycle is read from repository-domain.json instead of a constant. A release tag must be annotated, name the checked-out commit and find the tracked files unchanged, and a failing Git read is reported as unavailable. Every changelog release date must be a real calendar date, and an undated section above the released one is refused. The release check and the metadata check read their inputs only as regular files inside a root reached without links. The contributing guide and the validation tooling page no longer describe the local-only profile; they state the inventory policy the published repository enforces: branch main or a detached checkout, and no remote or only origin at the canonical public remote.
