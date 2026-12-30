-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Commercial license available
-- © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
-- © Code 2020–2026 Miroslav Šotek. All rights reserved.
-- ORCID: 0009-0009-3560-0851
-- Contact: www.anulum.li | protoscience@anulum.li
-- PROBANTIA-REGISTRY — the range of an integer
/-! An integer is accepted exactly when it lies in the I-JSON range, although long texts are refused unread. -/

namespace Proofs.Integers

/-- The largest integer that every reader of I-JSON holds exactly. -/
def limit : Nat := 9007199254740991

/-- The number of its digits; a longer text is refused before it is read as a number. -/
def limitDigits : Nat := 16

/-- The number that decimal digits write, the first one being the highest. -/
def number : List (Fin 10) → Nat := List.foldl (fun n digit => 10 * n + digit.val) 0

/-- The integer that a sign and digits write. -/
def signed (negative : Bool) (digits : List (Fin 10)) : Int :=
  if negative then -(number digits : Int) else number digits

/-- What a reader makes of the text of an integer; `none` is a refusal. -/
def read (negative : Bool) (digits : List (Fin 10)) : Option Int :=
  if digits.length > limitDigits then none
  else if -(limit : Int) ≤ signed negative digits ∧ signed negative digits ≤ limit then
    some (signed negative digits)
  else none

theorem foldl_ge (digits : List (Fin 10)) : ∀ start : Nat,
    start * 10 ^ digits.length ≤ digits.foldl (fun n digit => 10 * n + digit.val) start := by
  induction digits with
  | nil => intro start; simp
  | cons digit rest ih =>
    intro start
    have step := ih (10 * start + digit.val)
    simp only [List.foldl_cons, List.length_cons, Nat.pow_succ]
    refine Nat.le_trans ?_ step
    rw [Nat.mul_comm (10 ^ rest.length) 10, ← Nat.mul_assoc, Nat.mul_comm start 10]
    exact Nat.mul_le_mul_right _ (Nat.le_add_right _ _)

/-- A number whose first digit is not zero has at least the value of its length. -/
theorem number_ge (digit : Fin 10) (rest : List (Fin 10)) (first : digit.val ≠ 0) :
    10 ^ rest.length ≤ number (digit :: rest) := by
  have bound := foldl_ge rest digit.val
  have start : 10 * 0 + digit.val = digit.val := by omega
  simp only [number, List.foldl_cons, start]
  exact Nat.le_trans (Nat.le_mul_of_pos_left _ (Nat.pos_of_ne_zero first)) bound

/-- JSON writes no zero in front of another digit. -/
def WellFormed : List (Fin 10) → Prop
  | [] => False
  | digit :: rest => digit.val ≠ 0 ∨ rest = []

/-- A text that is refused unread writes a number outside the range. -/
theorem long_is_large {digits : List (Fin 10)} (form : WellFormed digits)
    (long : digits.length > limitDigits) : limit < number digits := by
  match digits, form with
  | digit :: rest, form =>
    simp only [limitDigits, List.length_cons] at long
    rcases form with first | nothing
    · have bound := number_ge digit rest first
      have power : 10 ^ 16 ≤ 10 ^ rest.length := Nat.pow_le_pow_right (by omega) (by omega)
      simp only [limit]
      omega
    · subst nothing; simp at long

/-- An integer is accepted exactly when it lies in the range, and it is read as itself. -/
theorem read_exact (negative : Bool) {digits : List (Fin 10)} (form : WellFormed digits) (value : Int) :
    read negative digits = some value ↔
      signed negative digits = value ∧ -(limit : Int) ≤ value ∧ value ≤ limit := by
  unfold read
  split
  · rename_i long
    have large := long_is_large form long
    constructor
    · intro impossible; contradiction
    · rintro ⟨rfl, low, high⟩
      unfold signed at low high
      split at low <;> simp_all <;> omega
  · split
    · rename_i inside
      constructor
      · intro same
        injection same with same
        exact ⟨same, same ▸ inside.1, same ▸ inside.2⟩
      · rintro ⟨rfl, _⟩; rfl
    · rename_i outside
      constructor
      · intro impossible; contradiction
      · rintro ⟨rfl, inside⟩; exact absurd inside outside

end Proofs.Integers
