<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

`probantia-registry store add` takes files with records, event references or archived bytes into a store. It checks every
file before it writes the first, writes nodes before edges, replaces nothing, and names the argument at fault. The file
with the trusted heads that `query chronology` reads must be a regular file with one name and at most 16 MiB now; a pipe
no longer makes the command wait.
