-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Commercial license available
-- © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
-- © Code 2020–2026 Miroslav Šotek. All rights reserved.
-- ORCID: 0009-0009-3560-0851
-- Contact: www.anulum.li | protoscience@anulum.li
-- PROBANTIA-REGISTRY — the report on the descriptor
import Proofs.Canonical

/-! The report on a descriptor names this repository, what the package implements and no claim. -/

namespace Proofs.Describe

open Proofs.Canonical (Value)

/-- The repository that the package describes. -/
def repository : String := "PROBANTIA-REGISTRY"

/-- How far the package is. -/
def maturity : String := "computational_prototype"

/-- The implemented capabilities. -/
def capabilities : List String := ["append-only-history", "evidence-graph", "record-queries",
  "record-store", "registration-order", "store-validation"]

/-- The schemas that these capabilities own. -/
def qualified : List String := ["probantia_registry.graph_draft.v1"]

/-- What the report says about the repository. -/
structure Report where
  repository : String
  maturity : String
  capabilities : List String
  qualified : List String
  claims : List String
  lifecycle : String
  planned : List String
  remote : String
deriving DecidableEq, Repr

/-- The texts of a list that holds nothing else. -/
def texts : List Value → Option (List String)
  | [] => some []
  | .string text :: rest => (texts rest).map (text :: ·)
  | _ :: _ => none

/-- The id that a declared capability has. -/
def capabilityId : Value → Option String
  | .object entries => match entries.lookup "capability_id" with
    | some (.string id) => some id
    | _ => none
  | _ => none

/-- The ids of a list of capabilities that all have one. -/
def ids : List Value → Option (List String)
  | [] => some []
  | entry :: rest => match capabilityId entry, ids rest with
    | some id, some others => some (id :: others)
    | _, _ => none

/-- The five fields of a descriptor that bound what the package says. -/
structure Bounded (entries : List (String × Value)) : Prop where
  name : entries.lookup "repository_name" = some (.string repository)
  maturity : entries.lookup "evidence_maturity" = some (.string maturity)
  capabilities : ∃ items, entries.lookup "capabilities" = some (.array items) ∧ ids items = some capabilities
  qualified : entries.lookup "qualified_owned_schema_ids" = some (.array (qualified.map .string))
  claims : entries.lookup "claims" = some (.array [])

/-- Whether a field holds this text. -/
def isText (text : String) : Option Value → Bool
  | some (.string value) => value == text
  | _ => false

/-- Whether a field holds a list that this function reads as these texts. -/
def isList (read : List Value → Option (List String)) (expected : List String) : Option Value → Bool
  | some (.array items) => read items == some expected
  | _ => false

/-- The text of a field. -/
def text : Option Value → Option String
  | some (.string value) => some value
  | _ => none

/-- The report on a descriptor; `none` is a refusal. -/
def describe : Value → Option Report
  | .object entries =>
    if isText repository (entries.lookup "repository_name") &&
        isText maturity (entries.lookup "evidence_maturity") &&
        isList ids capabilities (entries.lookup "capabilities") &&
        isList texts qualified (entries.lookup "qualified_owned_schema_ids") &&
        isList texts [] (entries.lookup "claims") then
      match entries.lookup "planned_owned_schema_ids", text (entries.lookup "lifecycle"),
          text (entries.lookup "public_remote") with
      | some (.array items), some lifecycle, some remote => (texts items).map fun planned =>
          ⟨repository, maturity, capabilities, qualified, [], lifecycle, planned, remote⟩
      | _, _, _ => none
    else none
  | _ => none

theorem isText_exact {value : String} {field : Option Value} :
    isText value field = true ↔ field = some (.string value) := by
  unfold isText; split <;> simp_all

theorem isList_exact {read : List Value → Option (List String)} {expected : List String} {field : Option Value} :
    isList read expected field = true ↔ ∃ items, field = some (.array items) ∧ read items = some expected := by
  unfold isList; split
  · simp only [beq_iff_eq, Option.some.injEq, Value.array.injEq, exists_eq_left']
  · rename_i other
    simp only [Bool.false_eq_true, false_iff, not_exists, not_and]
    exact fun items same => absurd same (other items)

theorem texts_exact : ∀ {items : List Value} {expected : List String},
    texts items = some expected ↔ items = expected.map .string
  | [], expected => by cases expected <;> simp [texts]
  | item :: rest, expected => by
    cases item <;> cases expected <;> simp [texts, texts_exact (items := rest)]
    exact and_comm

/-- Every accepted descriptor names this repository, its maturity, what the package implements and no claim. -/
theorem described_bounded {entries : List (String × Value)} {report : Report}
    (accepted : describe (.object entries) = some report) : Bounded entries := by
  simp only [describe] at accepted
  split at accepted
  · rename_i held
    simp only [Bool.and_eq_true, isText_exact, isList_exact, texts_exact] at held
    obtain ⟨⟨⟨⟨name, maturity⟩, declared⟩, ⟨_, schemas, rfl⟩⟩, ⟨_, claims, rfl⟩⟩ := held
    exact ⟨name, maturity, declared, schemas, claims⟩
  · contradiction

/-- A descriptor that differs in one of the five fields is refused. -/
theorem other_refused {entries : List (String × Value)} (other : ¬Bounded entries) :
    describe (.object entries) = none := by
  cases result : describe (.object entries) with
  | none => rfl
  | some report => exact absurd (described_bounded result) other

/-- Every report names this repository, its maturity, what the package implements and no claim. -/
theorem report_exact {value : Value} {report : Report} (accepted : describe value = some report) :
    report.repository = repository ∧ report.maturity = maturity ∧ report.capabilities = capabilities ∧
      report.qualified = qualified ∧ report.claims = [] := by
  unfold describe at accepted
  split at accepted
  · split at accepted
    · split at accepted
      · obtain ⟨planned, _, rfl⟩ := Option.map_eq_some_iff.mp accepted
        exact ⟨rfl, rfl, rfl, rfl, rfl⟩
      · contradiction
    · contradiction
  · contradiction

end Proofs.Describe
