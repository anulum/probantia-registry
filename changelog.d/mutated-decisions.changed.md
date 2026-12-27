<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

`make preflight` weakens every decision of the package and not only the `if` statements that leave a function: also
comparisons, `and`, `or` and `not`, both sides of a conditional expression, the filter of a comprehension and every other
`if`. The expectations state the number of these decisions for each module.
