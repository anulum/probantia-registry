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

# Tools read these variables as settings. A value set for other work could leave out a failing test, a line without coverage
# or a finding, so no recipe hands them on.
unexport COVERAGE_RCFILE PYTEST_ADDOPTS SHELLCHECK_OPTS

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
	programs="$$(cd $(PROJECT_ENVIRONMENT)/bin && pwd)"; \
	commit="$$(/usr/bin/git rev-parse HEAD)"; \
	export PATH="$$programs:$$PATH" GIT_COMMITTER_NAME="github-actions[bot]" GIT_COMMITTER_EMAIL="41898282+github-actions[bot]@users.noreply.github.com"; \
	version="$$($(PROJECT_ENVIRONMENT)/bin/python -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"].rpartition(".")[0])')"; \
	mike --quiet deploy --update-aliases --alias-type copy --message "docs: publish $$commit" "$$version" latest; \
	mike --quiet set-default --message "docs: open the newest version" latest
	/usr/bin/git bundle create --quiet .tool-cache/site-bundle/site.bundle gh-pages

licence: $(PROJECT_ENVIRONMENT)/bin/reuse
	$(PROJECT_ENVIRONMENT)/bin/reuse --no-multiprocessing lint

metadata: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/check_repository_metadata.py --root . --json

source-provenance: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/check_source_provenance.py --root . --json

.PHONY: native-tools native-tools-check coverage-uploader link-checker link-check hosted-link-check

native-tools-check: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/bootstrap_native_tools.py --root . --json

native-tools: $(PROJECT_ENVIRONMENT)/bin/python .tool-cache/native-downloads/actionlint_1.7.12_linux_amd64.tar.gz .tool-cache/native-downloads/gitleaks_8.30.1_linux_x64.tar.gz .tool-cache/native-downloads/shellcheck-v0.12.0.linux.x86_64.tar.gz .tool-cache/native-downloads/vale_3.33.2_Linux_64-bit.tar.gz .tool-cache/native-downloads/osv-scanner_2.8.1_linux_amd64 .tool-cache/native-downloads/osv-scanner_2.8.1_LICENSE
	$(PROJECT_ENVIRONMENT)/bin/python tools/bootstrap_native_tools.py --root . --install --json

.tool-cache/native-downloads/actionlint_1.7.12_linux_amd64.tar.gz:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 2353908 --output $@.part https://github.com/rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' '8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/gitleaks_8.30.1_linux_x64.tar.gz:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 8230402 --output $@.part https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' '551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/shellcheck-v0.12.0.linux.x86_64.tar.gz:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 2030480 --output $@.part https://github.com/koalaman/shellcheck/releases/download/v0.12.0/shellcheck-v0.12.0.linux.x86_64.tar.gz || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' '11b3672390576d2dc9d7172d52d51a90f917100b07e0f840a1a96bcc6bc9294e' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/vale_3.33.2_Linux_64-bit.tar.gz:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 13997699 --output $@.part https://github.com/vale-cli/vale/releases/download/v3.33.2/vale_3.33.2_Linux_64-bit.tar.gz || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' 'ef04b950da574cc8eda6bc51293e49efae84026a6a8df7928a7f8ca0333af706' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/osv-scanner_2.8.1_linux_amd64:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 180 --max-filesize 62931104 --output $@.part https://github.com/google/osv-scanner/releases/download/v2.8.1/osv-scanner_linux_amd64 || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' '57f5f728d1d2e5fe74c38e9e900d3ce707316b206360cfc3a798eb997d183b1f' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/osv-scanner_2.8.1_LICENSE:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 11358 --output $@.part https://raw.githubusercontent.com/google/osv-scanner/1ee9155198d8701459969e99cf07c9520a7f2111/LICENSE || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/lychee-x86_64-unknown-linux-gnu.tar.gz:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 7918399 --output $@.part https://github.com/lycheeverse/lychee/releases/download/lychee-v0.25.0/lychee-x86_64-unknown-linux-gnu.tar.gz || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' '740b9737c542a8fb3f78e1c56542b72963b510c7183c2af15730d6f050d6481f' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/lean-4.37.1-linux.tar.zst:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 300 --max-filesize 661235214 --output $@.part https://github.com/leanprover/lean4/releases/download/v4.37.1/lean-4.37.1-linux.tar.zst || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' 'dd354d8f12414de3ca9c53290c70c38f4272bd6d6c9b659da24fd3438873bea1' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

