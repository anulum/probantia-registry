<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — changelog entry
-->

The documentation is published at <https://anulum.github.io/probantia-registry/>: a workflow builds each push to main as the site of its minor version
and adds it to the branch `gh-pages`, beside the earlier versions. The job that may write to the repository runs only
git. The documentation check resolves rendered links from the site's own path and refuses one that leaves it. A test
holds the declared range of Python versions to the versions the workflows run. Every page carries the reservation of text
and data mining that `NOTICE.md` makes.
