# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — repository identity and validation foundation

.PHONY: docs licence metadata source-provenance
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

# The tool environment. Unset or empty, it is .venv in this checkout. One environment may serve several checkouts that pin the
# same development lock; a relative value is read from the checkout root.
ifeq ($(strip $(PROJECT_ENVIRONMENT)),)
PROJECT_ENVIRONMENT := .venv
endif
export PROJECT_ENVIRONMENT

docs: $(PROJECT_ENVIRONMENT)/bin/mkdocs
	$(PROJECT_ENVIRONMENT)/bin/python tools/check_documentation.py --root . --configuration-only --json
	$(PROJECT_ENVIRONMENT)/bin/mkdocs build --strict --clean --config-file mkdocs.yml
	$(PROJECT_ENVIRONMENT)/bin/python tools/check_documentation.py --root . --json

.PHONY: site

# The site branch: the remote's gh-pages, if there is one, with this version built again on top of it. Nothing is pushed.
site: $(PROJECT_ENVIRONMENT)/bin/mike
	mkdir -p .tool-cache/tmp .tool-cache/site-bundle
	/usr/bin/git ls-remote --heads origin refs/heads/gh-pages > .tool-cache/tmp/site-branch
	if test -s .tool-cache/tmp/site-branch; then /usr/bin/git fetch --quiet --no-tags origin +refs/heads/gh-pages:refs/heads/gh-pages; fi
	export PATH="$$(cd $(PROJECT_ENVIRONMENT)/bin && pwd):$$PATH" GIT_COMMITTER_NAME="github-actions[bot]" GIT_COMMITTER_EMAIL="41898282+github-actions[bot]@users.noreply.github.com"; \
	version="$$($(PROJECT_ENVIRONMENT)/bin/python -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"].rpartition(".")[0])')"; \
	mike --quiet deploy --update-aliases --alias-type copy --message "docs: publish $$(/usr/bin/git rev-parse HEAD)" "$$version" latest; \
	mike --quiet set-default --message "docs: open the newest version" latest
	/usr/bin/git bundle create --quiet .tool-cache/site-bundle/site.bundle gh-pages

licence: $(PROJECT_ENVIRONMENT)/bin/reuse
	$(PROJECT_ENVIRONMENT)/bin/reuse --no-multiprocessing lint

metadata: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/check_repository_metadata.py --root . --json

source-provenance: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/check_source_provenance.py --root . --json

.PHONY: native-tools native-tools-check link-check

native-tools-check: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/bootstrap_native_tools.py --root . --json

native-tools: $(PROJECT_ENVIRONMENT)/bin/python .tool-cache/native-downloads/actionlint_1.7.12_linux_amd64.tar.gz .tool-cache/native-downloads/gitleaks_8.30.1_linux_x64.tar.gz .tool-cache/native-downloads/vale_3.32.0_Linux_64-bit.tar.gz .tool-cache/native-downloads/osv-scanner_2.7.1_linux_amd64 .tool-cache/native-downloads/osv-scanner_2.7.1_LICENSE
	$(PROJECT_ENVIRONMENT)/bin/python tools/bootstrap_native_tools.py --root . --install --json

.tool-cache/native-downloads/actionlint_1.7.12_linux_amd64.tar.gz:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 2353908 --output $@.part https://github.com/rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' '8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/gitleaks_8.30.1_linux_x64.tar.gz:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 8230402 --output $@.part https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' '551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/vale_3.32.0_Linux_64-bit.tar.gz:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 14869175 --output $@.part https://github.com/vale-cli/vale/releases/download/v3.32.0/vale_3.32.0_Linux_64-bit.tar.gz || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' '2ef171fe912ba94b3d0c41460920140484704c78d5fcb21207b7279938124252' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/osv-scanner_2.7.1_linux_amd64:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --proto '=https' --tlsv1.2 --max-time 180 --max-filesize 58187936 --output $@.part https://github.com/google/osv-scanner/releases/download/v2.7.1/osv-scanner_linux_amd64 || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' 'fb7dab19a8bd9bbe5c3189f09d4b7ee1820c9553a23bac202648a56efd2f6ee8' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/osv-scanner_2.7.1_LICENSE:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 11358 --output $@.part https://raw.githubusercontent.com/google/osv-scanner/02f96a40691c2d155fdda799af436e111231e365/LICENSE || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/lychee-x86_64-unknown-linux-gnu.tar.gz:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 7626970 --output $@.part https://github.com/lycheeverse/lychee/releases/download/lychee-v0.24.2/lychee-x86_64-unknown-linux-gnu.tar.gz || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' '1f4e0ef7f6554a6ed33dd7ac144fb2e1bbed98598e7af973042fc5cd43951c9a' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

