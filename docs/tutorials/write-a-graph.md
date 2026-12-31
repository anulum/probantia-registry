<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — tutorial
-->

# Write a graph from one draft

This page takes about ten minutes. It writes a small experiment as one draft, looks at the records that it gives, takes them into a store and asks the store about them. The checks of the repository run every example on this page and compare its output.

## Install the package

The package reads records through Probantia Admission, which the installer brings with it. From a checkout of the repository, with CPython 3.13.16 or later, up to 3.15:

```text
python -m pip install .
probantia-registry graph --help
```

The second command prints the two forms of the `graph` group.

## Lay the files beside each other

The experiment has a plan and a result. Both are files, and the draft lies beside them.

```pycon
>>> import json
>>> import tempfile
>>> from pathlib import Path
>>> folder = tempfile.TemporaryDirectory()
>>> here = Path(folder.name)
>>> written = (here / "plan.md").write_text("Drive the mode ten times and fit the decay.\n")
>>> written = (here / "result.json").write_text('{"damped": true, "runs": 10}\n')

```

## Write the draft

Each record gets a name. Where a record needs the digest of another one, the draft has `$record` with that name; where it needs the digest of a file, `$file` or `$canonical` with the path.

```pycon
>>> nodes = {
...     "idea": {
...         "node_kind": "hypothesis",
...         "payload": {
...             "statement": "The third mode is damped.",
...             "scope": "One model.",
...             "origin": "A review.",
...         },
...     },
...     "frame": {
...         "node_kind": "protocol_frame",
...         "payload": {
...             "version": "0.1",
...             "text_sha256": {"$file": "plan.md"},
...             "domain_choices_sha256": {"$file": "plan.md"},
...             "verdict_sha256s": [],
...             "replay_capsule": {
...                 "environment_kind": "wheelhouse",
...                 "environment_sha256": "3" * 64,
...                 "source_date_epoch": 315532800,
...                 "schema_version": "1.0.0",
...             },
...         },
...     },
...     "request": {
...         "node_kind": "request",
...         "payload": {
...             "frame_sha256": {"$record": "frame"},
...             "question": "Is the third mode damped?",
...             "requested_adapter": "sweep",
...             "expected_result_type": "a yes or a no",
...         },
...     },
...     "attempt": {
...         "node_kind": "attempt_ref",
...         "payload": {
...             "record": {
...                 "owner": "alpha-domain",
...                 "schema_id": "alpha.result.v1",
...                 "canonical_sha256": {"$canonical": "result.json"},
...                 "full_byte_sha256": {"$file": "result.json"},
...             },
...             "attempt_id": "sweep-1",
...             "terminal_state": "completed",
...             "ancestry": [],
...             "independence_key": None,
...             "independence_state": "independence_unavailable",
...         },
...     },
... }
>>> joins = [
...     ("frames", "idea", "frame"),
...     ("requests", "request", "frame"),
...     ("attempts", "attempt", "request"),
... ]
>>> draft = {
...     "schema_id": "probantia_registry.graph_draft.v1",
...     "artifact_identity": {
...         "producer_distribution": "example-producer",
...         "producer_version": "1.0.0",
...         "producer_commit_sha": "0" * 40,
...         "author_role_id": "role-a1",
...     },
...     "nodes": nodes,
...     "edges": [
...         {"edge_kind": kind, "from": source, "to": target, "anchor_reference": None}
...         for kind, source, target in joins
...     ],
...     "originals": ["plan.md", "result.json"],
... }
>>> written = (here / "draft.json").write_text(json.dumps(draft, indent=2))

```

## Look before anything is written

`check` makes the records, holds them against the store and says where each one would lie.

```pycon
>>> import io
>>> from probantia_registry.command import main
>>> store = here / "records"
>>> store.mkdir()
>>> def run(*arguments):
...     report = io.StringIO()
...     code = main([str(argument) for argument in arguments], output=report)
...     return code, json.loads(report.getvalue())
>>> code, report = run("graph", "check", store, here / "draft.json")
>>> code, report["status"]
(0, 'sound')
>>> for entry in report["entries"]:
...     print(entry["where"], entry["state"], entry["path"].split("/")[0])
originals.0 new original
originals.1 new original
nodes.idea new hypothesis
nodes.frame new protocol_frame
nodes.attempt new attempt_ref
nodes.request new request
edges.0 new edge
edges.1 new edge
edges.2 new edge
>>> list(store.iterdir())
[]

```

## Add it

```pycon
>>> code, report = run("graph", "add", store, here / "draft.json")
>>> code, report["status"], {entry["state"] for entry in report["entries"]}
(0, 'added', {'stored'})
>>> run("store", "validate", store)[1]["counts"]
{'edges': 3, 'event_references': 0, 'nodes': 4, 'originals': 2, 'unarchived': 0}

```

The records are ordinary records, and the questions find them. The digest of the hypothesis stands in the report:

```pycon
>>> digests = {entry["where"]: entry["sha256"] for entry in report["entries"]}
>>> code, report = run("query", "hypothesis", store, digests["nodes.idea"])
>>> counts = report["answer"]["lineage"]["counts"]
>>> code, counts["requests"], counts["attempts"], counts["ends"]
(0, 1, 1, {'completed': 1})

```

## Go on later

A second draft can lead to what lies in the store already. An end of an edge is then the digest of the node, and a payload states the digest itself. Here the domain gives its verdict:

```pycon
>>> verdict = {
...     "node_kind": "verdict_ref",
...     "payload": {
...         "record": nodes["attempt"]["payload"]["record"],
...         "pointer": "/damped",
...         "verdict": "SUPPORTED",
...         "scope": "Ten runs of one model.",
...         "authority": "the board of the domain",
...     },
... }
>>> joined = {
...     "edge_kind": "judges",
...     "from": "verdict",
...     "to": digests["nodes.attempt"],
...     "anchor_reference": None,
... }
>>> later = {**draft, "nodes": {"verdict": verdict}, "edges": [joined], "originals": []}
>>> written = (here / "later.json").write_text(json.dumps(later))
>>> run("graph", "add", store, here / "later.json")[0]
0

```

## See a refusal

A draft that would leave the store with a fault is refused as a whole, and the finding has the author's name for the record. An edge that turns the experiment round is no edge of the graph:

```pycon
>>> turned = {**draft, "edges": [*draft["edges"], {**draft["edges"][0], "from": "frame", "to": "idea"}]}
>>> written = (here / "turned.json").write_text(json.dumps(turned))
>>> code, report = run("graph", "add", store, here / "turned.json")
>>> code, report["findings"]
(2, [{'about': 'endpoint_kind_mismatch', 'reason': 'refused_edge', 'where': 'edges.3'}])
>>> folder.cleanup()

```

The [graph reference](../api/graph.md) explains every member of a draft and every code.
