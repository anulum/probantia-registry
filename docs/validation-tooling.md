<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

# Repository validation tooling

The repository-metadata command is implemented. It validates the source-selected local descriptor, exact schema bytes and actual development lock. The source-provenance command is also implemented. A selected native-file bootstrap is also implemented for development executables. Development-dependency alignment is also available. Workflow inspection, documentation inspection, inventory and preflight orchestration are implemented. Their complete integration and qualification remain in progress.

## Development container

`.devcontainer/devcontainer.json` names the Ubuntu 24.04 development-container base image (`mcr.microsoft.com/devcontainers/base`), the release the CI runners use, by digest, with no added features, extensions, mounts or privileges; it gives every command the environment the CI workflows set (the uv cache and link mode, the temporary and hook directories, no bytecode files) plus the interpreter directory, the rejection interpreter and, as the runner does, a temporary directory outside the checkout (`RUNNER_TEMP`), and runs `.devcontainer/setup.sh` once after creation. The script installs uv 0.14.0 from its release archive only after the archive matches the SHA-256 the CI workflow pins, then runs the commands CI runs to prepare its environment: the cache directories, the hash-locked tooling environment for CPython 3.13.18, the rejection fixture for CPython 3.12.16 and the selected native tools. `tests/test_devcontainer.py` keeps the image pin, the uv version and checksum, the environment and those commands equal to the workflow policy's own values, so a change to one without the other fails the tests. The tests check the declared environment; a container is built and `make ci-checks` run inside it when the files change, not in every CI run. The container has no browser, because the browser's sandbox needs privileges the container does not get, so the accessibility tests and with them the full `make ci` need a host with Google Chrome.

## External links

Local links, anchors and assets are checked offline on every change by the documentation check. External web links are checked by `make link-check` and, as `make hosted-link-check`, by the `External documentation links` workflow, which runs weekly and on dispatch, never on a push, so an outside site's outage cannot block a change. The target downloads the lychee 0.25.0 release archive, checks its SHA-256 before unpacking it and the unpacked executable's SHA-256 after, then checks every web link of the tracked Markdown with `lychee.toml`: three bounded retries, a 60-second timeout, at most two requests at a time to any host and one a second to doi.org and pub.orcid.org, private addresses skipped and no link excluded. An ORCID identifier is asked for at ORCID's public record interface, because orcid.org answers automated requests with a challenge page; an identifier without a record still fails. A link that still fails fails the run, with one exception in the workflow that the next section names. A 429 answer counts as reachable, because it says the server limits automated checkers, not that the page is gone. The archive is recorded in the workflow receipt with its digests; lychee is licensed Apache-2.0 OR MIT, and its licence texts are in its repository at the release tag.

## Accessibility

`make accessibility`, also a step of the documentation workflow, checks every page of the built site against WCAG 2.0, 2.1 and 2.2 at levels A and AA with axe-core 4.14.1. `axe.min.js` and its licence file are vendored under `vendor/axe-core-4.14.1/`, byte for byte as the npm archive carries them, so no CI job reaches the npm registry; the workflow receipt records the archive they come from, and the tool refuses an `axe.min.js` whose size or SHA-256 differs from the selected one before any page is rendered. axe-core is MPL-2.0; its licence text is `LICENSES/MPL-2.0.txt`. `tools/check_accessibility.py` adds axe-core and a small runner to each page of a temporary copy of the site, renders the page once in the host's Chrome through the repository's process launcher, with every host name made unresolvable, and reads the result the runner leaves in the dumped page under a mark drawn anew for every check, so the text of a page cannot stand for its result. Any violation, whatever its impact, is refused, and so is a page whose load still asked for a remote resource or whose stylesheet did not load, because axe-core would then judge the browser's defaults instead of the theme; a site without pages is refused. The first page judged is a planted one, with an absent stylesheet and an image without text: a browser that does not report both faults makes the check unavailable before any page of the site. A missing browser, or a page that leaves no result after three runs, is unavailable, never a pass. The not-found page names its assets from the site root, as a server serves it, so the checked copy maps those names onto the site root. The theme's own corrections, found by this check, are added to every page by `tools/documentation_hooks.py`: the footer notice at a readable contrast, links in text underlined, and code blocks wrapped instead of scrolled. The theme loads no web fonts, so no page asks a font service for anything. The check runs where a browser is: the documentation workflow and the `make accessibility` target. It is not part of the preflight, because the development container carries no browser. The tests of the tool drive it with the installed Chrome as well, on a page made for each result.

## Available commands

Run from the repository root using its selected development environment:

    make metadata
    make source-provenance
    make docs
    make licence
    make native-tools
    make native-tools-check
    make dependencies
    make accessibility
    make link-check
    make hosted-link-check
    make style
    make api-diff
    make discipline
    make packaging
    make package-tests
    make benchmarks
    make semgrep
    make container-recipe

The metadata command is also directly available:

    .venv/bin/python tools/check_repository_metadata.py --root . --json

The fixed inputs are repository-domain.json, schemas/repository-domain.schema.json and requirements-dev.txt, and for the software metadata pyproject.toml, CITATION.cff and codemeta.json, which must equal its selection from them. Each read is bounded to one MiB. The expected project, owner, lifecycle, implemented capabilities, empty claim population, planned schema names and complete toolchain/profile tuple are selected by maintained source. Supplied fields or a substituted schema cannot choose another policy. The command reads no generated capability inventory and never rewrites an input. Its finite descriptor selection is enforced by maintained source without loading a received schema or requiring a runtime schema plugin. It also checks the actual executing interpreter against the selected final Python version; a declared matching version cannot qualify a different runtime.

A planned schema name is a declaration, not registration or support. This local governance schema is not a scientific evidence format. Metadata success does not qualify the installed environment, records, rosters, current trust, projections or downstream consumers.

## Results and failures

The JSON report contains gate, scope, status and reasons. Located reasons contain authored codes and fixed repository-relative names, without echoing input contents or private paths. The same inputs produce byte-stable diagnostics.

