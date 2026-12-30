# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — package identity
"""Probantia Registry: a store of scientific records that only ever grows, and its checks.

:mod:`probantia_registry.store` writes and reads records in a folder,
:mod:`probantia_registry.validation` checks a whole store, and :mod:`probantia_registry.history`
checks in its git history that records were only added. :mod:`probantia_registry.describe` prints
the repository's declared state.
"""

__all__ = ["__version__"]

__version__ = "0.0.2"
