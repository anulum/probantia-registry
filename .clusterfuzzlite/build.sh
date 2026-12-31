#!/bin/bash -eu
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — build of the fuzzers
# Only this image holds the fuzzing engine, so the launchers are written here. They have no logic of their own: the
# checks are tools/fuzz_checks.py, which the tests, the linters and the type checker read like every other tool.
for check in strict_json graph_draft; do
  cat > "${SRC:?}/fuzz_$check.py" <<LAUNCHER
import sys

import atheris

with atheris.instrument_imports():
    from fuzz_checks import check_$check

atheris.Setup(sys.argv, check_$check)
atheris.Fuzz()
LAUNCHER
  compile_python_fuzzer "$SRC/fuzz_$check.py" --paths=src --paths=tools
done
PYTHONPATH=src:tools python - "${OUT:?}" graph_draft <<'SEEDS'
import sys
from pathlib import Path

from fuzz_checks import write_seeds

for check in sys.argv[2:]:
    archive = Path(sys.argv[1]) / f"fuzz_{check}_seed_corpus.zip"
    write_seeds(Path("tools/wheel_boundary_cases.json"), archive)
SEEDS
