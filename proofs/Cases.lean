-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Commercial license available
-- © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
-- © Code 2020–2026 Miroslav Šotek. All rights reserved.
-- ORCID: 0009-0009-3560-0851
-- Contact: www.anulum.li | protoscience@anulum.li
-- PROBANTIA-REGISTRY — the proved functions, applied to the cases of the tests
import Proofs.Canonical
import Proofs.Describe
import Proofs.ExitCode
import Proofs.Integers

/-! The proved functions, applied to small complete families of inputs: one JSON array with a line for each case.

The tests of the package give the same inputs to the functions of the package and compare the answers.
-/

open Proofs Proofs.Canonical

/-- One line: the family, what is given and the answer. -/
def line (family : String) (question answer : Value) : Value :=
  .object [("family", .string family), ("given", question), ("answer", answer)]

/-- Every order of a list. -/
def orders {α : Type} : List α → List (List α)
  | [] => [[]]
  | first :: rest => (orders rest).flatMap fun order =>
      (List.range (order.length + 1)).map fun place => order.take place ++ first :: order.drop place

def strings (texts : List String) : Value := .array (texts.map .string)

/-- A refusal has no answer but its name. -/
def refused (code : String) : Value := .object [("refused", .string code)]

/-! ### Canonical texts

An object is written as the list of its members, so that the file keeps the order in which they are given. -/

/-- A value with its objects as lists of members under the key `members`. -/
partial def spelled : Value → Value
  | .array items => .array (items.map spelled)
  | .object entries => .object [("members", .array (entries.map fun (key, value) =>
      .array [.string key, spelled value]))]
  | scalar => scalar

def canonicalCase (value : Value) : Value :=
  line "canonical" (spelled value) (match canonical value with
    | some text => .string text
    | none => .null)

def character (code : Nat) : String := String.singleton (Char.ofNat code)

/-- Keys whose order in UTF-16 code units differs from the order of their code points. -/
def keys : List String := ["b", "", character 0x10000, character 0xE000]

def number (n : Nat) : Value := .integer (Int.ofNat n)

def orderCases : List Value :=
  (orders keys).map fun order =>
    canonicalCase (.object (order.zipIdx.map fun (key, place) => (key, number place)))

def nestedOrderCases : List Value :=
  let inner := orders [("y", Value.null), ("x", .boolean true), ("xy", .array [])]
  inner.flatMap fun first => [canonicalCase (.array [.object [("k", .object first), ("a", .boolean false)]]),
    canonicalCase (.object [("a", .array [.object first, .string ""]), ("A", number 0)])]

def characterCases : List Value :=
  (List.range 0x24 ++ [0x2F, 0x5C, 0x7F, 0x80, 0xFF, 0x2028, 0xD7FF, 0xE000, 0xFFFF, 0x10000, 0x10FFFF]).map
    fun code => canonicalCase (.object [(character code, .string (character code))])

def integerCases : List Value :=
  [0, 1, -1, 10, integerLimit, integerLimit + 1, -integerLimit, -integerLimit - 1].map fun value =>
    canonicalCase (.object [("n", .array [.string (toString value)]),
      ("text", if -integerLimit ≤ value ∧ value ≤ integerLimit then .integer value else .null)])

/-- Lists inside lists; the number says how many. -/
def nested : Nat → Value
  | 0 => .null
  | depth + 1 => .array [nested depth]

def depthCases : List Value :=
  [0, 1, 62, 63, 64, 65].map fun depth =>
    line "depth" (number depth) (.boolean (canonical (nested depth)).isSome)

/-! ### Integers as texts -/

def digitOf (c : Char) : Fin 10 := Fin.ofNat 10 (c.toNat - '0'.toNat)

def integerCase (text : String) : Value :=
  let negative := text.toList.head? = some '-'
  let digits := (if negative then text.toList.drop 1 else text.toList).map digitOf
  line "integer" (.string text) (match Integers.read negative digits with
    | some value => .integer value
    | none => refused "integer_out_of_range")

def integerTexts : List String :=
  let sizes := ["0", "1", "9", "10", "99", "1000000000000000", "9007199254740990", "9007199254740991",
    "9007199254740992", "9999999999999999", "10000000000000000", "90071992547409910",
    String.ofList (List.replicate 4301 '9')]
  sizes ++ sizes.map fun text => "-" ++ text

/-- Integers given to the canonical text by their digits, because the file itself holds none outside the range. -/
def writtenCases : List Value :=
  [0, 1, -1, 10, integerLimit, integerLimit + 1, -integerLimit, -integerLimit - 1, 10 * integerLimit].map
    fun value => line "written" (.string (toString value)) (match canonical (.integer value) with
      | some text => .string text
      | none => .null)