| Exit | Meaning |
| --- | --- |
| 0 | The named complete metadata check passed |
| 2 | Supplied metadata, its limits or the actual lock is refused |
| 3 | Required input or report output is unavailable |
| 4 | Invocation or selected schema configuration is invalid |

Multiple input failures remain visible. Configuration takes precedence over availability, which takes precedence over refusal. An unavailable report destination cannot return success; output failure retains a prior configuration failure. Help is a separate informational operation and does not validate metadata.

The metadata, source-provenance, workflow and native-bootstrap APIs reject
NUL-containing or invalid UTF-8 root names with the fixed invalid_root
invocation diagnosis and exit 4. The native bootstrap report distinguishes
refused, unavailable and invalid outcomes consistently with its exit code,
so a missing native input retains its unavailable classification through
the preflight boundary.

The make docs and make licence targets invoke actual strict documentation rendering and native REUSE checking. Their scopes do not substitute for the remaining project-owned controls or complete foundation acceptance.

## Source provenance

The source-provenance API and command inspect the actual caller-selected public source tree. They check native seven-field headers, Markdown comment wrapping, the project notice, one consistent enclosing-file licence declaration and exact JSON sidecars. The two copyright lines of a header end with the same year, any one from 2026 to the present year in UTC, because a file keeps the year of its last change; the records of a sidecar state the year of its header. JSON parsing rejects duplicate members, nonfinite constants and invalid Unicode while preserving finite large numbers and nested component licences. Each JSON sidecar needs both canonical copyright records exactly once; additional distinct publisher notices remain unchanged.

Source selects the exact original licence texts, branding and REUSE recipe. An alternative annotation cannot qualify changed original bytes. Other source formats need an explicit maintained policy; unknown formats, links, missing originals and unsupported attribution refuse. This initial source cohort has a 512-entry limit and a four-MiB limit per regular source. Fixed cache/build directories and ignored private documentation are outside this named cohort. Actual Git-index/private-publication inspection, complete required-tree checks, installed dependency provenance and native REUSE are separate gates. No metadata, inventory or domain acceptance is implied.

Run make source-provenance or:

    .venv/bin/python tools/check_source_provenance.py --root . --json

Its report uses the same gate/scope/status/reasons structure and 4>3>2>0 precedence described above, with gate source_provenance. It never writes source inputs and retains all located diagnoses in deterministic order. It has no native subprocess or network fallback.

## Rejection-test runtime

The dedicated metadata tests exercise a genuinely different Python interpreter as well as the selected tooling interpreter. Provide python3.12 with coverage, or set PROBANTIA_REGISTRY_REJECTION_PYTHON to its actual executable. Absence or an incorrectly selected interpreter fails this test; it is never skipped. This is a test fixture for environment refusal, not a supported replacement for the selected tooling runtime. Native source-provenance tests use the complete actual maintained source cohort and public file/API/CLI boundaries.

## Local commit hooks

The local pre-commit configuration runs native Ruff and NumPy docstrings, format checking, strict mypy, the metadata and source-provenance commands, REUSE and strict API documentation. It also runs native Bandit on maintained tooling and Gitleaks on the actual staged source. These checks cover the named current source surfaces; they do not qualify absent project controls, hosted automation or domain results.

## Style checks

`make style` runs ShellCheck over every tracked shell script (`make shell-check`, with the optional checks that concern behaviour), typos over every tracked file, yamllint over the YAML files, pymarkdown over the Markdown documents, Vale with the house prose style over the same documents and toml-sort over the TOML files, and builds a draft changelog from the fragments. The preflight runs it, and the same checks run as commit hooks on the changed files. Their configuration is in pyproject.toml, .yamllint.yml and .vale.ini. The house prose style refuses self-praise and American spellings and ignores code.

## Discipline checks

`make discipline` holds the package to eight disciplines, and the preflight runs it. No function of the package has a McCabe complexity above 10; the recorded ceiling of the tools and tests is 30 and may only fall. basedpyright checks the package's types in strict mode beside mypy. import-linter holds the modules to one direction of imports, and a module that no layer names is refused. deptry compares the imports with the declared dependencies. pydoclint compares every docstring with its signature; the CI runs it as its own step too. The documented examples of the package and of the tutorial run as tests. The tests that import the package run under typeguard, which checks every annotated call, result and assignment of the package. The settings are in pyproject.toml, and a test holds every lane to a planted violation.

The test suite runs in random order. pytest prints the seed, and `--randomly-seed=<seed>` repeats an order. It runs without typeguard, because typeguard rewrites the code and the rewritten lines hide branches from the coverage. A warning in a test is an error. `tests/test_properties.py` holds the strict JSON reader and its canonical form to generated values, with the standard library's encoder as the oracle.

The last lane writes vulture's dead-code report. A finding never fails it and never removes anything, because unused code can be unfinished wiring; a person decides about each one. Reviewed on 22 December 2026, none of the findings is dead code: the HTML parser calls three methods of the documentation check, pytest calls five functions of the shard recorder and reads `pytest_plugins` in two test modules, the tar writer reads `linkname`, and three fields of the dependency report are written out with the whole record.

::: dead_code_report

## Packaging checks

`make packaging`, also the preflight check `packaging`, reads the package the way an index and an installer do. validate-pyproject holds the project table to its schemas and every classifier to the published list. The package is then built offline from the Git index into `.tool-cache/packaging`: twine renders the long description the way PyPI does, and check-wheel-contents looks for misplaced, duplicate or foreign files in the wheel. `make dist` runs the last two on the release files as well. A test holds each of the three tools to a planted error.

## Changelog fragments

Each user-visible change adds a fragment to `changelog.d`. Fragments come and go with every change, so the tree and index checks admit them by the form of their name instead of by a list. A fragment has the source header of every Markdown file and then its entry's text; the source check refuses one without the header or without text. The documentation check inspects fragments like the root documents, and the secret scan and the source inventory include them. `make changelog VERSION=X.Y.Z` compiles them with towncrier and leaves their headers out, and a release tag is refused while one is left.

