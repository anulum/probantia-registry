<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

`make discipline`, also in the preflight, holds the code to a complexity ceiling, a second strict type checker,
an import-layer contract, a check of the declared dependencies, docstrings checked against signatures, the
documented examples run as tests, runtime type checks of the package while its tests run and a dead-code report. The
test suite now runs in random order with every warning as an error, and property tests hold the strict JSON reader to
generated values. The development lock is also exported as `pylock.dev.toml` and as the dependency group `dev`.

`make packaging`, also in the preflight, checks the project table against its schemas and the known classifiers and, on
the built package, the description as PyPI renders it and the contents of the wheel; `make dist` repeats the last two on
the release files. The README shows the state of the documentation build.