.tool-cache/native-downloads/codecovcli_11.4.0_linux:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 180 --max-filesize 18466856 --output $@.part https://github.com/codecov/codecov-cli/releases/download/v11.4.0/codecovcli_linux || { rm -f -- $@.part; exit 1; }
	printf '%s  %s\n' 'd52b21992a19872bc3fb3f2561eb90957a79fe33580e8467b53a48838e5c87e1' '$@.part' | sha256sum --check --strict || { rm -f -- $@.part; exit 1; }
	mv $@.part $@

# Only the coverage job of the hosted workflow runs this program; no recipe here publishes a report.
coverage-uploader: .tool-cache/native-downloads/codecovcli_11.4.0_linux
	mkdir -p .tool-cache/coverage-uploader
	install -m 0755 .tool-cache/native-downloads/codecovcli_11.4.0_linux .tool-cache/coverage-uploader/codecov
	printf '%s  %s\n' 'd52b21992a19872bc3fb3f2561eb90957a79fe33580e8467b53a48838e5c87e1' .tool-cache/coverage-uploader/codecov | sha256sum --check --strict

link-checker: .tool-cache/native-downloads/lychee-x86_64-unknown-linux-gnu.tar.gz
	mkdir -p .tool-cache/link-check
	tar --extract --gzip --file .tool-cache/native-downloads/lychee-x86_64-unknown-linux-gnu.tar.gz --directory .tool-cache/link-check --strip-components=1 lychee-x86_64-unknown-linux-gnu/lychee
	printf '%s  %s\n' '31d7da1cbb7ecfc3485a990b7d9c2a18c386342667997f6c0ea11a37de501ca8' .tool-cache/link-check/lychee | sha256sum --check --strict

link-check: link-checker
	documents="$$(git ls-files '*.md')"; .tool-cache/link-check/lychee --config lychee.toml --no-progress -- $$documents

# The same check as GitHub runs it. It also opens the published documentation as a visitor does: the start page and the
# folder of this version, with every page they name; when one of the two is gone, lychee ends with 1 and so does the
# check. It ends with 2 when a link failed; its report is then judged, and a 403 of the funding page, which refuses some
# of GitHub's machines, is named as not verified. Every other failed link is refused.
hosted-link-check: link-checker $(PROJECT_ENVIRONMENT)/bin/python
	rm -f .tool-cache/link-check/report.json
	site="$$($(PROJECT_ENVIRONMENT)/bin/python -c 'import tomllib; project = tomllib.load(open("pyproject.toml", "rb"))["project"]; start = project["urls"]["Documentation"]; print(start, start + project["version"].rpartition(".")[0] + "/")')"; \
	documents="$$(git ls-files '*.md')"; .tool-cache/link-check/lychee --config lychee.toml --no-progress --format json --output .tool-cache/link-check/report.json -- $$documents $$site || test $$? -eq 2
	$(PROJECT_ENVIRONMENT)/bin/python tools/link_report.py --report .tool-cache/link-check/report.json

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
	modules="$$(/usr/bin/grep -lE '^(from|import) probantia_registry' tests/test_*.py)"; $(PROJECT_ENVIRONMENT)/bin/python -m pytest -q -p no:cacheprovider --basetemp=.tool-cache/discipline-tests --typeguard-packages=probantia_registry $$modules --doctest-modules src --doctest-glob='*.md' docs/tutorials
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

# The packages that this one needs at run time, each as the one wheel that pylock.dev.toml pins, for the installation
# without an index. A file that is already there with its digest is not fetched again; without such a package nothing is.
.PHONY: runtime-wheels
runtime-wheels: $(PROJECT_ENVIRONMENT)/bin/python
	mkdir -p .tool-cache/runtime-wheels
	$(PROJECT_ENVIRONMENT)/bin/python tools/runtime_dependencies.py --root . > .tool-cache/runtime-wheels.txt
	while read -r digest name address; do \
		wheel=".tool-cache/runtime-wheels/$$name"; \
		if printf '%s  %s\n' "$$digest" "$$wheel" | sha256sum --check --strict --status 2>/dev/null; then continue; fi; \
		curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 67108864 --output "$$wheel.part" "$$address" || { rm -f -- "$$wheel.part"; exit 1; }; \
		printf '%s  %s\n' "$$digest" "$$wheel.part" | sha256sum --check --strict || { rm -f -- "$$wheel.part"; exit 1; }; \
		mv "$$wheel.part" "$$wheel" || exit 1; \
	done < .tool-cache/runtime-wheels.txt