## Commit subject

The commit-msg hook conventional-subject runs tools/check_commit_subject.py on the message Git is about to record. The first line must start with a Conventional Commits type (build, chore, ci, docs, feat, fix, perf, refactor, revert, security, style or test), an optional scope and an optional breaking-change mark, then a colon and a space. The pattern is in .pre-commit-config.yaml. The check reports a fixed reason and never echoes the message.

::: check_commit_subject

## Semgrep

`make semgrep`, the first of the two commands of the Semgrep workflow, runs the local rules in .semgrep.yml: no shell subprocess, no eval or exec, no unsafe YAML load, no pickle, no racy temporary name and no os.system. It first tests every rule on a planted violation, then requires no finding in any tracked Python file and that Semgrep really scanned each of them. The version that Semgrep reports must be the one that workflow-provenance.json records for the image. Semgrep runs in its container, selected by digest, without network, with a read-only file system and read-only inputs. It needs Docker, so it is not part of the preflight.

## Proofs

`make proofs`, the only command of the Proofs workflow, builds the statements that [What is proved](proofs.md) names, with a pinned release of Lean. It ends with an error for a warning, an unfinished proof, a proof that rests on an axiom outside Lean's own library, a finished term that Lean's checker refuses, and a case that the proved functions answer otherwise than `tests/proved_cases.json`. The tests give the same cases to the package. The build unpacks to about 3.5 GB, so it is not part of the preflight.

## Source analysis

The source-analysis workflow runs CodeQL, from a bundle selected by digest, over `src`, `tools`, `tests` and `benchmarks`. The analysis itself ends successfully whatever it finds, and also when it could not parse a file. Its last step therefore reads the report and decides: any result fails the job, and so do a file the analysis could not read, a maintained Python file it does not name, and a report that is absent, broken or without rules. The verdict names rule, path and line and repeats no message. The findings are not uploaded, because the repository's default CodeQL setup already publishes its own.

::: analysis_report

## External link report

The funding page `buymeacoffee.com/anulum` answers readers and refuses some of GitHub's machines with 403, although the link is right. `make hosted-link-check` therefore asks for every link as `make link-check` does, writes the answers to a report and judges it: a 403 of exactly that page is named as not verified and does not fail the run. Every other failed link does, and so does any other failure of that page, such as a 404, a server error or a time-out, and a report that is absent, broken or incomplete. `make link-check` makes no exception.

`make hosted-link-check` also opens the published documentation as a visitor does. It asks for the start page and for the folder of this version, both taken from `pyproject.toml`, and for every page their links name. A start page or a version that is not published fails the run.

::: link_report

## Dependency review

On a pull request the dependency review compares the dependency graph with that of the base and fails on a known vulnerability of any severity. It posts no comment and holds only read access.

## Native metadata API

::: check_repository_metadata

## Native source-provenance API

::: check_source_provenance

## Selected native tool files

The native-tools target downloads exact official Linux x86-64 Actionlint, Gitleaks, ShellCheck and Vale archives, and the osv-scanner executable with its licence from the release commit, into the repository cache, checks their selected digests, then installs only their named executable and original licence files. A download that meets a short failure of its server (a time-out or one of the statuses 408, 429, 500, 502, 503 and 504) is repeated up to five times, and curl plans no further try once four minutes have passed since the first one began; an absent file and a changed digest fail at once. The Python bootstrap itself makes no network requests and executes no binary. Its selected receipt and expected sizes/hashes are maintained source; a received receipt cannot select a new policy. Existing changed files and any linked path refuse instead of being overwritten. Default native-tools-check is read-only. Download and file identity are separate from reproducible-build, audit findings or hosted qualification.

The local commit hook verifies selected native file identity before the native Gitleaks hook uses the repository-local executable. The original upstream licence texts (MIT for Actionlint, Gitleaks and Vale, GPL-3.0 for ShellCheck, Apache-2.0 for osv-scanner) are retained next to their installed files. Exact source references and artifact digests are in native-tool-provenance.json. Run make native-tools before the first hook/test invocation in a new checkout; the tool-specific tests use the actual downloads and execute the installed version commands. Missing inputs fail instead of being skipped.

The installer report uses gate native_tools and scope selected_native_files, with operation install or verify, status and all authored reasons. It follows the documented 4>3>2>0 exit precedence. Installation may create missing selected files; it preserves every existing file and reports output failures. Verification writes nothing. Neither operation asserts numerical, hardware, security-audit or hosted CI acceptance.

::: bootstrap_native_tools

## OSV audit of the locks

make dependency-audits runs pip-audit on every hash-locked requirement file, then tools/osv_audit.py, which runs the selected osv-scanner on each of them against the OSV database. The Make target verifies the installed scanner's file identity before either audit. The scanner reads no ignore list: its configuration is replaced by an empty one, transitive resolution is off, and an osv-scanner.toml in the repository root is refused before any scan. The audit passes only when the scanner parsed exactly the packages the lock pins, by normalised name and version, and reported no known vulnerability. A vulnerability is refused with the package and its identifiers; a scanner that fails, including for lack of network, is unavailable, never a pass. The report uses gate osv_audit and scope hash_pinned_locks with the 4>3>2>0 exit precedence. The tests run the installed scanner offline, with one published advisory as its database: it must read every pinned package of every lock and find the version the advisory names, and every refusal is reached from a report it wrote.

::: osv_audit

## The tool environment

Every make target, hook and maintained command runs its tools from one virtual environment. It is .venv in the checkout unless the PROJECT_ENVIRONMENT variable names another one; a relative value is read from the checkout root. One environment may serve several checkouts that pin the same development lock, because make dependencies still compares the installed metadata of the environment it runs in with the lock of its own checkout and refuses a difference. The workflows and the development container leave the variable unset and build .venv from the lock.

