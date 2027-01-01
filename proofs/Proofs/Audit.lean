-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Commercial license available
-- © Concepts 1996–2027 Miroslav Šotek. All rights reserved.
-- © Code 2020–2027 Miroslav Šotek. All rights reserved.
-- ORCID: 0009-0009-3560-0851
-- Contact: www.anulum.li | protoscience@anulum.li
-- PROBANTIA-REGISTRY — the axioms on which the statements rest
import Lean.Elab.Command
import Proofs.Canonical
import Proofs.Describe
import Proofs.ExitCode
import Proofs.Integers

/-! No statement of these files rests on anything but the three axioms of Lean's own library. -/

open Lean Elab Command

/-- The statements that the documentation names. -/
def statements : List Name := [
  ``Proofs.Canonical.canonical_order_free,
  ``Proofs.Canonical.members_strict,
  ``Proofs.Integers.read_exact,
  ``Proofs.ExitCode.emit_never_lowers,
  ``Proofs.ExitCode.emit_exact,
  ``Proofs.ExitCode.run_exact,
  ``Proofs.Describe.described_bounded,
  ``Proofs.Describe.other_refused,
  ``Proofs.Describe.report_exact]

/-- The axioms of Lean's library; `sorryAx` and the axioms of compiled code are none of them. -/
def admitted : List Name := [``propext, ``Classical.choice, ``Quot.sound]

/-- Gather the axioms below a declaration, and every name that was visited, from the declarations themselves.

`Lean.collectAxioms` answers for an imported module from a table that this module wrote when it was compiled, and a
module can write a false one. -/
partial def gather (environment : Environment) (name : Name) : StateM (NameSet × NameSet) Unit := do
  if (← get).2.contains name then return
  modify fun (axioms, visited) => (axioms, visited.insert name)
  match environment.find? name with
  | none => modify fun (axioms, visited) => (axioms.insert name, visited)
  | some found =>
    if found matches .axiomInfo _ then
      modify fun (axioms, visited) => (axioms.insert name, visited)
    found.type.getUsedConstants.forM (gather environment)
    if let some value := found.value? (allowOpaque := true) then
      value.getUsedConstants.forM (gather environment)
    if let .inductInfo made := found then made.ctors.forM (gather environment)

run_cmd do
  let environment ← getEnv
  let mut read := 0
  let mut state : NameSet × NameSet := ({}, {})
  for (place, content) in environment.header.moduleNames.zip environment.header.moduleData do
    unless (`Proofs).isPrefixOf place do continue
    for name in content.constNames do
      read := read + 1
      if (environment.find? name) matches some (.axiomInfo _) then throwError "{name} is an axiom"
      -- What was visited before rests on nothing else, or the audit had ended there.
      let ((), after) := (gather environment name).run state
      state := after
      for used in state.1.toList do
        unless admitted.contains used do throwError "{name} rests on {used}"
  for name in statements do
    unless (environment.find? name).any (·.isTheorem) do throwError "{name} is no theorem"
  if read < statements.length then throwError "only {read} declarations were read"
