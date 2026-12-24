<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

The repository tools end with their documented exit code when standard output is closed or refuses the report; the
process ended with 120 or 1 before. The shard, release, wheel, scanner and metadata checks refuse a damaged input
by name, where some ended with a traceback. The check of a release refuses a source archive with a changed byte; it
unpacked such an archive before. The timing report leaves open whether the checkout is modified when Git gives no
answer; it said no before.