::: project_environment

## Exports of the development lock

requirements-dev.in and its hash lock requirements-dev.txt are what every environment is built from. Two exports serve other installers: the dependency group `dev` in pyproject.toml, which names the same direct inputs, and pylock.dev.toml, the same selection as a PEP 751 lock. `tests/test_development_lock_export.py` refuses an export with another project, version or file than the hash lock admits.

## Development dependency alignment

Development installation uses requirements-dev.txt both as the runtime lock and as isolated build constraints. This selects the hash-locked poetry-core backend for REUSE source builds. An isolated build with an incorrect backend artifact hash must refuse, even if the backend version matches. Cached installation and a fresh source build remain distinct evidence; neither proves bit-for-bit reproducibility of every installed payload.

Run make dependencies or .venv/bin/python tools/check_dependency_alignment.py --root . --json. The check first selects dependency-provenance.json by a digest in maintained source. That receipt records all 44 direct inputs, the complete 161-package reachable graph, original artifact identifiers and hashes, original installed METADATA digests, raw requirements, active extras and licence declarations. Each selected original artifact hash occurs in its package's actual lock block. The selected graph's active version requirements and extras closure were evaluated independently of the runtime checker. REUSE's selected source archive and locally built wheel metadata are recorded separately. One of the direct inputs, `probantia-admission`, is what the package needs at run time.

The command compares selected direct/hash locks, rejection-test lock, hooks, Make configuration, Python settings, native provenance and workflow inputs with maintained digests. It checks the actual executing interpreter, requires a virtual environment, compares every installed METADATA file, refuses unselected distribution metadata and requires the selected console files to exist and be executable. It also runs the read-only native-file verifier. Each input read is bounded to two MiB; the actual site-directory scan is bounded to 4096 entries. Source and metadata links, missing inputs and unsupported changes refuse with located fixed diagnostics. Received metadata cannot choose another path, policy, executable or error message.

Its report uses gate dependency_alignment and scope selected_tooling_inputs_and_installed_metadata, with the same 4>3>2>0 precedence. It performs no installation, network request or subprocess. Matching installed metadata does not prove every installed payload byte or command behaviour. This check does not grant vulnerability, hosted workflow, numerical or whole-foundation qualification. The workflow files and remaining workflow commands are still being integrated. The dedicated tests install the actual lock offline through uv into a disposable hard-linked environment, run uv's independent graph check, and exercise real API/CLI/file/environment refusals.

::: check_dependency_alignment

## Source and rendered documentation

The documentation hook and make docs first inspect the selected renderer configuration and publication metadata, then run the actual strict native MkDocs build. Only a successful build proceeds to .venv/bin/python tools/check_documentation.py --root . --json. A renderer failure stops the Make/hook chain. The configuration-only CLI operation reports its separate selected_documentation_configuration scope and does not inspect HTML. The full inspection API itself is read-only: it checks the existing native artifact against source and reports builder_execution_attested as false. A direct inspection result cannot attest who produced an artifact or whether a build command ran.

The initial-scaffold policy selects the renderer configuration and publication metadata, inspects all root Markdown pages and public documentation, and verifies actual generated pages, visible content, source headings, API references, local links, anchors and assets. Known private identifiers, private paths, visible attribution headers, unsupported release/install commands, shields badge images other than the three exact support badges (GitHub Sponsors, Buy Me a Coffee and the AGPL licence), and DOI claims refuse. The one exception is the repository's own concept DOI, once `CITATION.cff` declares it: the README's DOI badge image and its doi.org target are admitted, each only as a whole link value. Any other DOI or doi.org reference, and the DOI in visible text, still refuse. Native comments retain the original source headers. Local link targets stay within their source or rendered tree; private paths and links refuse. External URLs are parsed but not fetched or qualified. Each input is bounded to two MiB, and the combined inspected Markdown/HTML cohort to sixteen MiB; source and rendered trees have explicit entry limits. No domain capability, hosted status or publication authority follows from documentation inspection.

The public API returns fixed located diagnostics with the same 4>3>2>0 precedence. It never dynamically imports an API target or runs a builder. Actual Python API rendering remains with the configured native MkDocs/mkdocstrings builder.

For every documented module, inspection parses its actual bounded Python source without importing it. Every public top-level function or class and every public method or property defined directly on those classes must have its own native HTML target. Private definitions and imported aliases are outside this definition inventory. A module heading and valid remaining links cannot qualify missing public targets. Changed public names need a fresh native build; invalid or unavailable source cannot inherit an older artifact. This verifies API presence and navigation, alongside the documented source contract and behavioural tests; it does not prove that prose is semantically correct.

::: check_documentation

::: documentation_html

::: documentation_policy

The native renderer includes the original contribution, conduct, governance,
contributor, support, security and validation policies through its fixed file
hook. These are the root source files, without generated Markdown copies. The
selected hook is checked before the build; unavailable or linked policies and
colliding routes stop the renderer. Final inspection requires the actual policy
HTML, and the text of its article must be the text of the original source,
so stale or missing policy pages cannot inherit a passing source inspection.

After every build the same hook writes llms.txt into the site: the site name,
its description and every navigation page as a Markdown link to its built
route. It is generated from the configuration, so it cannot drift from the site.

::: documentation_hooks

## Capability inventory

Run make inventory, or invoke the read-only default:

    .venv/bin/python tools/check_repository_inventory.py --root . --mode verify --json

Generate to an exclusive new caller-chosen output:

    .venv/bin/python tools/check_repository_inventory.py --root . --mode generate --output NEW_OUTPUT_PATH --json

Generation first validates the actual selected metadata inputs. It creates exactly the repository identity, lifecycle state, the implemented capabilities with their qualified schemas, an empty claims array and the raw descriptor digest. It needs neither a previous inventory nor a complete required tree. A planned schema name does not become qualified. The output has no self-digest, and its attribution sidecar is authored separately. Publication uses a same-directory temporary regular file and an exclusive hard link; existing files, directories and links are preserved. This is atomic exclusive creation, without a durability or concurrent-source-snapshot guarantee.

