<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

The checks of a release refuse what they passed before: a distribution without its wheel or its source archive; a wheel
that declares a dependency, holds a member twice or under a name that leaves its folder, or differs from the package
files of the checkout; a project file with optional dependencies; a CVSS vector with an unknown or a repeated metric;
and a link check that reached no link. The lifecycle document follows from the changelog and the commit, so a clone
without tags writes the same document. Several unreadable inputs that ended with an interpreter error are reported.
