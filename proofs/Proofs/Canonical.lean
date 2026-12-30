-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Commercial license available
-- © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
-- © Code 2020–2026 Miroslav Šotek. All rights reserved.
-- ORCID: 0009-0009-3560-0851
-- Contact: www.anulum.li | protoscience@anulum.li
-- PROBANTIA-REGISTRY — the canonical text of a JSON value
/-! The canonical text of a JSON value does not depend on the order in which members are given. -/

namespace Proofs.Canonical

/-- The largest integer that every reader of I-JSON holds exactly. -/
def integerLimit : Int := 9007199254740991

/-- The deepest accepted nesting. -/
def depthLimit : Nat := 64

/-- A value of the strict space: no fractions, and no lone surrogates, which `Char` does not have. -/
inductive Value where
  | null
  | boolean (value : Bool)
  | integer (value : Int)
  | string (text : String)
  | array (items : List Value)
  | object (members : List (String × Value))

/-- The UTF-16 code units of one character. -/
def unitsOf (c : Char) : List Nat :=
  if c.toNat < 0x10000 then [c.toNat]
  else [0xD800 + (c.toNat - 0x10000) / 0x400, 0xDC00 + (c.toNat - 0x10000) % 0x400]

/-- The UTF-16 code units of a key. -/
def units : List Char → List Nat
  | [] => []
  | c :: cs => unitsOf c ++ units cs

variable {α : Type}

/-- The order of members: the UTF-16 code units of their keys, compared from the left. -/
def before (a b : String × α) : Bool := decide (units a.1.toList ≤ units b.1.toList)

/-- The members of an object in the canonical order. -/
def members (entries : List (String × α)) : List (String × α) := entries.mergeSort before

/-- One lower-case hexadecimal digit. -/
def hexDigit (n : Nat) : Char := "0123456789abcdef".toList.getD n '0'

/-- The text of one character inside a string. -/
def escape (c : Char) : String :=
  if c = '"' then "\\\"" else if c = '\\' then "\\\\"
  else if c.toNat = 8 then "\\b" else if c.toNat = 12 then "\\f" else if c.toNat = 10 then "\\n"
  else if c.toNat = 13 then "\\r" else if c.toNat = 9 then "\\t"
  else if c.toNat < 32 then "\\u00" ++ String.ofList [hexDigit (c.toNat / 16), hexDigit (c.toNat % 16)]
  else c.toString

/-- The text of a string or key. -/
def quote (text : String) : String := "\"" ++ String.join (text.toList.map escape) ++ "\""

/-- All the texts, unless one of them was refused. -/
def all : List (Option String) → Option (List String)
  | [] => some []
  | none :: _ => none
  | some text :: rest => (all rest).map (text :: ·)

/-- The text of one member, unless its value was refused. -/
def member (entry : String × Option String) : Option String :=
  entry.2.map fun text => quote entry.1 ++ ":" ++ text

mutual
/-- The canonical text of a value at a depth, as `canonical_bytes` writes it; `none` is a refusal. -/
def write (depth : Nat) : Value → Option String
  | .null => if depth ≤ depthLimit then some "null" else none
  | .boolean value => if depth ≤ depthLimit then some (if value then "true" else "false") else none
  | .integer value =>
    if depth ≤ depthLimit ∧ -integerLimit ≤ value ∧ value ≤ integerLimit then some (toString value)
    else none
  | .string text => if depth ≤ depthLimit then some (quote text) else none
  | .array items =>
    if depth ≤ depthLimit then
      (all (writeItems (depth + 1) items)).map fun texts => "[" ++ ",".intercalate texts ++ "]"
    else none
  | .object entries =>
    if depth ≤ depthLimit then
      (all ((members (writeMembers (depth + 1) entries)).map member)).map fun texts =>
        "{" ++ ",".intercalate texts ++ "}"
    else none
/-- The texts of the entries of an array. -/
def writeItems (depth : Nat) : List Value → List (Option String)
  | [] => []
  | value :: rest => write depth value :: writeItems depth rest
/-- The keys of an object with the texts of their values. -/
def writeMembers (depth : Nat) : List (String × Value) → List (String × Option String)
  | [] => []
  | (key, value) :: rest => (key, write depth value) :: writeMembers depth rest
end

/-- The canonical text of a document. -/
def canonical (value : Value) : Option String := write 1 value

theorem char_range (c : Char) : c.toNat < 0xD800 ∨ (0xDFFF < c.toNat ∧ c.toNat < 0x110000) := c.valid

theorem char_eq {c d : Char} (same : c.toNat = d.toNat) : c = d := Char.ext (UInt32.toNat_inj.mp same)

/-- The first character can be read back from the units. -/
theorem unitsOf_append {c d : Char} {r s : List Nat} (h : unitsOf c ++ r = unitsOf d ++ s) :
    c = d ∧ r = s := by
  have hc := char_range c
  have hd := char_range d
  unfold unitsOf at h
  split at h <;> split at h <;> simp only [List.cons_append, List.nil_append, List.cons.injEq] at h
  · exact ⟨char_eq h.1, h.2⟩
  · omega
  · omega
  · exact ⟨char_eq (by omega), h.2.2⟩

theorem unitsOf_ne_nil (c : Char) : unitsOf c ≠ [] := by
  unfold unitsOf; split <;> simp

