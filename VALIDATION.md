<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

# Validation

This checkout's repository foundation is under qualification. Another repository's tests or coverage do not qualify it.

**Not qualified here:**

- any record schema;
- any roster or projection;
- any stored record; this repository keeps none yet.

## Maintained scope

The Python repository controls and their dedicated tests are enrolled in:

- Ruff linting and formatting;
- strict mypy;
- native NumPy-style documentation;
- statement and branch coverage.

**Coverage target:** full meaningful coverage of every maintained source file.

**Test surface:** each repository control exposes a public entry point tested on both success and refusal paths.

## Record store

The first implemented capability writes and reads one record at a time: `probantia_registry.store`, with the event references of `probantia_registry.event_reference`.

**What its tests establish** (`tests/test_store.py`, `tests/test_store_add.py`, `tests/test_event_reference.py`, `tests/test_store_states.py`):

- each of the 21 kinds of node, an edge of each of the 25 kinds, a reference to each of the six kinds of event and archived bytes are stored once and read back, and `sha256sum` accepts every sidecar;
- other bytes under a name, another sidecar, a link, a folder, a pipe, a socket, a second name and one byte too many are refused in reading and in writing, and a refused writing changes nothing;
- a record without its sidecar is not read, and writing the same record again completes it;
- four programs that write one store at the same time leave each file once;
- for drawn sequences of writing, damaging and removing, every reading and every writing agree with a model of the files;
- an event reference is read only in its one form, and no drawn change of its bytes passes for another reference;
- `store add` with the files of a whole study makes the same store as plain file operations do, and one refused or missing file keeps every other one out;
- a file that goes away after the check, taken away in a real process at the first writing, ends the command, and the report says what had been written.

**Limits.** That a file and its folder are synchronised with the disk is not shown by a test, because only a crash of the system would show it. The records of the tests are invented.

## Store validation

The second implemented capability is the check of a whole store, `probantia_registry.validation`, run as `probantia-registry store validate`.

**What its tests establish** (`tests/test_validation.py`, `tests/test_validation_properties.py`, `tests/test_store_command.py`):

- an invented study with every kind of node, edge and event is sound, whether the store wrote it or plain file operations did;
- each reason of the report is given for a fault made for it, with the file, and the whole list of findings is compared each time;
- each node of the study, taken out alone, is named by every record that holds its digest in a field that names a node;
- one drawn byte changed anywhere in a sound store, or a file cut short, is always found;
- the edges on a circle are named, and no others, in drawn graphs and in a ring longer than the interpreter's call depth;
- a writer that is killed leaves at most a record without its sidecar, which the check names and the same writing completes.

**Limits.** The check has no list of what must be there. It verifies no signature, reads no event, compares no times, and does not derive a receipt from its submission.

## Append-only history

The third implemented capability is the check of a store's git history, `probantia_registry.history`, run with the second as `probantia-registry store check`.

**What its tests establish** (`tests/test_history.py`, `tests/test_history_properties.py`, `tests/test_store_command.py`), all on real repositories:

- a rewrite, a deletion, a renaming, another mode, a link in place of a record, a new file that is no plain file, and a record without its sidecar are each found in the commit that made them;
- a deletion on a branch is found although the merge brings the record back, and a merge that drops or changes a record by itself is found as well;
- drawn histories with branches and merges are judged like a plain rule that compares the files of each commit with those of its parents;
- settings of the user and of the repository, replaced and grafted commits and foreign environment variables hide nothing;
- a shallow clone, a missing object, an unknown commit, an answer that is too long and a run that takes too long are never called sound.

**Limits.** The check sees one folder and the commits that the repository holds. A record that was never committed leaves no trace. `BASE` is trusted.

## Record queries

The fourth implemented capability answers what became of a hypothesis, what was tried in an experiment, on what a version of a model rests, and what depends on a single record: `probantia_registry.questions`, run as `probantia-registry query`.

**What its tests establish** (`tests/test_questions.py`, `tests/test_question_properties.py`, `tests/test_support.py`, `tests/test_records.py`, `tests/test_query_command.py`):