link-check: .tool-cache/native-downloads/lychee-x86_64-unknown-linux-gnu.tar.gz
	mkdir -p .tool-cache/link-check
	tar --extract --gzip --file .tool-cache/native-downloads/lychee-x86_64-unknown-linux-gnu.tar.gz --directory .tool-cache/link-check --strip-components=1 lychee-x86_64-unknown-linux-gnu/lychee
	printf '%s  %s\n' '87e6e75195df5753f08c53b5c0a13694b8328edd8df009914ae9e29b5000162d' .tool-cache/link-check/lychee | sha256sum --check --strict
	.tool-cache/link-check/lychee --config lychee.toml --no-progress -- $$(git ls-files '*.md')

.PHONY: accessibility

accessibility: docs
	$(PROJECT_ENVIRONMENT)/bin/python tools/check_accessibility.py --root . --json

.PHONY: discipline

# The package's complexity, second type check, import layers, declared dependencies, docstrings and examples, then the
# dead-code report, which never fails because of a finding. The tests that import the package run here under typeguard.
# The suite runs without it: typeguard rewrites the code, and the rewritten lines hide branches from the coverage.
discipline: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/ruff check --no-cache --select C901 --config lint.mccabe.max-complexity=10 src
	$(PROJECT_ENVIRONMENT)/bin/basedpyright --warnings --pythonpath $(PROJECT_ENVIRONMENT)/bin/python
	PYTHONPATH=src $(PROJECT_ENVIRONMENT)/bin/lint-imports --no-cache
	$(PROJECT_ENVIRONMENT)/bin/deptry src
	$(PROJECT_ENVIRONMENT)/bin/pydoclint --quiet src
	mkdir -p .tool-cache/reports
	$(PROJECT_ENVIRONMENT)/bin/python -m pytest -q -p no:cacheprovider --basetemp=.tool-cache/discipline-tests --typeguard-packages=probantia_registry $$(/usr/bin/grep -lE '^(from|import) probantia_registry' tests/test_*.py) --doctest-modules src --doctest-glob='*.md' docs/tutorials
	$(PROJECT_ENVIRONMENT)/bin/python tools/dead_code_report.py --root . --json | tee .tool-cache/reports/dead-code.json

.PHONY: packaging

