<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

Tests that named a fault without noticing it now fail for it: refusals are compared by their reason instead of by
their exit code alone, and the package's checks are run on a planted secret, on a release wheel that does not work, on
a link that leaves the source archive and on reports that contradict their exit code.