.PHONY: package-tests package-lane benchmarks

# The package's own tests against the built and installed wheel, in an environment of its own without the checkout's
# sources. PACKAGE_LANE chooses the versions of what is installed beside it, PACKAGE_PYTHON the interpreter.
PACKAGE_LANE ?= locked
PACKAGE_PYTHON ?= $(PROJECT_ENVIRONMENT)/bin/python
PACKAGE_OPTIONS_locked := --constraints requirements-dev.txt
PACKAGE_OPTIONS_lowest := --resolution lowest-direct --constraints requirements-dev.txt
# typeguard 4.8.0 imports a name that CPython 3.16 reports as deprecated, which the tests treat as an error.
PACKAGE_OPTIONS_newest := --resolution highest --refresh 'typeguard!=4.8.0; python_version >= "3.16"'
PACKAGE_TESTS := campaign_records.py drawn_studies.py git_repositories.py graph_drafts.py kept_log.py order_records.py study_records.py test_chronology.py test_chronology_properties.py test_command.py test_describe.py test_event_reference.py test_evidence.py test_graph_command.py test_graph_properties.py test_history.py test_history_properties.py test_log_proof.py test_properties.py proved_cases.json test_proved_functions.py test_query_command.py test_question_properties.py test_questions.py test_records.py test_report_snapshots.py test_store.py test_store_add.py test_store_command.py test_store_states.py test_strict_json.py test_support.py test_validation.py test_validation_properties.py
PACKAGE_ROOT := .tool-cache/package-tests

package-lane:
	$(if $(PACKAGE_OPTIONS_$(PACKAGE_LANE)),,$(error no such lane: $(PACKAGE_LANE)))

