<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

The package supports CPython 3.14 and 3.15 beside 3.13. For every push to main its tests run on the installed package on
each of them, and once a week on the next CPython while that is in pre-release. The tests of the `describe` command are
now among them; they ran only against the checkout before.
The range follows SPEC 0 of the Scientific Python project: a CPython is supported for three years after its first release.
