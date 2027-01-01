<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2027 Miroslav Šotek. All rights reserved.
© Code 2020–2027 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — what is proved about the package
-->

# What is proved

Some statements that this documentation makes about the package are proved with [Lean](https://lean-lang.org/) for every input, and not only tried on examples. This page names each of them, the function of the package that it is about, and what the proofs leave open.

A proof speaks about a function written in Lean, not about the Python text. Two things join them:

- **The same cases.** The proved functions answer 271 cases, which make up small complete families: for example every order of four keys, or a descriptor with each of its fields left out or replaced by other values. The answers are tracked in `tests/proved_cases.json`. A test gives every case to the functions of the package and compares the answers, on every supported CPython.
- **The same check for both.** The workflow *Proofs* builds the proofs with a pinned release of Lean, lets Lean compute the answers again and refuses a tracked file that differs.

## The statements

The names stand in `proofs/Proofs/`, below the namespace `Proofs`.

| Statement | Proved as | About |
|---|---|---|
| The canonical text of a document does not depend on the order in which its members are given. | `Canonical.canonical_order_free` | the canonical form of JSON |
| The keys of an object come out strictly increasing by their UTF-16 code units. | `Canonical.members_strict` | the same |
| An integer is accepted exactly when it lies between −(2⁵³ − 1) and 2⁵³ − 1, although longer texts are refused before they are read. | `Integers.read_exact` | the strict JSON reader |
| A report that is not written never lowers the exit code. | `ExitCode.emit_never_lowers` | the command |
| A report that is not written gives 3 or higher; one that is written keeps the code. | `ExitCode.emit_exact` | the command |
| The process ends with no less than the command said, and with 3 or higher without its output. | `ExitCode.run_exact` | the installed command |
| An accepted descriptor names this repository, the maturity `computational_prototype`, exactly the capabilities that the package implements, no qualified schema and no claim. | `Describe.described_bounded` | `describe` |
| A descriptor that differs in one of these five fields is refused. | `Describe.other_refused` | `describe` |
| Every report names this repository, the maturity `computational_prototype`, exactly the implemented capabilities, no qualified schema and no claim. | `Describe.report_exact` | `describe` |

Three of them have a condition, which the package checks by itself:

- no object repeats a key (the first two statements); the strict JSON reader refuses such a document;
- an integer is written as JSON writes it, without a zero in front of another digit (`Integers.read_exact`); the strict JSON reader refuses any other text.

`proofs/Proofs/Audit.lean` lists the same names. It refuses to build when one of them is no theorem, or when any declaration of these files rests on more than the three axioms of Lean's own library, `propext`, `Classical.choice` and `Quot.sound`. An unfinished proof and a proof by running compiled code both rest on other ones. It follows the declarations themselves and does not ask the compiled module, which could state its axioms wrongly: `proofs/FalseTable.lean` holds a false theorem that does so, and the check wants the audit to refuse it.

## What stays outside

- **The Python text itself.** The cases show agreement on the inputs that they list. For other inputs it is an inference from the likeness of both functions, which a reader can compare.
- **The syntax of JSON, files and processes.** The proofs begin with a value that has been read, and with a report that was written or not.
- **The store of records and the questions to it.** No statement about them is proved.
- **Everything that is planned.** A statement about a function that does not exist yet would describe a wish.

## Build the proofs

`make proofs` fetches Lean 4.37.1 from its release, compares it with the recorded SHA-256, builds the proofs in a copy below `.tool-cache` with every warning as an error, reads the finished terms again with the checker that comes with Lean, and compares the cases. The download has 0.7 GB and unpacks to about 3.5 GB. The release publishes no signature of its own.

When the package implements another capability, `proofs/Proofs/Describe.lean` names it too, and the new answers in `.tool-cache/proofs/cases.json` become the tracked file.