Verification independently checks the received inventory against actual metadata and source-selected policy. It checks every required path, actual file kinds, a bounded public source cohort, forbidden actual state, links, unexpected/generated material, source-size limits and actual native Git root/branch/remotes/index/private-ignore behaviour. Exact source-selected ignore, file-attribute and update configuration complements the finite native probes; a filename-specific private exception cannot select a weaker policy. The published repository accepts main, including an unborn main, or a detached HEAD as in a hosted pull-request checkout; any other named branch is refused. It accepts no remote, or exactly one remote named origin at its canonical public remote, <https://github.com/anulum/probantia-registry>, with or without the .git suffix; any other remote, URL or second remote is refused. Cache contents and ignored private documentation are outside the source cohort, after their enclosing paths are checked for links. Git must be available at /usr/bin/git on the selected Linux tooling platform. This does not qualify Git's build, history, remote transport or hosted settings.

Each source is limited to four MiB and the inspected tree to 512 entries. Git queries have finite direct-child deadlines and a one-MiB completed-output limit. Source identity, attribution, rendered documentation, dependency alignment and domain acceptance remain separate checks. Generated diagnostics use the documented 4>3>2>0 meanings, with distinct generation and verification scopes.

::: check_repository_inventory

::: repository_policy

::: repository_tree

::: repository_git

## Capability grounding

The inventory check grounds each declared capability in tracked files without importing repository code: its module under `src`, the public names that module defines and exports, the schemas the repository hosts, its test modules, its heading in Validation and source in its coverage scope.

::: capability_grounding

## Installed-artefact boundary

The wheel is built offline with the hash-locked backend, installed into a fresh environment outside the checkout without an index, and exercised there. The packages that it needs at run time are installed beside it from their pinned wheels, and the installer then checks that nothing is missing. Each check runs in an isolated interpreter whose working directory is outside the checkout, and proves that the package came from the installed location. The wheel's members, metadata and record must match the project, its package files must be those of the checkout byte for byte, and the packages that it asks for must be the ones that the project declares. The installed exports and commands must match the declared capability.

::: wheel_boundary

## Runtime dependencies

A package that this one needs at run time is declared in `pyproject.toml` with the versions that it accepts, the lowest one included. Other forms are refused, because the metadata, the package SBOM and the installation check would not carry them: an extra, an environment marker, a direct address and an optional dependency. `pylock.dev.toml` must pin each one to exactly one wheel for every platform from the Python Package Index, in a version inside the declared range. `make runtime-wheels` downloads these wheels into `.tool-cache/runtime-wheels` and compares each with its pinned digest; the targets that install the built wheel do this first. The descriptor names the same packages. This package needs `probantia-admission`, whose records it stores.

::: runtime_dependencies

## Reproducible wheel

Two exports of the files in the Git index, at different paths and with shifted modification times, must build byte-identical wheels with a fixed build date. The claim covers this pure-Python wheel for this interpreter and platform only.

::: repro_build

## Guard mutation

A guard is an `if` whose body leaves the normal path. Every guard of the package is removed, flipped at its comparison boundary, swapped between `and` and `or`, and moved by one in its integer literals. Every other decision is weakened as well: a comparison, an `and` or `or`, a `not`, both sides of a conditional expression, the filter of a comprehension and an `if` that does not leave. Each mutant runs the module's tests in its own copy outside the checkout; modules, tests and expectations all come from the Git index. A package module without expectations must have no decision. Only a test failure kills a mutant; a survivor, an error, a timeout, an empty run or guards or a number of other decisions that differ from the hand-written expectations fail the gate. An equivalent mutant needs a reviewed allowlist entry.

::: guard_mutation

## Preflight orchestration

The full command is intended for CI or an explicitly reserved pre-push environment:

    .venv/bin/python tools/preflight.py --root . --profile local-scaffold --json

Focused diagnosis runs only maintained named checks:

    .venv/bin/python tools/preflight.py --root . --only repository-metadata --json

Every omitted check remains not_run, so focused diagnosis refuses complete preflight acceptance even when its selected child passes. The first actual failure stops further launches and retains every required successor. No received artifact chooses a program, argument vector or more permissive policy. JSON guards must return matching gate/status/reasons and exit semantics; native tools retain their actual exit. Child output is kept in temporary cache files and never echoed to callers. Completed output has a one-MiB limit per stream; this is not a live output-volume or system-wide resource ceiling. Direct children have finite deadlines and are reaped; descendant ownership remains with each launched tool.

Every direct child, whether a preflight check or a Git query, is launched by one module, command_runner. The installed package cannot use it, so its check of a history has a launcher of its own, `probantia_registry._git`, for one program at a fixed path. command_runner takes only source-selected argument vectors, uses no shell and reports a failure to start or a timeout as one exception class without native error text. It is the only maintained tool that imports the standard process module, and its two documented scanner exceptions and the two of the package's launcher are the repository's only ones.

::: command_runner

Every maintained command starts in one function, `run_main`. When standard output is closed or refuses the report, the process ends with 3, or with 4 for an invalid invocation, and never with an exit code of the interpreter.

::: process_exit

The maintained chain includes the seven repository controls, native file identity, lint/format/strict types, REUSE, strict native documentation, the style, discipline and packaging checks, Bandit, Gitleaks, Actionlint, offline Zizmor, both hash-locked vulnerability audits (pip-audit and osv-scanner on each lock), the installed-environment CycloneDX inventory and infrastructure tests. The secret scanner receives a temporary projection of the source-selected public files, excluding private docs and caches; its actual findings remain blocking. The two Python locks are audited in full without resolution or production-only filtering. The software inventories describe the actual installed tooling environment through CycloneDX and the native REUSE source cohort through SPDX, including actual source checksums and declared licences. Both source scanners consume a temporary projection containing only source-selected public inputs, so private documentation is excluded independently of native Git ignore handling. The source-spdx auxiliary command writes only its fixed cache artifact, refuses linked outputs and reports only this native source-inventory operation. The source SPDX excludes attribution sidecars, licence texts and the REUSE annotation recipe; it does not claim to inventory those ancillary bytes. Package source-artifact hashes and licence provenance are separately retained in dependency-provenance.json. The chain also builds the package's wheel, exercises an installed copy and compares two builds; those checks have their own sections above.

