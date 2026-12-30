<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

Nine statements that the documentation makes about the package are proved with Lean 4.37.1, for every input: about the
canonical form of JSON, the range of integers, exit codes and the packaged descriptor. The proved functions answer 268
cases, and a test compares the package with these answers on every supported CPython. A workflow of its own, *Proofs*,
builds the proofs, allows no axiom outside Lean's own library and computes the cases again; `make proofs` does the same
in a checkout. A page names each statement and what stays outside.
