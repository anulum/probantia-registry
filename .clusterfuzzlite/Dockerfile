# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — image that builds the fuzzer
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM gcr.io/oss-fuzz-base/base-builder-python@sha256:4eb7e47dca99e8881aeb3c35d54b50bdf8c44f38403ac21e4c11a3fa9b6201ef
COPY --from=uv /uv /usr/local/bin/uv
COPY . $SRC/probantia-registry
WORKDIR $SRC/probantia-registry
# The image has an older interpreter than the package supports, so the fuzzer gets the selected one.
RUN UV_PYTHON_INSTALL_DIR=/opt/python uv venv --python 3.13.18 /opt/fuzzer \
 && uv pip sync --require-hashes --only-binary :all: --python /opt/fuzzer/bin/python requirements-fuzz.txt
ENV PATH="/opt/fuzzer/bin:$PATH"
COPY .clusterfuzzlite/build.sh $SRC/