Make ci invokes the full preflight; make hook-check invokes the real configured hooks; make source-audit runs named source/workflow/native/static/lock checks; make sbom generates the actual environment CycloneDX inventory and source SPDX inventory. These commands do not establish hosted execution, all-file SBOM coverage, independent review or domain qualification. Hosted use follows the same inventory policy: branch main or a detached checkout, and either no remote or exactly one remote named origin at the canonical public remote.

No recipe hands `COVERAGE_RCFILE`, `PYTEST_ADDOPTS` or `SHELLCHECK_OPTS` on to a tool: a value set for other work could leave out a failing test, a line without coverage or a finding.

::: preflight

Run a single named check as its own scoped operation with .venv/bin/python tools/preflight_checks.py --root . --check repository-metadata --json. Its single_named_infrastructure_check scope can pass only that command and never clears the full preflight.

::: preflight_checks

## Sharded CI correctness

Locally, make ci runs the full serial preflight; its tests check runs the complete suite in one process. A check
that has not ended after two hours is stopped as unavailable; the limit is there for one that hangs, not to
measure the speed of the machine. In CI the same work is split so that the slowest part sets the wall time instead
of the sum:

- the shard plan job lists every test module under tests and assigns each to exactly one of four shards, longest
  first, using the module durations recorded from the last successful run on main (a module without a record
  weighs the median, and without any record the plan is a deterministic round robin);
- the repository checks job runs every preflight check except tests, in the full_preflight_without_tests scope,
  which never clears the preflight on its own;