# The project table against its schemas and the known classifiers, then the package built from the index: its description
# as PyPI renders it and the contents of its wheel.
packaging: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/validate-pyproject pyproject.toml
	rm -rf .tool-cache/packaging
	mkdir -p .tool-cache/packaging
	/usr/bin/git checkout-index --all --prefix=.tool-cache/packaging/source/
	$(PROJECT_ENVIRONMENT)/bin/uv build --sdist --wheel --offline --no-config --no-build-isolation --no-create-gitignore --python $(PROJECT_ENVIRONMENT)/bin/python --out-dir $(CURDIR)/.tool-cache/packaging/dist .tool-cache/packaging/source
	$(PROJECT_ENVIRONMENT)/bin/twine check --strict .tool-cache/packaging/dist/*
	$(PROJECT_ENVIRONMENT)/bin/check-wheel-contents .tool-cache/packaging/dist/*.whl

.PHONY: package-tests package-lane benchmarks

# The package's own tests against the built and installed wheel, in an environment of its own without the checkout's
# sources. PACKAGE_LANE chooses the versions of what is installed beside it.
PACKAGE_LANE ?= locked
PACKAGE_OPTIONS_locked := --constraints requirements-dev.txt
PACKAGE_OPTIONS_lowest := --resolution lowest-direct --constraints requirements-dev.txt
PACKAGE_OPTIONS_newest := --resolution highest --refresh
PACKAGE_TESTS := test_command.py test_properties.py test_report_snapshots.py test_strict_json.py
PACKAGE_ROOT := .tool-cache/package-tests

package-lane:
	$(if $(PACKAGE_OPTIONS_$(PACKAGE_LANE)),,$(error no such lane: $(PACKAGE_LANE)))

package-tests: package-lane packaging
	rm -rf $(PACKAGE_ROOT)
	mkdir -p $(PACKAGE_ROOT)/tests $(PACKAGE_ROOT)/tmp
	cp $(addprefix tests/,$(PACKAGE_TESTS)) $(PACKAGE_ROOT)/tests/
	cp -R tests/__snapshots__ $(PACKAGE_ROOT)/tests/
	printf '[pytest]\naddopts = --strict-config --strict-markers --typeguard-packages=probantia_registry\nfilterwarnings = error\n' > $(PACKAGE_ROOT)/pytest.ini
	$(PROJECT_ENVIRONMENT)/bin/uv venv --quiet --no-project --python $(PROJECT_ENVIRONMENT)/bin/python $(PACKAGE_ROOT)/environment
	$(PROJECT_ENVIRONMENT)/bin/uv pip install --quiet --no-config --python $(PACKAGE_ROOT)/environment/bin/python $(PACKAGE_OPTIONS_$(PACKAGE_LANE)) hypothesis pytest syrupy typeguard .tool-cache/packaging/dist/*.whl
	$(PROJECT_ENVIRONMENT)/bin/uv pip list --python $(PACKAGE_ROOT)/environment/bin/python
	cd $(PACKAGE_ROOT) && TMPDIR=$(CURDIR)/$(PACKAGE_ROOT)/tmp environment/bin/python -I -c 'import pathlib, sysconfig, probantia_registry as package; site = pathlib.Path(sysconfig.get_path("purelib")); raise SystemExit(not pathlib.Path(package.__file__).is_relative_to(site))'
	cd $(PACKAGE_ROOT) && TMPDIR=$(CURDIR)/$(PACKAGE_ROOT)/tmp environment/bin/python -I -m pytest -q -p no:cacheprovider tests

# One timing report of the strict JSON reader and writer beside the standard library, with the machine's facts.
benchmarks: $(PROJECT_ENVIRONMENT)/bin/python
	mkdir -p .tool-cache/reports
	PYTHONPATH=src:tools $(PROJECT_ENVIRONMENT)/bin/python benchmarks/measure.py --output .tool-cache/reports/benchmarks.json

.PHONY: style semgrep changelog

# Spelling, YAML, Markdown, prose and TOML form of every tracked file, and the changelog fragments' names and types.
style: $(PROJECT_ENVIRONMENT)/bin/python native-tools-check
	git ls-files -z | xargs -0 $(PROJECT_ENVIRONMENT)/bin/typos --force-exclude
	git ls-files -z '*.yml' '*.yaml' | xargs -0 $(PROJECT_ENVIRONMENT)/bin/yamllint --strict
	git ls-files -z '*.md' | xargs -0 $(PROJECT_ENVIRONMENT)/bin/pymarkdown scan
	git ls-files -z '*.md' | xargs -0 .tool-cache/native/bin/vale --config .vale.ini --no-wrap
	git ls-files -z '*.toml' | xargs -0 $(PROJECT_ENVIRONMENT)/bin/toml-sort --check
	$(PROJECT_ENVIRONMENT)/bin/towncrier build --draft --version check > /dev/null

semgrep:
	bash tools/semgrep_check.sh

# hadolint on the recipe of the fuzzing image, in its own container without network; a note fails like an error.
.PHONY: container-recipe
container-recipe:
	docker run --rm --interactive --network none --read-only hadolint/hadolint@sha256:fcfb13bca1f605f3eb57d6afe57feb3451d1d4cbdfee1d3bdeeb3e7275b0f569 hadolint --failure-threshold style - < .clusterfuzzlite/Dockerfile

# Compile the changelog fragments into CHANGELOG.md under VERSION and remove them; their headers and repeated blank lines go.
changelog: $(PROJECT_ENVIRONMENT)/bin/towncrier
	test -n "$(VERSION)"
	$(PROJECT_ENVIRONMENT)/bin/towncrier build --yes --version "$(VERSION)"
	mkdir -p .tool-cache/tmp
	sed --null-data --regexp-extended 's/\n- <!--\n(  [^\n]+\n){7}  -->\n\n  /\n- /g; s/\n{3,}/\n\n/g' CHANGELOG.md > .tool-cache/tmp/CHANGELOG.md
	cp .tool-cache/tmp/CHANGELOG.md CHANGELOG.md

.PHONY: dependencies

dependencies: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/check_dependency_alignment.py --root . --json

.PHONY: workflows inventory api-diff preflight ci hook-check source-audit dependency-audits sbom test-ci

workflows: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/check_workflow_policy.py --root . --json

inventory: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/check_repository_inventory.py --root . --mode verify --json

api-diff: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/api_diff.py --root . --json

preflight: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/preflight.py --root . --json

ci: preflight

hook-check: $(PROJECT_ENVIRONMENT)/bin/pre-commit
	$(PROJECT_ENVIRONMENT)/bin/pre-commit run --all-files --show-diff-on-failure

dependency-audits: $(PROJECT_ENVIRONMENT)/bin/pip-audit native-tools-check
	$(PROJECT_ENVIRONMENT)/bin/pip-audit --strict --require-hashes --no-deps --disable-pip --cache-dir .tool-cache/pip-audit --progress-spinner off --timeout 15 -r requirements-dev.txt
	$(PROJECT_ENVIRONMENT)/bin/pip-audit --strict --require-hashes --no-deps --disable-pip --cache-dir .tool-cache/pip-audit --progress-spinner off --timeout 15 -r requirements-rejection.txt
	$(PROJECT_ENVIRONMENT)/bin/pip-audit --strict --require-hashes --no-deps --disable-pip --cache-dir .tool-cache/pip-audit --progress-spinner off --timeout 15 -r requirements-diffoscope.txt
	$(PROJECT_ENVIRONMENT)/bin/pip-audit --strict --require-hashes --no-deps --disable-pip --cache-dir .tool-cache/pip-audit --progress-spinner off --timeout 15 -r requirements-fuzz.txt
	$(PROJECT_ENVIRONMENT)/bin/python tools/osv_audit.py --root . --json

source-audit: dependencies source-provenance workflows native-tools-check $(PROJECT_ENVIRONMENT)/bin/bandit $(PROJECT_ENVIRONMENT)/bin/zizmor
	$(PROJECT_ENVIRONMENT)/bin/python tools/preflight_checks.py --root . --check gitleaks --json
	$(PROJECT_ENVIRONMENT)/bin/bandit -r src tools benchmarks -q
	.tool-cache/native/bin/actionlint -color -shellcheck=
	$(PROJECT_ENVIRONMENT)/bin/zizmor --offline --no-config --no-ignores --strict-collection .github/workflows
	$(MAKE) dependency-audits

sbom: dependencies $(PROJECT_ENVIRONMENT)/bin/cyclonedx-py $(PROJECT_ENVIRONMENT)/bin/reuse
	mkdir -p .tool-cache/reports
	$(PROJECT_ENVIRONMENT)/bin/cyclonedx-py environment $(PROJECT_ENVIRONMENT)/bin/python --output-reproducible --output-format JSON --output-file .tool-cache/reports/tooling.cdx.json
	$(PROJECT_ENVIRONMENT)/bin/python tools/preflight_checks.py --root . --check source-spdx --json

test-ci: $(PROJECT_ENVIRONMENT)/bin/python
	mkdir -p .tool-cache/ci-coverage .tool-cache/reports
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage erase
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage run --branch --parallel-mode -m pytest -q --basetemp=.tool-cache/ci-tests
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage combine .tool-cache/ci-coverage
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage report --fail-under=100
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage json -o .tool-cache/reports/coverage.json

.PHONY: ci-checks shard-plan test-shard shard-combine shard-record

SHARD_COUNT := 4

ci-checks: $(PROJECT_ENVIRONMENT)/bin/python
	mkdir -p .tool-cache/checks-report
	$(PROJECT_ENVIRONMENT)/bin/python tools/preflight.py --root . --without-tests --json | tee .tool-cache/checks-report/preflight.json

shard-plan: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/ci_shards.py verify-matrix --root . --count $(SHARD_COUNT)
	$(PROJECT_ENVIRONMENT)/bin/python tools/ci_shards.py plan --root . --count $(SHARD_COUNT) --timings .tool-cache/shard-timings/coverage.json --output .tool-cache/shard-plan

test-shard: $(PROJECT_ENVIRONMENT)/bin/python docs
	$(PROJECT_ENVIRONMENT)/bin/python tools/ci_shards.py verify --root . --plan .tool-cache/shard-plan --shard "$(SHARD)"
	mkdir -p .tool-cache/shard-report/coverage
	COVERAGE_FILE=$(CURDIR)/.tool-cache/shard-report/coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage erase
	TMPDIR="$$($(PROJECT_ENVIRONMENT)/bin/python -c 'import pathlib, sys; sys.path.insert(0, "tools"); from preflight_checks import outside_temporary_directory; print(outside_temporary_directory(pathlib.Path(".")))')" COVERAGE_FILE=$(CURDIR)/.tool-cache/shard-report/coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage run --branch --parallel-mode -m pytest -q -p shard_observations --shard-observations=.tool-cache/shard-report/observations.jsonl --basetemp=.tool-cache/ci-tests $$(cat .tool-cache/shard-plan/shard-$(SHARD).txt)

shard-combine: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/ci_shards.py combine --root . --plan .tool-cache/shard-plan --reports .tool-cache/shard-reports --checks .tool-cache/checks-report/preflight.json --run-id "$(RUN_ID)" --attempt "$(RUN_ATTEMPT)"
	mkdir -p .tool-cache/ci-coverage .tool-cache/reports
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage erase
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage combine .tool-cache/shard-reports/shard-report-$(RUN_ID)-$(RUN_ATTEMPT)-*/coverage
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage report --fail-under=100
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage json -o .tool-cache/reports/coverage.json

