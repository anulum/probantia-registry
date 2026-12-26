<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

Every push to main now shows the measured coverage on Codecov, and the README links to it. The workflow proves itself
with the identity GitHub gives it, so no token is stored. The coverage is still measured and judged by the workflow
itself, which refuses less than 100 %; a failure of the service changes no required result.