- each test shard first builds the native documentation site that the documentation tests inspect, as the serial
  preflight's documentation check does before its tests, then runs exactly its planned modules under coverage and
  records every test phase with the file that defines the test; its observations open with the interpreter
  profile (optimisation level, pytest's assertion mode, Python and pytest versions and loaded plugins), then
  state the options that could narrow the run and every collected case, and close with the session's exit
  status; an optimised interpreter is refused before any test, because pytest turns its configuration warning
  into an error;
- the combine job states full acceptance only after it verifies the evidence: the checks report passed in the
  sharded scope, each check stating pass, check_passed and exit code zero and only tests deferred to the
  shards; every shard finished with exit status zero, ran without a deselection, keyword, marker, last-failed,
  failed-first or maximum-failure option, observed exactly its planned modules and collected no case outside its
  batch; every collected case has exactly one passed setup, call and teardown, in that order, and no phase is
  reported for a case that was not collected; every shard ran under the same normal profile (no optimisation,
  assertion rewriting); and the raw coverage data of all shards combines to 100 %;
- on pushes to main a record job folds the verified durations into the timing record for the next plan;
- on pushes to main a coverage job shows the combined coverage on Codecov.

The combine job accepts the shard reports of one attempt only. When a shard fails for a reason outside the change,
such as a server that does not answer, repeat the whole run: a repeated shard alone leaves the other reports in the
earlier attempt, and the combine job refuses the set.

The coverage job decides nothing. The combine job measures the coverage and refuses less than 100 %; the coverage
job sends the same report, as LCOV with paths from the repository root, to Codecov. The required result does not
wait for it; when it fails, the run is red and is repeated. It proves itself with the identity GitHub gives
the workflow, so the repository stores no token. Of this repository it runs only the recipe that fetches the uploader
from its GitHub release by digest (`make coverage-uploader`), and it installs no package. `codecov.yml` switches off
Codecov's statuses, comments and annotations.

The plan warns when its projected slowest shard exceeds the target, naming the shard count that would fit and any
module that exceeds the target on its own. Timing data only orders the assignment; it never adds, drops or selects
a module.

::: ci_shards

::: shard_observations

## Release gates

A release is admitted only when `repository-domain.json` declares the `release_or_deployment` lifecycle. `tools/release_check.py` requires one version in `pyproject.toml`, the package `__version__`, the first released changelog section (dated with a real calendar date), `CITATION.cff`, `.zenodo.json`, `codemeta.json` and the tag; the preflight runs this version check as `release-version`. It requires the run's ref to be an annotated tag that names the checked-out commit on `main` with the tracked files unchanged, and the distribution to be exactly the source archive and the wheel named for the version. `make dist` refuses an existing release directory, builds both twice from two exports of the Git index (the second with moved file times) and requires byte-identical results before it writes `SHA256SUMS`; then the wheel boundary installs and exercises the built wheel and a wheel rebuilt from the source archive. The checks read their inputs only as regular files, never through a link, and a repository file also not below a linked folder. The `Package publication` workflow calls `release-build.yml` on the tag and then publishes; both are held to exact contracts. Only the publish job runs in the `pypi` environment, and it uploads exactly the files the manifest names. These checks do not establish PyPI's acceptance of an upload, which is verified after publication. See [Releasing](https://github.com/anulum/probantia-registry/blob/main/RELEASING.md).

::: release_check

## Release assets

`make dist` also writes the package SBOM, `.tool-cache/release/assets/probantia_registry-<version>.cdx.json`, with `tools/release_assets.py sbom`. It is CycloneDX 1.6, built only from `pyproject.toml`, `pylock.dev.toml` and the manifest-verified distribution files: the package with its licence, each distribution file with its SHA-256, and each package that it needs at run time with the version and the digest of the pinned wheel. It carries no timestamp, and its serial number is derived from the file digests, so every build of the same tag writes the same bytes. It is validated against the CycloneDX 1.6 schema before it is written, and a runtime dependency in a form that it would not describe, such as an optional one, is refused. `tools/release_assets.py provenance` checks the PEP 740 provenance that PyPI serves for each published file. Each file needs exactly one attestation bundle from this repository's `publish.yml` in the `pypi` environment, naming exactly that file and its SHA-256 under PyPI's publish predicate. PyPI verified each signature against the trusted publisher at upload; the check binds what PyPI serves to the exact files and publisher and does not repeat the Sigstore verification.

::: release_assets

## Release statements

`make release-statements` writes two more files beside the SBOM of `make dist`. `probantia_registry-<version>.cle.json` is the lifecycle document in the form of ECMA-428: the version is released at the time of its commit, and every earlier version is out of support from then on, as `SECURITY.md` says. It is checked against the standard's published schema, which the command fetches once and compares with its digest. `probantia_registry-<version>.vex.cdx.json` states the known vulnerabilities of the release in the VEX form of CycloneDX 1.6 and refers to the SBOM. Its source is `vulnerability-analyses.json`: each analysis names the report, a CVSS v4.0 vector with its severity, an SSVC decision, the state and the reason. A state in which a release may not go out refuses. An empty list means that the maintainers know of no vulnerability at the time of the release.

::: release_statements

## Release build

The `Package publication` workflow calls `release-build.yml` at one full commit id, so the signed provenance names the exact build definition. A change of that file therefore lands first, and the pin follows it in the next commit; `make release-tag` refuses a release whose pin was left behind. It has three jobs. The first builds the tag twice with `make dist` and writes the statements. The second checks the tag out on another machine, builds it with an isolated build environment instead of the make targets and requires the same files with the same bytes; the digests stay as an artefact of the run. If they differ, the job fails and diffoscope, from `requirements-diffoscope.txt`, explains the difference. The third job signs the build provenance of every file. It alone has an identity token, and it runs no code of the repository. These jobs run for a release only, so before the first one they are held to their contracts and not yet observed on a hosted machine.

::: release_workflow_rules

## Software metadata

`codemeta.json` describes the software in CodeMeta 2.0. It is never written by hand: `python tools/codemeta.py write` selects it from `pyproject.toml` (the version, the description, the licence, the supported Python range, the runtime dependencies, the project links and any declared keywords), `CITATION.cff` (the name, the release date, the concept DOI and the authors) and the descriptor (the evidence maturity, which sets the development status, and the public remote, which the repository link must equal). A term no committed input states is omitted. A runtime dependency in a form that is not described, an evidence maturity without a development status, a repository link other than the public remote and a citation version other than the project version are refused. The repository-metadata check requires the committed file to equal this selection byte for byte, and the release gates read its version as one of the release surfaces.

::: codemeta

## Public API

`make api-diff`, also the preflight check `api-diff` and a step of its own in the CI validation job, compares the package's public API with the newest `vX.Y.Z` release tag. It reads the tag's `src` tree with git, unpacks it into a temporary directory (only directories and regular files below `src`), and analyses both trees statically with griffe, so no released code is imported or run. Every breaking change griffe finds is listed by kind and object. A breaking change is refused unless the declared version, read through the release check, raises the minor version (before 1.0) or the major version (from 1.0) against that release. A checkout without release tags, or without git, is unavailable, never a pass. A release without a package has no public API; the report then says `compared: false`. The newest release, 0.0.1, is such a release.

::: api_diff

## Documentation site

The workflow `pages.yml` runs for every push to main and adds this documentation to the branch `gh-pages`, which GitHub Pages serves at <https://anulum.github.io/probantia-registry/>. `make site` builds it with mike as the site of the declared minor version on top of the branch `gh-pages`, so the pages of earlier versions stay, and `latest` is always a copy of the newest one. The target pushes nothing; it leaves the branch as a git bundle.

The build job reads the repository and installs the locked tools. The publish job may write to the repository, so it has no checkout and no tools: it receives the bundle, runs git and pushes `gh-pages` as a fast-forward, which cannot remove a published version. A test runs that same command against a local remote and sees a branch that would lose a version refused.

Every page repeats the reservation of text and data mining from `NOTICE.md` as a `meta` element.

::: site_workflow_rules

## Package compatibility

`make package-tests` builds the wheel, installs it into an environment of its own and runs the package's tests there, so they meet the installed files and not the checkout. Every test file that needs only the package and the test tools installed beside it belongs to them, and a test refuses a list that leaves one out. `PACKAGE_PYTHON` chooses the interpreter, by default the one of the checkout's environment. `PACKAGE_LANE` chooses the versions installed beside it: `locked` takes those of the development lock, `lowest` the lowest ones the package admits, and `newest` the newest released ones. The package has no dependencies today, so the lowest lane shows that it needs nothing but the interpreter and will matter with the first dependency.

For every push to main the workflow `compatibility.yml` runs the lowest lane on the oldest supported CPython, and the locked lane on ARM64 and on CPython 3.14.11 and 3.15.3. Once a week it also runs the newest lane, on the selected CPython and on the next one while that is in pre-release, today 3.16.0a3. These weekly runs are outside the lock on purpose: a failure there announces a coming incompatibility and says nothing about the pinned state.

## Timing report

`make benchmarks` times the strict JSON reader and the canonical writer beside the standard library's on three fixed documents, and on three fixed stores the check of the whole beside reading the same files and computing their digests, and a question beside reading the same records and following the same edges; it makes the records of three fixed drafts beside computing the same digests in the order that the draft has, and writes `.tool-cache/reports/benchmarks.json`. The report has the percentiles of each row, the mean with its standard uncertainty, the median of every round and the facts needed to read them: the command, the commit, the processors, the load, the frequency governor, the hardware and the versions. The strict reader refuses more than the standard library does, and the check of a store, which every question begins with, also holds every record to its form and the records against each other, so a row shows the cost of these checks and compares no products. The machine is never isolated, and the report says so. The workflow `benchmarks.yml` keeps one report a week as an artefact. This documentation publishes no figure.

::: measure

## Fuzzing

The workflow `fuzzing.yml` gives the readers of documents what the engine makes, for twenty minutes a week. One fuzzer holds the strict JSON reader: every document must be refused by name, or its value must have a canonical form that reads back as itself and, for ASCII text, equals the output of an independent encoder. The other holds the reader of drafts: every draft must be refused by name, or it must give the same records when the members of all its objects are turned round, and each record must read back as itself. It starts from the drafts of the wheel check. Any other exception is a finding and fails the run. ClusterFuzzLite builds both fuzzers in the image of `.clusterfuzzlite/Dockerfile`, runs them and keeps the documents that reached new code for the next run. Its own actions name their images by a moving tag, so the workflow starts the same images by digest.

The checks are `tools/fuzz_checks.py`. The tests run them on the documents worth keeping. The engine, Atheris, exists for x86-64 Linux only and is not part of the development environment: `requirements-fuzz.txt` is its own lock, which the dependency audits read as well and which also pins, as the development lock does, each package that this one needs at run time, and its launchers are written in `.clusterfuzzlite/build.sh`. `make container-recipe`, the second command of the Semgrep workflow, lints the Dockerfile with hadolint, which also runs in a container selected by digest. The image is never published.

::: fuzz_checks

## Journeys

`tests/test_user_journeys.py` follows the repository's own instructions from end to end, in new environments and in clones outside the checkout. Commands are read from the documents and not repeated in the test, so an instruction that no longer works fails it.

- **A reader** runs the installation commands of the tutorial, from the checkout and without the network.
- **A peer system** receives the report of `describe`, compares it with the descriptor of the commit and names the field that differs.
- **An author of an experiment** writes a plan and the draft of its records, checks and adds it with the lines of the README, asks what became of the hypothesis, and is refused when an edge of the draft is turned round. The store then answers as before.
- **A keeper of records** writes a store with the installed package, commits it, checks it with the lines of the README, asks what became of its hypothesis, and finds a record that somebody deleted and the edge that still names it. The question then has no answer any more, neither from the folder nor from the history.
- **A visitor** opens the documentation site that `make site` builds, served under its public path, follows the redirect to the newest version and reaches every page of the navigation.
- **A contributor** prepares a checkout as CONTRIBUTING.md says, is stopped by the hooks for a spelling fault and for a commit subject of another form, and commits once both are corrected.

## Recorded reports

`tests/test_report_snapshots.py` compares every report of the command with its text in `tests/__snapshots__`. A deliberate change of a report renews the text with `--snapshot-update`, and the difference is then reviewed with the change. The snapshot library writes these files as a whole, so they carry no source header; `REUSE.toml` attributes them, and the source check refuses one the library did not write.

## Scheduled workflow API

::: scheduled_workflow_rules

## Supported Python versions

The package supports exactly the CPython versions its workflows run, and its `requires-python` and its classifiers state them. Today these are CPython 3.13 from 3.13.16, 3.14 and 3.15: compatibility lanes run the package's tests on 3.13.16, 3.14.11 and 3.15.3, and every other job runs on 3.13.18, the release selected for development. The repository's own programs are checked on that release only. A version is added to the range together with the lane that runs all tests of the installed package on it, never before, and `tests/test_python_support.py` refuses a range, classifiers and workflows that disagree. The next CPython is tested once a week while it is in pre-release and is not supported before its release; pip refuses the package there. The runtime of the rejection tests is outside the range on purpose.

The range follows [SPEC 0](https://scientific-python.org/specs/spec-0000/) of the Scientific Python project, which recommends dropping a CPython three years after its first release. CPython 3.13 came out on 7 October 2024 and stays in the range until October 2027; 3.12 came out on 2 October 2023 and is past that time. The lower bound inside 3.13, 3.13.16, is this project's own choice, because SPEC 0 speaks of feature releases only. For the core scientific packages SPEC 0 recommends two years; that part applies from the first such dependency, and today the package has none.

## Workflow policy API

Every job starts with Harden-Runner, pinned to one release commit with its action file and licence recorded in the workflow receipt. Each job whose outbound connections were recorded in audit mode now runs in block mode: it may reach only the endpoints its class of job contacted in the recorded runs, and every other destination is blocked. The policy holds each hardening step to its exact name, mode and endpoint list, so one workflow cannot pass with another's list, and the job that only compares results may reach no endpoint. The package publication, dependency-review, release build and fuzzing jobs stay in audit mode, by exact contract, until enough of their runs have recorded their connections; the publication and the release build have one so far, the release 0.1.2 of Congruentia Benchmark. The Semgrep job stays there too, because the registry chooses the delivery host of its images for each pull and the recorded runs do not show them all. A new destination therefore fails the run until a reviewed change admits it.

Every workflow except the three publications and the release build is read-only. The policy holds each of them to read-only token authority,
the selected tooling environment and an approved operation sequence. The workflows that check a change run on every
pull request and on pushes to main; a push to another branch starts nothing, because its pull request does.

The Scorecard workflow is one exception; the documentation site, described above, and the package publication with its release build, described under the release steps, are the others. Publishing a result to the OpenSSF Scorecard service, which the
Scorecard badge reads, needs a GitHub identity token. The service accepts a publishing workflow only without
top-level or job-level environment variables or defaults, and only with steps from its allow list, so the read-only
contract cannot apply to it. The policy holds that one job to an exact shape instead:

- triggers: pushes to main and a weekly schedule;
- no top-level authority;
- job authority `contents: read` and `id-token: write`;
- a checkout step, then the commit-pinned Scorecard action with publication on and a rejected publication failing
  the run.

Any other field, step, input or authority refuses. The publishing action or an identity token in any other workflow
also refuses. This check does not establish that the Scorecard service accepts a published result.

::: check_workflow_policy

::: workflow_rules

::: workflow_yaml
