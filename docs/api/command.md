<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — command reference
-->

# The probantia-registry command

The package installs one command, named after the project. Its four subcommand groups are `describe`, `graph`, `query` and `store`:

```text
probantia-registry describe
probantia-registry graph check STORE DRAFT
probantia-registry graph add STORE DRAFT
probantia-registry query hypothesis STORE SHA256 [COMMIT]
probantia-registry query experiment STORE SHA256 [COMMIT]
probantia-registry query model STORE MODEL VERSION [COMMIT]
probantia-registry query chronology STORE FORECAST TRUST [COMMIT]
probantia-registry query support STORE SHA256 [COMMIT]
probantia-registry store add STORE record|event_reference|original FILE...
probantia-registry store validate STORE
probantia-registry store check STORE HEAD [BASE]
probantia-registry --help
```

Everything after the group name goes unchanged to that group, which prints one JSON report, or its usage for `--help`, and chooses the exit code: 0 when described, answered, added or sound, 2 when refused or when something was found, 3 when an input could not be read or the report cannot be written and 4 for an invalid invocation, also when its report cannot be written. A missing or unknown group is an invalid invocation. See the [describe reference](describe.md), the [question reference](questions.md), the [chronology reference](chronology.md) and the [store reference](store.md).

::: probantia_registry.command
