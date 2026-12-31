<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

`probantia-registry graph add` takes many records into a store from one draft, a JSON file in which each record has a
name and the names stand where a record holds a digest. It computes the digests, holds the new records together with
those of the store and adds all of them or none. `graph check` does the same without writing. The package ships the
JSON Schema of a draft, `probantia_registry.graph_draft.v1`.
