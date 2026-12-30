<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

The command `probantia-registry query` asks a store what became of a hypothesis, what was tried in an experiment and on
what a version of a model rests, today or as the store stood at an earlier commit. The answer has every version, every
request and attempt with its end, the verdicts in the words of their domain, the refusals, repairs and withdrawals, and
counts whose parts add up. It lists what no record connects to an experiment. A store or a history with a fault gives no
answer, because the faulty record could be the missing failure. `probantia_registry.questions` gives the same as typed
values, `probantia_registry.records` reads the records of a sound store or of one of its commits, and
`probantia_registry.history` has the new function `state_at`.
