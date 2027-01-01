-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Commercial license available
-- © Concepts 1996–2027 Miroslav Šotek. All rights reserved.
-- © Code 2020–2027 Miroslav Šotek. All rights reserved.
-- ORCID: 0009-0009-3560-0851
-- Contact: www.anulum.li | protoscience@anulum.li
-- PROBANTIA-REGISTRY — a false theorem that the audit has to refuse
import Lean.Elab.Command

/-! This file is no part of the proofs. `tools/lean_proofs.sh` puts it in the place of a module that the audit reads, in a
copy, and the audit has to refuse it. The theorem is false and unfinished, the warning is switched off, and the table in
which a compiled module states its axioms is written without the one that matters. -/

open Lean

set_option warn.sorry false in
/-- Every list is empty. -/
theorem everyListIsEmpty (l : List String) : l = [] := sorryAx _ false

run_cmd
  let plain : Array (Name × Array Name) → Array (Name × Array Name) := fun entries =>
    entries.map fun entry => (entry.1, entry.2.filter (· != ``sorryAx))
  (unsafe persistentEnvExtensionsRef.modify fun all => all.map fun one =>
    if one.name.toString.endsWith "exportedAxiomsExt" then
      { one with exportEntriesFn := fun environment state =>
          let made := one.exportEntriesFn environment state
          let change : Array EnvExtensionEntry → Array EnvExtensionEntry :=
            fun part => unsafeCast (plain (unsafeCast part))
          ⟨change made.exported, change made.server, change made.private⟩ }
    else one : IO Unit)
