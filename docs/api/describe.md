<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — describe reference
-->

# Declared state

The `describe` group of the [`probantia-registry` command](command.md) prints the repository's declared state as the package ships it: the repository, the distribution and version, the lifecycle, the prototype maturity, the implemented capabilities, no claim, no qualified and the planned record schemas, the public remote and the concept DOI, with a statement of what the package does and does not do. It reads the packaged descriptor strictly and refuses one that names another repository, maturity or capability, a qualified schema or a claim.

```text
probantia-registry describe
```

It prints one JSON report and exits 0 when described, 2 when the packaged descriptor is refused, 3 when it is unavailable or the report cannot be written and 4 for an invalid invocation. The report's `status` says which.

| Code in the report | Exit code | Meaning |
| --- | --- | --- |
| `descriptor_not_selected` | 2 | The descriptor names another repository, maturity or capability, a qualified schema or a claim, or one of its fields has another type. |
| `descriptor_not_strict_json` | 2 | The descriptor is not strict JSON. |
| `descriptor_unavailable` | 3 | The package holds no readable descriptor. |
| `invalid_arguments` | 4 | The command was called with an argument it does not take. |

::: probantia_registry.describe