package-tests: package-lane packaging
	rm -rf $(PACKAGE_ROOT)
	mkdir -p $(PACKAGE_ROOT)/tests $(PACKAGE_ROOT)/tmp
	cp $(addprefix tests/,$(PACKAGE_TESTS)) $(PACKAGE_ROOT)/tests/
	cp -R tests/__snapshots__ $(PACKAGE_ROOT)/tests/
	printf '[pytest]\naddopts = --strict-config --strict-markers --typeguard-packages=probantia_registry\nfilterwarnings = error\n' > $(PACKAGE_ROOT)/pytest.ini
	$(PROJECT_ENVIRONMENT)/bin/uv venv --quiet --no-project --python $(PACKAGE_PYTHON) $(PACKAGE_ROOT)/environment
	$(PACKAGE_ROOT)/environment/bin/python -VV
	$(PROJECT_ENVIRONMENT)/bin/uv pip install --quiet --no-config --python $(PACKAGE_ROOT)/environment/bin/python $(PACKAGE_OPTIONS_$(PACKAGE_LANE)) hypothesis pytest syrupy typeguard .tool-cache/packaging/dist/*.whl
	$(PROJECT_ENVIRONMENT)/bin/uv pip list --python $(PACKAGE_ROOT)/environment/bin/python
	cd $(PACKAGE_ROOT) && TMPDIR=$(CURDIR)/$(PACKAGE_ROOT)/tmp environment/bin/python -I -c 'import pathlib, sysconfig, probantia_registry as package; site = pathlib.Path(sysconfig.get_path("purelib")); raise SystemExit(not pathlib.Path(package.__file__).is_relative_to(site))'
	cd $(PACKAGE_ROOT) && TMPDIR=$(CURDIR)/$(PACKAGE_ROOT)/tmp environment/bin/python -I -m pytest -q -p no:cacheprovider tests

# One timing report of the strict JSON reader and writer, of the check of a store and of two questions to it beside the
# standard library, with the machine's facts.
benchmarks: $(PROJECT_ENVIRONMENT)/bin/python
	mkdir -p .tool-cache/reports
	PYTHONPATH=src:tools $(PROJECT_ENVIRONMENT)/bin/python benchmarks/measure.py --output .tool-cache/reports/benchmarks.json

.PHONY: style shell-check semgrep proofs changelog

# Spelling, YAML, Markdown, prose and TOML form of every tracked file, and the changelog fragments' names and types.
style: $(PROJECT_ENVIRONMENT)/bin/python native-tools-check shell-check
	git ls-files -z | xargs -0 $(PROJECT_ENVIRONMENT)/bin/typos --force-exclude
	git ls-files -z '*.yml' '*.yaml' | xargs -0 $(PROJECT_ENVIRONMENT)/bin/yamllint --strict
	git ls-files -z '*.md' | xargs -0 $(PROJECT_ENVIRONMENT)/bin/pymarkdown scan
	git ls-files -z '*.md' | xargs -0 .tool-cache/native/bin/vale --config .vale.ini --no-wrap
	git ls-files -z '*.toml' | xargs -0 $(PROJECT_ENVIRONMENT)/bin/toml-sort --check
	$(PROJECT_ENVIRONMENT)/bin/towncrier build --draft --version check > /dev/null

# Every tracked shell script, with no settings from outside this recipe. The optional checks that only prefer another
# spelling (braces, double brackets, double equals signs) stay off.
shell-check:
	git ls-files -z '*.sh' | xargs -0 .tool-cache/native/bin/shellcheck --norc --enable=add-default-case,avoid-negated-conditions,avoid-nullary-conditions,check-extra-masked-returns,check-set-e-suppressed,check-unassigned-uppercase,deprecate-which,quote-safe-variables,useless-use-of-cat --

semgrep:
	bash tools/semgrep_check.sh

# Lean and the proofs unpack to about four gigabytes, so this runs in a workflow of its own.
proofs: .tool-cache/native-downloads/lean-4.37.1-linux.tar.zst
	bash tools/lean_proofs.sh

# hadolint on the recipe of the fuzzing image, in its own container without network; a note fails like an error.
.PHONY: container-recipe
container-recipe:
	docker run --rm --interactive --network none --read-only hadolint/hadolint@sha256:7e7f666cce0dbb21a0e4b0fea3de46ad2bb721202c45ec6653412292fce94d42 hadolint --failure-threshold style - < .clusterfuzzlite/Dockerfile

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

preflight: $(PROJECT_ENVIRONMENT)/bin/python runtime-wheels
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
	.tool-cache/native/bin/actionlint -color -shellcheck=.tool-cache/native/bin/shellcheck
	$(PROJECT_ENVIRONMENT)/bin/zizmor --offline --no-config --no-ignores --strict-collection .github/workflows
	$(MAKE) dependency-audits

sbom: dependencies $(PROJECT_ENVIRONMENT)/bin/cyclonedx-py $(PROJECT_ENVIRONMENT)/bin/reuse
	mkdir -p .tool-cache/reports
	$(PROJECT_ENVIRONMENT)/bin/cyclonedx-py environment $(PROJECT_ENVIRONMENT)/bin/python --output-reproducible --output-format JSON --output-file .tool-cache/reports/tooling.cdx.json
	$(PROJECT_ENVIRONMENT)/bin/python tools/preflight_checks.py --root . --check source-spdx --json

test-ci: $(PROJECT_ENVIRONMENT)/bin/python runtime-wheels
	mkdir -p .tool-cache/ci-coverage .tool-cache/reports
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage erase
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage run --branch --parallel-mode -m pytest -q --basetemp=.tool-cache/ci-tests
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage combine .tool-cache/ci-coverage
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage report --fail-under=100
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage json -o .tool-cache/reports/coverage.json

.PHONY: ci-checks shard-plan test-shard shard-combine shard-record

SHARD_COUNT := 4

ci-checks: $(PROJECT_ENVIRONMENT)/bin/python runtime-wheels
	mkdir -p .tool-cache/checks-report
	$(PROJECT_ENVIRONMENT)/bin/python tools/preflight.py --root . --without-tests --json | tee .tool-cache/checks-report/preflight.json

shard-plan: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/ci_shards.py verify-matrix --root . --count $(SHARD_COUNT)
	$(PROJECT_ENVIRONMENT)/bin/python tools/ci_shards.py plan --root . --count $(SHARD_COUNT) --timings .tool-cache/shard-timings/coverage.json --output .tool-cache/shard-plan

test-shard: $(PROJECT_ENVIRONMENT)/bin/python docs runtime-wheels
	$(PROJECT_ENVIRONMENT)/bin/python tools/ci_shards.py verify --root . --plan .tool-cache/shard-plan --shard "$(SHARD)"
	mkdir -p .tool-cache/shard-report/coverage
	COVERAGE_FILE=$(CURDIR)/.tool-cache/shard-report/coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage erase
	modules="$$(cat .tool-cache/shard-plan/shard-$(SHARD).txt)"; \
	outside="$$($(PROJECT_ENVIRONMENT)/bin/python -c 'import pathlib, sys; sys.path.insert(0, "tools"); from preflight_checks import outside_temporary_directory; print(outside_temporary_directory(pathlib.Path(".")))')"; \
	TMPDIR="$$outside" COVERAGE_FILE=$(CURDIR)/.tool-cache/shard-report/coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage run --branch --parallel-mode -m pytest -q -p shard_observations --shard-observations=.tool-cache/shard-report/observations.jsonl --basetemp=.tool-cache/ci-tests $$modules

shard-combine: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/ci_shards.py combine --root . --plan .tool-cache/shard-plan --reports .tool-cache/shard-reports --checks .tool-cache/checks-report/preflight.json --run-id "$(RUN_ID)" --attempt "$(RUN_ATTEMPT)"
	mkdir -p .tool-cache/ci-coverage .tool-cache/reports
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage erase
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage combine .tool-cache/shard-reports/shard-report-$(RUN_ID)-$(RUN_ATTEMPT)-*/coverage
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage report --fail-under=100
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage json -o .tool-cache/reports/coverage.json
	mkdir -p .tool-cache/coverage-report
	COVERAGE_FILE=$(CURDIR)/.tool-cache/ci-coverage/data $(PROJECT_ENVIRONMENT)/bin/python -m coverage lcov -o .tool-cache/coverage-report/coverage.lcov

