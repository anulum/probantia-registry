<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — tutorial
-->

# Keep a store of records

This page takes a few minutes. It keeps two records and the edge between them in a folder, checks the folder, then damages it in two ways and shows what the checks say. The checks of the repository run every example on this page and compare its output.

## Install the package

The package reads records through Probantia Admission, which the installer brings with it. From a checkout of the repository, with CPython 3.13.16 or later, up to 3.15:

```text
python -m pip install .
probantia-registry store --help
```

The second command prints the three forms of the `store` group.

## Write two records

A record names the program that wrote it and the opaque role of its author. The rest is the payload of its kind: here a hypothesis and the frame of a protocol.

```pycon
>>> from probantia_admission.payload import Hypothesis, ProtocolFrame, ReplayCapsule
>>> from probantia_admission.record import ArtifactIdentity, Edge, Node
>>> author = ArtifactIdentity("example-producer", "1.0.0", "0" * 40, "role-a1")
>>> hypothesis = Node(author, Hypothesis("The third mode is damped.", "One model.", "A review."))
>>> capsule = ReplayCapsule("wheelhouse", "3" * 64, 315532800, "1.0.0")
>>> frame = Node(author, ProtocolFrame("0.1", "1" * 64, "2" * 64, (), capsule))

```

The store is a folder of its own inside a repository. Each record gets the folder of its kind and the name of its digest.

```pycon
>>> import tempfile
>>> from pathlib import Path
>>> from probantia_registry.store import Store
>>> folder = tempfile.TemporaryDirectory()
>>> root = Path(folder.name) / "records"
>>> root.mkdir()
>>> store = Store(root)
>>> first = store.write_record(hypothesis)
>>> second = store.write_record(frame)
>>> first.path == f"hypothesis/{first.sha256}.json", first.state
(True, 'stored')

```

Writing the same record again changes nothing, and reading gives it back:

```pycon
>>> store.write_record(hypothesis).state
'found'
>>> store.read("hypothesis", first.sha256) == hypothesis
True

```

## Join them

An edge names its two nodes by their digests.

```pycon
>>> edge = Edge(author, "frames", first.sha256, second.sha256, None)
>>> joined = store.write_record(edge)
>>> sorted(path.name for path in root.iterdir())
['edge', 'hypothesis', 'protocol_frame']

```

## Add a file at the shell

Records that another program left as files go in with a command. It checks every file first, writes nodes before edges and says where each one lies.

```pycon
>>> import io
>>> import json
>>> from probantia_admission.record import store_record
>>> from probantia_registry.command import main
>>> file = Path(folder.name) / "from-elsewhere.json"
>>> same = store_record(hypothesis, file)
>>> stream = io.StringIO()
>>> main(["store", "add", str(root), "record", str(file)], output=stream)
0
>>> (entry,) = json.loads(stream.getvalue())["entries"]
>>> entry["path"] == first.path, entry["state"]
(True, 'found')
>>> file.unlink()

```

## Check the whole store

`validate_store` reads every file and holds the records against each other.

```pycon
>>> from probantia_registry.validation import validate_store
>>> report = validate_store(root)
>>> report.nodes, report.edges, report.findings
(2, 1, ())

```

## Commit it

The history of the store is a git history. This helper runs git without the settings of the reader, so that the page gives the same result everywhere.

```pycon
>>> import os
>>> import subprocess
>>> def git(*arguments):
...     names = ["-c", "user.name=Example", "-c", "user.email=example@example.org"]
...     subprocess.run(
...         ["git", *names, *arguments],
...         cwd=folder.name,
...         env={"PATH": os.defpath, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"},
...         check=True,
...         capture_output=True,
...     )
>>> git("init")
>>> git("add", "records")
>>> git("commit", "--message", "records: the first two")

```

`check_history` looks at every commit and at the folder on the disk.

```pycon
>>> from probantia_registry.history import check_history
>>> history = check_history(root, "HEAD")
>>> history.commits, history.sound
(1, True)

```

## See what is found

Without the frame, the edge leads nowhere. The check of the files names the edge, because the edge still says that the frame must be there.

```pycon
>>> for name in (second.path, f"{second.path}.sha256"):
...     (root / name).unlink()
>>> [(one.path == joined.path, one.reason) for one in validate_store(root).findings]
[(True, 'absent_node')]

```

Now the edge goes as well. Nothing in the folder names the frame any more, and the check of the files finds nothing. The history still knows both records.

```pycon
>>> for name in (joined.path, f"{joined.path}.sha256"):
...     (root / name).unlink()
>>> validate_store(root).sound
True
>>> git("commit", "--all", "--message", "records: tidy up")
>>> [change.reason for change in check_history(root, "HEAD").changes]
['deleted', 'deleted', 'deleted', 'deleted']

```

## See a refusal

The command prints the same as one line of JSON. It exits 2 for findings, and 3 when it could not read the store or its history.

```pycon
>>> from probantia_registry.command import main
>>> main(["store", "validate", str(root)])
{"counts": {"edges": 0, "event_references": 0, "nodes": 1, "originals": 0, "unarchived": 0}, "findings": [], "status": "sound"}
0
>>> main(["store", "validate", str(root / "elsewhere")])
{"code": "store_unavailable", "status": "unavailable"}
3
>>> folder.cleanup()

```

The [store reference](../api/store.md) lists every reason and says what the checks cannot see. [Ask a store](ask-a-store.md) goes on with questions to the records.
