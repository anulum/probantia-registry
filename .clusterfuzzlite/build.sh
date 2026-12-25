#!/bin/bash -eu
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — build of the fuzzer
# Only this image holds the fuzzing engine, so its launcher is written here. It has no logic of its own: the check is
# tools/fuzz_checks.py, which the tests, the linters and the type checker read like every other tool.
cat > "${SRC:?}/fuzz_strict_json.py" <<'LAUNCHER'
import sys

import atheris

with atheris.instrument_imports():
    from fuzz_checks import check_strict_json

atheris.Setup(sys.argv, check_strict_json)
atheris.Fuzz()
LAUNCHER
compile_python_fuzzer "$SRC/fuzz_strict_json.py" --paths=src --paths=tools