shard-record: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/ci_shards.py record --root . --plan .tool-cache/shard-plan --reports .tool-cache/shard-reports --run-id "$(RUN_ID)" --attempt "$(RUN_ATTEMPT)" --output .tool-cache/shard-timings/coverage.json

.PHONY: dist release-tag

# A dispatched run's tag is free text, so the shell reads both values from the environment and never as commands.
release-tag: $(PROJECT_ENVIRONMENT)/bin/python
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py tag --root . --tag "$$RELEASE_TAG" --ref "$$RELEASE_REF"
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py pin --root .

.tool-cache/native-downloads/cle-1.0.0.schema.json:
	mkdir -p .tool-cache/native-downloads
	curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 90 --max-filesize 65536 --output $@.part https://tc54.org/schemas/cle/cle-1.0.0.schema.json || { rm -f -- $@.part; exit 1; }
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
dist: $(PROJECT_ENVIRONMENT)/bin/python runtime-wheels
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py version --root .
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py fresh --directory .tool-cache/release
	mkdir -p .tool-cache/release
	/usr/bin/git checkout-index --all --prefix=.tool-cache/release/source/
	/usr/bin/git checkout-index --all --prefix=.tool-cache/release/second-source-export/
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py shift-mtimes --directory .tool-cache/release/second-source-export
	epoch="$$($(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py source-date-epoch)"; SOURCE_DATE_EPOCH="$$epoch" $(PROJECT_ENVIRONMENT)/bin/uv build --sdist --wheel --offline --no-config --no-build-isolation --no-create-gitignore --python $(PROJECT_ENVIRONMENT)/bin/python --out-dir $(CURDIR)/.tool-cache/release/dist .tool-cache/release/source
	epoch="$$($(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py source-date-epoch)"; SOURCE_DATE_EPOCH="$$epoch" $(PROJECT_ENVIRONMENT)/bin/uv build --sdist --wheel --offline --no-config --no-build-isolation --no-create-gitignore --python $(PROJECT_ENVIRONMENT)/bin/python --out-dir $(CURDIR)/.tool-cache/release/second-dist .tool-cache/release/second-source-export
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py compare --first .tool-cache/release/dist --second .tool-cache/release/second-dist
	$(PROJECT_ENVIRONMENT)/bin/twine check --strict .tool-cache/release/dist/*
	$(PROJECT_ENVIRONMENT)/bin/check-wheel-contents .tool-cache/release/dist/*.whl
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_check.py manifest --root . --dist .tool-cache/release/dist --output .tool-cache/release/manifest/SHA256SUMS
	$(PROJECT_ENVIRONMENT)/bin/python tools/release_assets.py sbom --root . --dist .tool-cache/release/dist --manifest .tool-cache/release/manifest/SHA256SUMS --output-dir .tool-cache/release/assets
	outside="$$($(PROJECT_ENVIRONMENT)/bin/python -c 'import pathlib, sys; sys.path.insert(0, "tools"); from preflight_checks import outside_temporary_directory; print(outside_temporary_directory(pathlib.Path(".")))')"; TMPDIR="$$outside" $(PROJECT_ENVIRONMENT)/bin/python tools/wheel_boundary.py --root . --dist .tool-cache/release/dist --json > .tool-cache/release/boundary.json
