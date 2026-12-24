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

The package installs one command, named after the project. Its one subcommand group is `describe`:

```text
probantia-registry describe
probantia-registry --help
```

Everything after the group name goes unchanged to that group, which prints one JSON report and chooses the exit code: 0 when described, 2 when refused, 3 when an input is unavailable or the report cannot be written and 4 for an invalid invocation. A missing or unknown group is an invalid invocation. See the [describe reference](describe.md) for the `describe` group.

::: probantia_registry.command
