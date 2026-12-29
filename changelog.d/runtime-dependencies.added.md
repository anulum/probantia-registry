<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

The checks of this repository now admit a package that needs another one at run time. The software metadata names it
with its versions, the package SBOM with the pinned wheel, and the installation check installs that wheel beside the
built one without an index. The package itself still needs nothing.
