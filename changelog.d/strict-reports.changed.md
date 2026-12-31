<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

A report never holds `NaN` or an infinite number, which JSON does not have: writing one is an error now. None could get
there before either, because every reader of the package refuses it. A build of the proofs by hand is as strict as
`make proofs`: every warning is an error.
