<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog fragments
-->

# Changelog fragments

Each user-visible change adds one fragment here, named `<topic>.<type>.md`. The topic is lower case with hyphens; the type is `added`, `changed`, `fixed`, `removed` or `security`. The fragment starts with the source header of this file, under its own last line, and then holds only the text of the entry.

`make changelog VERSION=X.Y.Z` compiles the entries into `CHANGELOG.md` for a release, without their headers, and removes the fragments. A release tag is refused while a fragment is left.
