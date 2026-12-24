<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

The external link check on GitHub names a refusal by the funding page as not verified instead of failing for it: the
page answers readers and refuses some of GitHub's machines with 403. Every other failed link still fails the run, and so
does any other failure of that page. `make link-check` makes no exception.