/-- Two keys with the same units are the same key. -/
theorem units_injective : ∀ {a b : List Char}, units a = units b → a = b
  | [], [], _ => rfl
  | [], d :: _, h => absurd (List.append_eq_nil_iff.mp h.symm).1 (unitsOf_ne_nil d)
  | c :: _, [], h => absurd (List.append_eq_nil_iff.mp h).1 (unitsOf_ne_nil c)
  | c :: cs, d :: ds, h => by
    obtain ⟨rfl, t⟩ := unitsOf_append h
    rw [units_injective t]

theorem members_sorted (entries : List (String × α)) :
    (members entries).Pairwise (fun a b => before a b) := by
  apply List.pairwise_mergeSort
  · intro a b c h k
    simp only [before, decide_eq_true_eq] at *
    exact List.le_trans h k
  · intro a b
    simp only [before, Bool.or_eq_true, decide_eq_true_eq]
    exact List.le_total _ _

/-- In an object without a repeated key, a key names one member. -/
theorem key_unique : ∀ {l : List (String × α)}, (l.map (·.1)).Nodup → ∀ {a b : String × α},
    a ∈ l → b ∈ l → a.1 = b.1 → a = b
  | x :: l, unique, a, b, ha, hb, same => by
    simp only [List.map_cons, List.nodup_cons, List.mem_map, not_exists, not_and] at unique
    rcases List.mem_cons.mp ha with ea | ia <;> rcases List.mem_cons.mp hb with eb | ib
    · rw [ea, eb]
    · exact absurd (by rw [← same, ea]) (unique.1 b ib)
    · exact absurd (by rw [same, eb]) (unique.1 a ia)
    · exact key_unique unique.2 ia ib same

/-- Members given in another order come out in the same order, because no key repeats. -/
theorem members_perm {xs ys : List (String × α)} (p : xs.Perm ys) (unique : (xs.map (·.1)).Nodup) :
    members xs = members ys := by
  apply List.Perm.eq_of_pairwise _ (members_sorted xs) (members_sorted ys)
  · exact (List.mergeSort_perm xs _).trans (p.trans (List.mergeSort_perm ys _).symm)
  · intro a b ha hb h k
    simp only [before, decide_eq_true_eq] at h k
    have same : a.1 = b.1 := String.toList_inj.mp (units_injective (List.le_antisymm h k))
    have ma : a ∈ xs := (List.mergeSort_perm xs _).mem_iff.mp ha
    have mb : b ∈ xs := p.mem_iff.mpr ((List.mergeSort_perm ys _).mem_iff.mp hb)
    exact key_unique unique ma mb same

theorem writeItems_eq (depth : Nat) (items : List Value) :
    writeItems depth items = items.map (write depth) := by
  induction items with
  | nil => simp [writeItems]
  | cons value rest ih => simp [writeItems, ih]

theorem writeMembers_eq (depth : Nat) (entries : List (String × Value)) :
    writeMembers depth entries = entries.map fun m => (m.1, write depth m.2) := by
  induction entries with
  | nil => simp [writeMembers]
  | cons m rest ih => obtain ⟨key, value⟩ := m; simp [writeMembers, ih]

/-- Two values that differ in nothing but the order in which members are given, at any depth. -/
inductive Reordered : Value → Value → Prop
  | same (value : Value) : Reordered value value
  | trans {a b c : Value} : Reordered a b → Reordered b c → Reordered a c
  | members {xs ys : List (String × Value)} : xs.Perm ys → (xs.map (·.1)).Nodup →
      Reordered (.object xs) (.object ys)
  | entry {a b : Value} (front back : List Value) : Reordered a b →
      Reordered (.array (front ++ a :: back)) (.array (front ++ b :: back))
  | member {a b : Value} (front back : List (String × Value)) (key : String) : Reordered a b →
      Reordered (.object (front ++ (key, a) :: back)) (.object (front ++ (key, b) :: back))

theorem write_reordered {a b : Value} (h : Reordered a b) : ∀ depth, write depth a = write depth b := by
  induction h with
  | same => intro; rfl
  | trans _ _ first second => intro depth; rw [first, second]
  | @members xs ys p unique =>
    intro depth
    have sorted : Canonical.members (writeMembers (depth + 1) xs) =
        Canonical.members (writeMembers (depth + 1) ys) := by
      apply members_perm
      · rw [writeMembers_eq, writeMembers_eq]; exact p.map _
      · rw [writeMembers_eq, List.map_map]; exact unique
    simp only [write, sorted]
  | entry front back _ ih => intro depth; simp only [write, writeItems_eq, List.map_append, List.map_cons, ih]
  | member front back key _ ih =>
    intro depth; simp only [write, writeMembers_eq, List.map_append, List.map_cons, ih]

/-- The canonical text of a document does not depend on the order in which members are given. -/
theorem canonical_order_free {a b : Value} (h : Reordered a b) : canonical a = canonical b :=
  write_reordered h 1

/-- The keys of an object come out strictly increasing in the order of their UTF-16 code units. -/
theorem members_strict (entries : List (String × α)) (unique : (entries.map (·.1)).Nodup) :
    (members entries).Pairwise (fun a b => units a.1.toList < units b.1.toList) := by
  have nodup : ((members entries).map (·.1)).Nodup :=
    ((List.mergeSort_perm entries _).map _).nodup_iff.mpr unique
  have both := (members_sorted entries).and (List.pairwise_map.mp nodup)
  apply both.imp
  rintro a b ⟨le, ne⟩
  simp only [before, decide_eq_true_eq] at le
  rcases List.le_iff_lt_or_eq.mp le with lt | eq
  · exact lt
  · exact absurd (String.toList_inj.mp (units_injective eq)) ne

end Proofs.Canonical
