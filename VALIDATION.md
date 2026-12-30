<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

# Validation

This checkout's repository foundation is under qualification. Another repository's tests or coverage do not qualify it.

**Not qualified here:**

- any record schema;
- any store, roster or projection;
- any stored record.

## Maintained scope

The Python repository controls and their dedicated tests are enrolled in:

- Ruff linting and formatting;
- strict mypy;
- native NumPy-style documentation;
- statement and branch coverage.

**Coverage target:** full meaningful coverage of every maintained source file.

**Test surface:** each repository control exposes a public entry point tested on both success and refusal paths.

## Local and CI entry points

- **Environment:** the selected interpreter and hash-locked dependencies in [Contributing](CONTRIBUTING.md).
- **Named make targets:** inspect their declared local scopes only.
- **Full runs:** full `make ci` and `make preflight` belong in CI or in an admitted pre-push environment.
- **Partial preflight:** records omitted checks as not run and never clears whole-repository acceptance.
- **Public CI:** runs on public material only.

## Evidence limits

- **Projections.** A projection is correct only for the rights and audience it was generated for.
- **Workflows.** A static workflow policy check is not hosted execution.

**Proved statements.** Nine statements about the canonical form, integers, exit codes and the packaged descriptor are proved with Lean, and the tests compare the package with the proved functions on 261 cases. The page `docs/proofs.md` names each statement and what stays outside.

**The maintained repository controls do not establish:**

- domain correctness;
- a package release;
- hosted acceptance.
