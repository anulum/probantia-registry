<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

The weekly check on the next CPython leaves out typeguard 4.8.0. That release imports a name which CPython 3.16 reports
as deprecated, and the check treats every warning as an error. Any other release of typeguard is taken as before.