shard-record: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/ci_shards.py record --root . --plan .tool-cache/shard-plan --reports .tool-cache/shard-reports --run-id "$(RUN_ID)" --attempt "$(RUN_ATTEMPT)" --output .tool-cache/shard-timings/coverage.json

.PHONY: dist release-tag

release-tag: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py tag --root . --tag "$(RELEASE_TAG)" --ref "$(RELEASE_REF)"

.tool-cache/native-downloads/cle-1.0.0.schema.json:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 65536 --output $@.part https://tc54.org/schemas/cle/cle-1.0.0.schema.json || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' '7023b8991005a2af6a4cc8b5eedae63d9c7646fca9dd2e225142a9e5fd6624f9' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

# The two statements beside the package SBOM of `make dist`: the lifecycle document, checked against its published
# schema, and the known vulnerabilities from vulnerability-analyses.json.
.PHONY: release-statements
release-statements: $(PROJECT_ENVIRONMENT)/bin/python .tool-cache/native-downloads/cle-1.0.0.schema.json
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_statements.py lifecycle --root . --assets .tool-cache/release/assets --schema .tool-cache/native-downloads/cle-1.0.0.schema.json
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_statements.py vulnerabilities --root . --assets .tool-cache/release/assets

# The release artefacts: one sdist and one wheel, built into a release directory that must not exist yet,
# twice from two exports of the Git index at paths of different lengths (the second with every file time
# moved) with the one SOURCE_DATE_EPOCH the reproducibility check uses, required byte-identical, then
# recorded in SHA256SUMS. The package SBOM is written from that manifest. Finally the wheel and a wheel
# rebuilt from the unpacked sdist are installed outside the checkout and exercised. See RELEASING.md.
dist: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py version --root .
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py fresh --directory .tool-cache/release
	mkdir -p .tool-cache/release
	/usr/bin/git checkout-index --all --prefix=.tool-cache/release/source/
	/usr/bin/git checkout-index --all --prefix=.tool-cache/release/second-source-export/
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py shift-mtimes --directory .tool-cache/release/second-source-export
	SOURCE_DATE_EPOCH=$$($(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py source-date-epoch) $(PROJECT_ENVIRONMENT)/bin/uv build --sdist --wheel --offline --no-config --no-build-isolation --no-create-gitignore --python $(PROJECT_ENVIRONMENT)/bin/python --out-dir $(CURDIR)/.tool-cache/release/dist .tool-cache/release/source
	SOURCE_DATE_EPOCH=$$($(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py source-date-epoch) $(PROJECT_ENVIRONMENT)/bin/uv build --sdist --wheel --offline --no-config --no-build-isolation --no-create-gitignore --python $(PROJECT_ENVIRONMENT)/bin/python --out-dir $(CURDIR)/.tool-cache/release/second-dist .tool-cache/release/second-source-export
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py compare --first .tool-cache/release/dist --second .tool-cache/release/second-dist
	$(PROJECT_ENVIRONMENT)/bin/twine check --strict .tool-cache/release/dist/*
	$(PROJECT_ENVIRONMENT)/bin/check-wheel-contents .tool-cache/release/dist/*.whl
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py manifest --root . --dist .tool-cache/release/dist --output .tool-cache/release/manifest/SHA256SUMS
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_assets.py sbom --root . --dist .tool-cache/release/dist --manifest .tool-cache/release/manifest/SHA256SUMS --output-dir .tool-cache/release/assets
	TMPDIR="$$($(PROJECT_ENVIRONMENT)/bin/python -c 'import pathlib, sys; sys.path.insert(0, "tools"); from preflight_checks import outside_temporary_directory; print(outside_temporary_directory(pathlib.Path(".")))')" $(PROJECT_ENVIRONMENT)/bin/python tools/wheel_boundary.py --root . --dist .tool-cache/release/dist --json > .tool-cache/release/boundary.json