/-! ### Exit codes -/

def codes : List Nat := [0, 2, 3, 4]

def reportCases : List Value :=
  codes.flatMap fun code => [true, false].map fun written => line "report"
    (.object [("code", number code), ("written", .boolean written)]) (number (ExitCode.emit written code))

/-- The installed command describes its own package, which is whole, so it says 0 or 4. -/
def processCases : List Value :=
  [0, 4].flatMap fun code =>
    [("absent", ExitCode.Output.absent), ("failing", .failing), ("working", .working)].map
      fun (name, output) => line "process"
        (.object [("code", number code), ("output", .string name)]) (number (ExitCode.run output code))

/-! ### The descriptor -/

def capability (id : Value) : Value := .object [("capability_id", id), ("module", .string "here")]

def implemented : List Value := Describe.capabilities.map fun id => capability (.string id)

def schemas : List Value := Describe.qualified.map .string

/-- A descriptor of this repository. -/
def descriptor : List (String × Value) := [
  ("capabilities", .array implemented), ("claims", .array []), ("evidence_maturity", .string Describe.maturity),
  ("lifecycle", .string "release_or_deployment"), ("planned_owned_schema_ids", strings ["a.v1", "b.v1"]),
  ("public_remote", .string "https://example.org"), ("qualified_owned_schema_ids", .array schemas),
  ("repository_name", .string Describe.repository)]

/-- What a field is given in place of its own value; `none` leaves it out. -/
def replacements : List (Option Value) := [none, some .null, some (.boolean false), some (number 0), some (.string ""),
  some (.string "architecture_only"), some (.string "computational_prototype"), some (.string "other"), some (.array []),
  some (strings ["x"]), some (.array [.string "x", number 1]), some (.array [.array []]), some (.object []),
  some (.object [("x", .null)])]

/-- Lists that come near to the right one: another order, one entry less, one more, one twice, one of another kind. -/
def near (own : List Value) (more : List Value) : List (Option Value) :=
  ([own.reverse, own.drop 1, own.dropLast, own ++ own.take 1] ++ more.map (own ++ [·])).map fun items => some (.array items)

/-- The names alone are no capabilities. -/
def nearCapabilities : List (Option Value) :=
  some (strings Describe.capabilities) :: near implemented [capability (.string "x"), capability .null, .object [("module", .string "here")], .null, .string "x"]

def nearSchemas : List (Option Value) := near schemas [.string "x", .null, number 1]

def replaced (key : String) (value : Option Value) : List (String × Value) :=
  descriptor.filterMap fun entry => if entry.1 == key then value.map (key, ·) else some entry

/-- A package that implements nothing does not mention its schemas in the report. -/
def describeCase (value : Value) : Value :=
  line "describe" value (match Describe.describe value with
    | some report => .object ([("repository", .string report.repository), ("evidence_maturity", .string report.maturity),
        ("capabilities", strings report.capabilities), ("claims", strings report.claims),
        ("lifecycle", .string report.lifecycle), ("planned_owned_schema_ids", strings report.planned),
        ("public_remote", .string report.remote)] ++
        if report.capabilities.isEmpty then [] else [("qualified_owned_schema_ids", strings report.qualified)])
    | none => refused "descriptor_not_selected")

/-- Every value once, by its canonical text. -/
def once : List Value → List String → List Value
  | [], _ => []
  | value :: rest, seen => match canonical value with
    | some text => if seen.contains text then once rest seen else value :: once rest (text :: seen)
    | none => once rest seen

def describeCases : List Value :=
  let others := descriptor.flatMap fun (key, _) => replacements.map fun value => .object (replaced key value)
  let nearly := (nearCapabilities.map (replaced "capabilities")) ++ (nearSchemas.map (replaced "qualified_owned_schema_ids"))
  (once ([.object descriptor, .null, .boolean true, number 1, .string "", .array [], .array [.object descriptor],
    .object [], .object (("other", number 1) :: descriptor)] ++ others ++ nearly.map .object) []).map describeCase

def cases : List Value :=
  orderCases ++ nestedOrderCases ++ characterCases ++ depthCases ++ integerTexts.map integerCase ++ writtenCases ++
    reportCases ++ processCases ++ describeCases

/-- One JSON array, with a line for each case. -/
def main : IO UInt32 := do
  match (cases.map canonical).mapM id with
  | some texts => IO.println s!"[\n{",\n".intercalate texts}\n]"; return 0
  | none => IO.eprintln "a case has no canonical text"; return 1
