<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — tutorial
-->

# Read the declared design from Python

This page takes a few minutes. It prints the repository's declared design, reads one field of it and shows how the package refuses. The checks run every example on this page and compare its output.

## Install the package

From a checkout of the repository, with CPython 3.13.16 or a later 3.13 release:

```text
python -m pip install .
probantia-registry describe
```

The second command prints one JSON report.

## Read the same report from Python

`main` takes the arguments of the command and writes to any text stream. It returns the exit code.

```pycon
>>> import io
>>> import json
>>> from probantia_registry.command import main
>>> stream = io.StringIO()
>>> main(["describe"], output=stream)
0
>>> report = json.loads(stream.getvalue())
>>> report["repository"], report["status"]
('PROBANTIA-REGISTRY', 'described')

```

The report states what the package does not do yet: it names no capability and makes no claim.

```pycon
>>> report["evidence_maturity"], report["capabilities"], report["claims"]
('architecture_only', [], [])

```

## See a refusal

An unknown argument is no error in the Python sense. The command prints a report with a fixed code and returns 4.

```pycon
>>> main(["describe", "now"])
{"code": "invalid_arguments", "status": "invalid_invocation"}
4

```

The function `describe` checks a descriptor given as bytes. A document that is not this package's descriptor is refused with an exception that carries the code and the exit code of the command.

```pycon
>>> from probantia_registry.describe import DescriptorError, describe
>>> try:
...     describe(b'{"repository_name": "another"}')
... except DescriptorError as refused:
...     print(refused.code, refused.exit_code)
descriptor_not_selected 2

```

The [command reference](../api/command.md) and the [describe reference](../api/describe.md) list every code.