- an invented campaign with a supported, a refuted, an undecided, a failed and a never submitted attempt is answered as expectations written by hand say, whichever version of its hypothesis or frame is asked about;
- in drawn stores every hypothesis, frame, request, attempt, verdict, outcome, evaluation, receipt, cost and disposition stands in an answer or among the records that nothing connects;
- in drawn stores the counts equal a second count over the plain JSON files that shares no code with the package, and their parts add up;
- for each record of a study with every kind of node and edge, both sides of it are those that a table written by hand gives; in drawn stores they are those that repeated steps over the plain JSON files find with the table of the reference page;
- in drawn histories each commit answers like a store that was only ever given the files of that commit;
- a store with a fault, a deletion before or after the commit, a folder that is not the newest state, an unknown digest, a digest of another kind and an unknown model version each give the refusal made for them, and never a part of an answer.

**Limits.** The campaign and the drawn stores are invented. An answer knows no order in time beyond the times that receipts and dispositions state, and does not say whether a record may still be used. A record that nobody wrote is missing without a trace.

## Registration order

The fifth implemented capability derives whether a forecast was registered before its outcomes were opened, and which anchor tier shows it: `probantia_registry.chronology`, run as `probantia-registry query chronology`.

**What its tests establish** (`tests/test_chronology.py`, `tests/test_chronology_properties.py`, `tests/test_evidence.py`, `tests/test_log_proof.py`):

- in stores on the disk, each of the fifteen grounds is given for a store made for it: among them an old event of another forecast, a proof for another entry, a proof with a wrong or a missing digest, a head that the opening does not name, and a head that nobody trusts;
- every entry of every log with up to 64 entries is followed to its root, over a tree that the tests build in another way than the package follows it;
- in drawn stores, evidence that is taken away never raises the ceiling that Probantia Admission derives from the answer, whatever the evaluator and the custodian are;
- in drawn stores, the answer for all openings together never gives a higher ceiling than the answer for one of them alone, and an opening whose side is not known makes no difference to the ceiling.

**Limits.** The stores, the events and the logs are invented. That a head was published before the opening is the word of the reader, and that an opening was recorded when it happened is the word of the custodian. Signatures of a log are not checked, and two heads of one log are not compared.

## Evidence graph

The sixth implemented capability takes many records from one draft: `probantia_registry.graph_draft`, run as `probantia-registry graph`.

**What its tests establish** (`tests/test_graph_command.py`, `tests/test_graph_draft_form.py`, `tests/test_graph_properties.py`):

- a study with all 21 kinds of node and every kind of edge, and an invented campaign, written as drafts, give byte for byte the store that the same records give when plain file operations lay them there;
- in drawn graphs every node gets the digest that it has when its author makes one after the other, whatever the order in the draft is, and stands after all nodes that it names;
- a circle of names is found wherever it lies;
- each refusal has a draft made for it that is sound but for one thing, and leaves the store as it was;
- a draft that would leave the store with a finding of `validate` is refused, and one that brings what the store lacked is taken;
- a file that is changed or removed between the check and the writing ends the command at that file, and the report lists what had been written;
- the schema refuses no draft of these that the reader takes, and the reader refuses each that the schema refuses.

**Limits.** The drafts are invented. A digest that an author writes out is not looked up, except where a record must lie in the store. Nothing prevents another program from changing the store between the check and the writing; `store validate` shows it afterwards.

## Local and CI entry points

- **Environment:** the selected interpreter and hash-locked dependencies in [Contributing](CONTRIBUTING.md).
- **Named make targets:** inspect their declared local scopes only.
- **Full runs:** full `make ci` and `make preflight` belong in CI or in an admitted pre-push environment.
- **Partial preflight:** records omitted checks as not run and never clears whole-repository acceptance.
- **Public CI:** runs on public material only.

## Evidence limits

- **Projections.** A projection is correct only for the rights and audience it was generated for.
- **Workflows.** A static workflow policy check is not hosted execution.

**Proved statements.** Nine statements about the canonical form, integers, exit codes and the packaged descriptor are proved with Lean, and the tests compare the package with the proved functions on 271 cases. The page `docs/proofs.md` names each statement and what stays outside.

**The maintained repository controls do not establish:**

- domain correctness;
- a package release;
- hosted acceptance.
