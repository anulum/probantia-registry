<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

The package holds its first capabilities: a store of records and two checks of it. `probantia_registry.store` writes
each node, edge, event reference and archived original once, under the SHA-256 of its bytes and beside a sidecar, and
reads it back through the record package of Probantia Admission. The command `probantia-registry store validate` reads a
whole store and lists every finding in one fixed order, with 23 reasons. `probantia-registry store check` also compares
every commit of the store's git history with its parents and names each record that was rewritten, deleted, renamed or
replaced, also when a merge hides it. Both exit 0 when the store is sound, 2 for findings and 3 when something could not
be read.
`describe` now reports these three capabilities and the prototype maturity. The timing report times the check of a store
beside reading the same files. The package needs `probantia-admission`, from
0.1.0 and below 0.2, which the installer brings with it, and, for the history, git.
