-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Commercial license available
-- © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
-- © Code 2020–2026 Miroslav Šotek. All rights reserved.
-- ORCID: 0009-0009-3560-0851
-- Contact: www.anulum.li | protoscience@anulum.li
-- PROBANTIA-REGISTRY — the exit code of the command
/-! A report that cannot be written never lowers the exit code of the command. -/

namespace Proofs.ExitCode

/-- The exit code after one report: a destination that fails turns it into 3 or higher. -/
def emit (written : Bool) (code : Nat) : Nat := if written then code else max 3 code

/-- The state of the standard output of a process. -/
inductive Output where
  | absent
  | failing
  | working
deriving DecidableEq, Repr

/-- The exit code of the process, from the code of the command and the state of its output. -/
def run (output : Output) (code : Nat) : Nat :=
  match output with
  | .absent => max 3 (emit true code)
  | .failing => max 3 (emit false code)
  | .working => emit true code

/-- A report that cannot be written never lowers the exit code. -/
theorem emit_never_lowers (written : Bool) (code : Nat) : code ≤ emit written code := by
  unfold emit; split <;> omega

/-- A report that was not written gives 3 or higher, and one that was written keeps the code. -/
theorem emit_exact (code : Nat) : 3 ≤ emit false code ∧ emit true code = code := by
  constructor
  · simp only [emit, Bool.false_eq_true, ite_false]; omega
  · simp only [emit, ite_true]

/-- The process never ends with less than the command said, and with 3 or higher without its output. -/
theorem run_exact (output : Output) (code : Nat) :
    code ≤ run output code ∧ (output ≠ .working → 3 ≤ run output code) ∧ run .working code = code := by
  cases output <;> simp [run, emit] <;> omega

end Proofs.ExitCode
