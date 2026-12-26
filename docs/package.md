<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — package description
-->

# Probantia Registry

Probantia Registry is the repository of a planned part of the Probantia evidence programme. This package is architecture only: it implements no capability yet, and it publishes the repository's declared design so that the design can be inspected from the package itself.

- The command `probantia-registry describe` prints the declared design as one JSON report: the repository, the lifecycle, the architecture-only maturity, no capability and no claim, the seven planned record schemas, the public remote and the concept DOI. It exits 0 when described, 2 when the packaged descriptor is refused, 3 when it is unavailable or the report cannot be written and 4 for an invalid invocation.
- The planned record schemas are declarations, not registered or qualified formats.

The package makes no claim about any result of the planned capabilities. Source, documentation, the validation gates and the archived releases are in the repository at <https://github.com/anulum/probantia-registry>. The licence is AGPL-3.0-or-later; a commercial licence is available.
