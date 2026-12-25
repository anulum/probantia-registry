<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

ShellCheck reads every tracked shell script in the style check and the commit hook, and every step of the workflows
through Actionlint. It is a selected native tool with pinned digests. The lines of two scripts that
could lose the exit status of a command or use a name without a value are repaired. Neither a settings file nor the
variable SHELLCHECK_OPTS changes the check.
