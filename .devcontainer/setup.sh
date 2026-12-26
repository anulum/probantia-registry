#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — development container setup
#
# Build the CI environment inside the development container, from the repository root: the uv release CI selects,
# checked against the same SHA-256 before it is unpacked; the hash-locked tooling and rejection environments, with the
# commands CI runs; and the selected native tools. tests/test_devcontainer.py keeps these values equal to CI's.
set -euo pipefail

readonly UV_VERSION="0.14.0"
readonly UV_ARCHIVE="uv-x86_64-unknown-linux-gnu.tar.gz"
readonly UV_BYTES="17300110"
readonly UV_SHA256="5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9"
readonly TOOLS="${PWD}/.tool-cache/devcontainer"

mkdir -p .tool-cache/tmp .tool-cache/uv-cache .tool-cache/pre-commit .tool-cache/reports
mkdir -p "${TOOLS}"
curl --fail --location --retry 5 --retry-max-time 240 --proto '=https' --tlsv1.2 --max-time 120 --max-filesize "${UV_BYTES}" \
  --output "${TOOLS}/${UV_ARCHIVE}.part" "https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/${UV_ARCHIVE}"
printf '%s  %s\n' "${UV_SHA256}" "${TOOLS}/${UV_ARCHIVE}.part" | sha256sum --check --strict
mv "${TOOLS}/${UV_ARCHIVE}.part" "${TOOLS}/${UV_ARCHIVE}"
tar --extract --gzip --file "${TOOLS}/${UV_ARCHIVE}" --directory "${TOOLS}" --strip-components=1 \
  "uv-x86_64-unknown-linux-gnu/uv"
export PATH="${TOOLS}:${PATH}"
# The same environment as CI's workflows and the container's remoteEnv.
export UV_CACHE_DIR="${PWD}/.tool-cache/uv-cache"
export UV_LINK_MODE="hardlink"
export UV_PYTHON_INSTALL_DIR="${PWD}/.tool-cache/python"
export TMPDIR="${PWD}/.tool-cache/tmp"
export PRE_COMMIT_HOME="${PWD}/.tool-cache/pre-commit"
export PYTHONDONTWRITEBYTECODE="1"

uv venv --python 3.13.18 .venv
uv pip sync --require-hashes --build-constraints requirements-dev.txt --python .venv/bin/python requirements-dev.txt
uv venv --python 3.12.16 .tool-cache/python-rejection
uv pip sync --require-hashes --python .tool-cache/python-rejection/bin/python requirements-rejection.txt
make native-tools
printf '%s\n' "The environment matches CI. Run the repository checks with: make ci-checks"
