<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

Development, checks and releases move from CPython 3.13.16 to 3.13.18, which repairs security faults of the standard
library. The package still admits 3.13.16, and the lane with the lowest versions now runs its tests on that release.
The interpreter that must be refused moves to 3.12.16. Eight packages of the development lock, among them basedpyright
1.40.3 and tomlrt 2.4.0, and the images of the fuzzing engine move to their newest releases.
