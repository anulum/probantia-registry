# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — time the strict JSON functions, a draft, the check of a store and two questions beside the standard library
"""Time the strict JSON functions, the records of a draft, the check of a store and two questions to it beside the standard library.

Every row is one operation with one implementation on one fixed document. The two implementations are not equivalent:
the strict reader also refuses duplicate names, fractions, unpaired surrogates and deep nesting, and the canonical writer orders
names by UTF-16 code unit. The records of a draft are put in order and held to their form, where the standard library computes
the same digests in the order that the draft has. The check of a store also parses every record and holds the records against each other, where
the standard library only reads the same files and computes their digests. A question begins with that check, where the
standard library only reads the same records and follows the same edges. The order of a registration and an opening also
begins with it, where the standard library only follows the same proof to its root. The pair shows what those checks
cost; it is no comparison of products. Writing a store is not timed, because it waits for the disk.

The report records the command, the processors the process may use, the load, the frequency governor, the hardware and the
versions. It states ``isolated: false``: neither a hosted runner nor a shared workstation keeps other work away. A
figure from one report is valid for that report only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import statistics
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from probantia_admission.payload import (
    Anchor,
    Forecast,
    Hypothesis,
    OpeningRecord,
    ProtocolFrame,
    ReplayCapsule,
)
from probantia_admission.record import ArtifactIdentity, Edge, Node, record_sha256

from command_runner import ChildUnavailableError, run_child
from probantia_registry import __version__
from probantia_registry._strict_json import JsonValue, canonical_bytes, parse_strict
from probantia_registry.chronology import Trust, TrustedHead, chronology
from probantia_registry.event_reference import EventReference
from probantia_registry.evidence import LogHead, LogInclusion, evidence_bytes
from probantia_registry.graph_draft import resolve_draft
from probantia_registry.questions import Questions
from probantia_registry.records import read_records
from probantia_registry.store import Store
from probantia_registry.validation import validate_store

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "json-timing-report.v1"
#: The number of records in each document.
RECORDS = (1, 16, 256)
#: The number of hypotheses in each store.
HYPOTHESES = (1, 8, 64)
#: The number of requests under the one frame of each draft.
REQUESTS = (1, 16, 256)
#: The digests beside the first entry of a log with 2 to this power entries.
LEVELS = 20
#: The edition of the invented events.
EDITION = "json-timing.event.v1"
MAX_BYTES = 1 << 20
CPU_INFORMATION = Path("/proc/cpuinfo")
GOVERNOR = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")


@dataclass(frozen=True)
class Operation:
    """One timed call.

    Parameters
    ----------
    name : str
        What the call does: ``read``, ``write``, ``resolve``, ``validate``, ``ask`` or ``order``.
    implementation : str
        ``package`` or ``standard library``.
    document_bytes : int
        The size of the document; for the last three calls of every file of the store.
    call : collections.abc.Callable
        The call without arguments; its result is discarded.
    """

    name: str
    implementation: str
    document_bytes: int
    call: Callable[[], object]


def document(records: int) -> JsonValue:
    """Return a fixed document of plain records, the same on every machine.

    Parameters
    ----------
    records : int
        The number of records.

    Returns
    -------
    JsonValue
        An object with a list of records of names, integers, flags and short text.
    """
    return {
        "records": [
            {
                "index": index,
                "name": f"record-{index:05d}",
                "signed": index % 3 == 0,
                "note": "measured at 20 °C",
                "parents": [index - 1, index - 2] if index > 1 else None,
            }
            for index in range(records)
        ]
    }


def draft(requests: int) -> dict[str, JsonValue]:
    """Return a fixed draft in which every request names the one frame, the same on every machine.

    Parameters
    ----------
    requests : int
        The number of requests.

    Returns
    -------
    dict
        A draft whose frame stands first, so that a reader who goes through it once can resolve every name.
    """
    capsule: JsonValue = {
        "environment_kind": "wheelhouse",
        "environment_sha256": "3" * 64,
        "source_date_epoch": 315532800,
        "schema_version": "1.0.0",
    }
    nodes: dict[str, JsonValue] = {
        "frame": {
            "node_kind": "protocol_frame",
            "payload": {
                "version": "0.1",
                "text_sha256": "1" * 64,
                "domain_choices_sha256": "2" * 64,
                "verdict_sha256s": [],
                "replay_capsule": capsule,
            },
        }
    }
    for index in range(requests):
        nodes[f"request-{index}"] = {
            "node_kind": "request",
            "payload": {
                "frame_sha256": {"$record": "frame"},
                "question": f"Is mode {index} damped?",
                "requested_adapter": "sweep",
                "expected_result_type": "a ratio",
            },
        }
    return {
        "schema_id": "probantia_registry.graph_draft.v1",
        "artifact_identity": {
            "producer_distribution": "json-timing",
            "producer_version": "1.0.0",
            "producer_commit_sha": "0" * 40,
            "author_role_id": "role-au1",
        },
        "nodes": nodes,
        "edges": [],
        "originals": [],
    }


def package_digests(data: bytes, folder: Path) -> dict[str, str]:
    """Return the digest of every node of a draft, from the package.

    Parameters
    ----------
    data : bytes
        The draft.
    folder : pathlib.Path
        The folder of its files; the fixed drafts name none.

    Returns
    -------
    dict
        The digests by the names of the draft.
    """
    made = resolve_draft(data, folder).nodes
    return {name: record_sha256(node) for name, node in made.items()}


def standard_digests(data: bytes) -> dict[str, str]:
    """Return the same digests with the standard library, for a draft whose nodes stand in order.

    Parameters
    ----------
    data : bytes
        The draft; its text is ASCII, for which the sorted compact output is the one form.

    Returns
    -------
    dict
        The digests by the names of the draft.
    """
    said = json.loads(data)
    author = {**said["artifact_identity"], "schema_id": "probantia_admission.record_identity.v1"}
    digests: dict[str, str] = {}
    for name, node in said["nodes"].items():
        payload = {
            member: digests[value["$record"]]
            if isinstance(value, dict) and "$record" in value
            else value
            for member, value in node["payload"].items()
        }
        record = {**node, "payload": payload, "artifact_identity": author}
        text = json.dumps(record, sort_keys=True, separators=(",", ":"))
        digests[name] = hashlib.sha256(text.encode()).hexdigest()
    return digests


def fill_store(root: Path, hypotheses: int) -> None:
    """Write a sound store, the same on every machine.

    Parameters
    ----------
    root : pathlib.Path
        An existing empty folder.
    hypotheses : int
        The number of hypotheses; an edge joins each of them to one frame.
    """
    author = ArtifactIdentity("json-timing", "1.0.0", "0" * 40, "role-au1")
    capsule = ReplayCapsule("wheelhouse", "3" * 64, 315532800, "1.0.0")
    store = Store(root)
    frame = store.write_record(Node(author, ProtocolFrame("0.1", "1" * 64, "2" * 64, (), capsule)))
    for index in range(hypotheses):
        said = Hypothesis(f"Mode {index} is damped.", "One model.", "A review.")
        made = store.write_record(Node(author, said))
        store.write_record(Edge(author, "frames", made.sha256, frame.sha256, None))


def store_operations(root: Path) -> list[Operation]:
    """Return the timed calls on one store.

    Parameters
    ----------
    root : pathlib.Path
        A store that is not changed any more.

    Returns
    -------
    list of Operation
        The check of the store, and reading the same files with their digests; then the hypotheses that the one frame
        tests, by a question and by reading the same records.
    """
    files = sorted(path for path in root.glob("*/*"))

    def validate() -> object:
        return validate_store(root)

    def read_files() -> object:
        return [hashlib.sha256(path.read_bytes()).digest() for path in files]

    [frame] = (path.stem for path in root.glob("protocol_frame/*.json"))
    nodes = [path for path in files if path.suffix == ".json"]

    def ask() -> object:
        return Questions(read_records(root)).experiment(frame).frames[0].hypotheses

    def follow_edges() -> object:
        records = [json.loads(path.read_bytes()) for path in nodes]
        return tuple(sorted(one["from_sha256"] for one in records if one.get("to_sha256") == frame))

    size = sum(path.stat().st_size for path in files)
    return [
        Operation("validate", "package", size, validate),
        Operation("validate", "standard library", size, read_files),
        Operation("ask", "package", size, ask),
        Operation("ask", "standard library", size, follow_edges),
    ]


def fill_order(root: Path) -> tuple[str, Trust]:
    """Write a forecast, its place in a log of about a million entries, and an opening that names the head.

    Parameters
    ----------
    root : pathlib.Path
        An existing empty folder.

    Returns
    -------
    tuple of str and Trust
        The digest of the forecast, and the trust in the head.
    """
    author, store = ArtifactIdentity("json-timing", "1.0.0", "0" * 40, "role-au1"), Store(root)

    def archive(data: bytes) -> str:
        return store.write_original(data, hashlib.sha256(data).hexdigest()).sha256

    capsule = ReplayCapsule("wheelhouse", "3" * 64, 315532800, "1.0.0")
    frame = store.write_record(Node(author, ProtocolFrame("0.1", "1" * 64, "2" * 64, (), capsule)))
    forecast = store.write_record(
        Node(author, Forecast(frame.sha256, 12, "4" * 64, "role-au1"))
    ).sha256
    event = canonical_bytes(
        {
            "actor_role": "author",
            "experiment_id": "timing",
            "forecast_count": 12,
            "frame_sha256": frame.sha256,
            "kind": "forecast_registered",
            "node_kind": "forecast",
            "node_sha256": forecast,
            "schema": EDITION,
        }
    )
    path = tuple(hashlib.sha256(bytes([level])).hexdigest() for level in range(LEVELS))
    head = LogHead(2**LEVELS, follow(event, path))
    place = LogInclusion(archive(event), 0, head.tree_size, head.root_sha256, path)
    anchor = Anchor("external_independent", archive(evidence_bytes(place)))
    store.write_event_reference(
        EventReference(forecast, "forecast_registered", place.event_sha256, anchor)
    )
    named = Anchor("external_independent", archive(evidence_bytes(head)))
    store.write_record(Node(author, OpeningRecord(forecast, ("5" * 64,), "role-cu1", named)))
    return forecast, Trust(EDITION, (TrustedHead(head, "external_independent"),))


def follow(event: bytes, path: Iterable[str]) -> str:
    """Return the root to which a path leads from the first entry of a log, with the standard library alone.

    Parameters
    ----------
    event : bytes
        The first entry.
    path : collections.abc.Iterable of str
        The digests beside it, from the entry upwards.

    Returns
    -------
    str
        The root.
    """
    node = hashlib.sha256(b"\x00" + event).digest()
    for beside in path:
        node = hashlib.sha256(b"\x01" + node + bytes.fromhex(beside)).digest()
    return node.hex()


def order_operations(root: Path) -> list[Operation]:
    """Return the timed calls about the order of a registration and an opening.

    Parameters
    ----------
    root : pathlib.Path
        An existing empty folder.

    Returns
    -------
    list of Operation
        The answer from the store, and following the proof that lies there to its root.
    """
    forecast, trust = fill_order(root)
    files = sorted(path for path in root.glob("*/*"))
    [root_sha256] = (one.head.root_sha256 for one in trust.heads)

    def order() -> object:
        return chronology(read_records(root), forecast, trust).chronology_order == "resolved"

    def follow_proof() -> object:
        read = {path.name: path.read_bytes() for path in files}
        [announced] = (json.loads(read[path.name]) for path in root.glob("event_reference/*.json"))
        place = json.loads(read[announced["anchor"]["reference_sha256"]])
        return follow(read[announced["event_sha256"]], place["path"]) == root_sha256

    size = sum(path.stat().st_size for path in files)
    return [
        Operation("order", "package", size, order),
        Operation("order", "standard library", size, follow_proof),
    ]


def operations(folder: Path) -> list[Operation]:
    """Return every timed call: both implementations of each operation.

    Parameters
    ----------
    folder : pathlib.Path
        An empty folder for the stores, which must stay until the last call.

    Returns
    -------
    list of Operation
        The calls in their fixed order.
    """
    rows: list[Operation] = []
    for records in RECORDS:
        value = document(records)
        data = canonical_bytes(value)

        def read(data: bytes = data) -> object:
            return parse_strict(data, max_bytes=MAX_BYTES)

        def read_standard(data: bytes = data) -> object:
            return json.loads(data)

        def write(value: JsonValue = value) -> object:
            return canonical_bytes(value)

        def write_standard(value: JsonValue = value) -> object:
            text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            return text.encode("utf-8")

        rows += [
            Operation("read", "package", len(data), read),
            Operation("read", "standard library", len(data), read_standard),
            Operation("write", "package", len(data), write),
            Operation("write", "standard library", len(data), write_standard),
        ]
    for requests in REQUESTS:
        asked = json.dumps(draft(requests)).encode()

        def resolve(asked: bytes = asked) -> object:
            return package_digests(asked, folder)

        def resolve_standard(asked: bytes = asked) -> object:
            return standard_digests(asked)

        size = len(asked)
        rows += [
            Operation("resolve", "package", size, resolve),
            Operation("resolve", "standard library", size, resolve_standard),
        ]
    for hypotheses in HYPOTHESES:
        root = folder / str(hypotheses)
        root.mkdir()
        fill_store(root, hypotheses)
        rows += store_operations(root)
    root = folder / "order"
    root.mkdir()
    return rows + order_operations(root)


def summary(rounds: Sequence[Sequence[int]]) -> dict[str, object]:
    """Summarise the samples of one operation.

    Parameters
    ----------
    rounds : collections.abc.Sequence of sequences of int
        The nanoseconds of each call, by round; at least two rounds of the same size.

    Returns
    -------
    dict
        The minimum, the median, the 95th and 99th percentiles, the mean and the maximum in
        nanoseconds, the calls per second at the mean, and the median of every round, which shows
        how steady the machine was. The mean carries its standard uncertainty, evaluated from the
        spread of the round means as JCGM 100:2008 describes for a type A evaluation.
    """
    samples = [sample for one in rounds for sample in one]
    cuts = statistics.quantiles(samples, n=100, method="inclusive")
    mean = statistics.fmean(samples)
    uncertainty = statistics.stdev(statistics.fmean(one) for one in rounds) / len(rounds) ** 0.5
    return {
        "minimum_ns": min(samples),
        "p50_ns": round(cuts[49]),
        "p95_ns": round(cuts[94]),
        "p99_ns": round(cuts[98]),
        "mean_ns": round(mean),
        "mean_standard_uncertainty_ns": round(uncertainty, 1),
        "maximum_ns": max(samples),
        "calls_per_second": round(1e9 / mean, 1),
        "round_p50_ns": [round(statistics.median(one)) for one in rounds],
    }


def measure(operation: Operation, *, warm_up: int, samples: int, rounds: int) -> dict[str, object]:
    """Time one operation: discard the first calls of every round, then keep each call's time.

    Parameters
    ----------
    operation : Operation
        The call to time.
    warm_up : int
        Calls at the start of a round that are not kept.
    samples : int
        Calls of a round that are kept.
    rounds : int
        How often the whole is repeated.

    Returns
    -------
    dict
        The operation's identity and its summary.
    """
    kept: list[list[int]] = []
    clock = time.perf_counter_ns
    for _ in range(rounds):
        for _ in range(warm_up):
            operation.call()
        times: list[int] = []
        for _ in range(samples):
            start = clock()
            operation.call()
            times.append(clock() - start)
        kept.append(times)
    return {
        "operation": operation.name,
        "implementation": operation.implementation,
        "document_bytes": operation.document_bytes,
        **summary(kept),
    }


def first_value(path: Path, name: str | None = None) -> str | None:
    """Return the first line of a system file, or the first value of a named field in it.

    Parameters
    ----------
    path : pathlib.Path
        The file, for example ``/proc/cpuinfo``.
    name : str, optional
        The field before the colon; the whole first line when omitted.

    Returns
    -------
    str or None
        The text, or None when this machine has no such file or field.
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    if name is None:
        return lines[0] if lines else None
    values = [
        value.strip()
        for key, _, value in (line.partition(":") for line in lines)
        if key.strip() == name
    ]
    return values[0] if values else None


def _git(root: Path, *arguments: str) -> bytes | None:
    """Return what Git answers, or None when it gives no answer."""
    try:
        code, output = run_child(("/usr/bin/git", *arguments), cwd=root, timeout=60)
    except ChildUnavailableError:
        return None
    return output.strip() if code == 0 else None


def revision(root: Path) -> dict[str, object]:
    """Return the measured commit and whether tracked files differ from it.

    Parameters
    ----------
    root : pathlib.Path
        The checkout.

    Returns
    -------
    dict
        ``commit`` and ``modified``; None for what Git does not answer, so both outside a checkout.
    """
    head = _git(root, "rev-parse", "HEAD")
    if head is None:
        return {"commit": None, "modified": None}
    changes = _git(root, "status", "--porcelain", "--untracked-files=no")
    return {"commit": head.decode("ascii"), "modified": None if changes is None else bool(changes)}


def report(command: Sequence[str], *, warm_up: int, samples: int, rounds: int) -> dict[str, object]:
    """Measure every operation and return the complete report.

    Parameters
    ----------
    command : collections.abc.Sequence of str
        The command that asked for the report.
    warm_up : int
        Calls at the start of a round that are not kept.
    samples : int
        Calls of a round that are kept.
    rounds : int
        How often each operation is repeated.

    Returns
    -------
    dict
        The report: its origin, the machine, the settings and one row per operation and
        implementation.
    """
    before = os.getloadavg()
    with tempfile.TemporaryDirectory() as folder:
        rows = [
            measure(row, warm_up=warm_up, samples=samples, rounds=rounds)
            for row in operations(Path(folder))
        ]
    return {
        "schema": SCHEMA,
        "command": list(command),
        "package_version": __version__,
        **revision(ROOT),
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "machine": {
            "cpu_model": first_value(CPU_INFORMATION, "model name"),
            "architecture": platform.machine(),
            "platform": platform.platform(),
            "python": f"{platform.python_implementation()} {platform.python_version()}",
            "processors": sorted(os.sched_getaffinity(0)),
            "governor": first_value(GOVERNOR),
            "load_before": list(before),
            "load_after": list(os.getloadavg()),
            "isolated": False,
        },
        "settings": {"warm_up": warm_up, "samples": samples, "rounds": rounds},
        "rows": rows,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Measure and write one report.

    Parameters
    ----------
    argv : collections.abc.Sequence of str, optional
        The arguments; the process arguments when omitted.

    Returns
    -------
    int
        Zero once the report is written. The process ends with 2 for arguments that are refused and
        with 3 for a report that cannot be written.
    """
    parser = argparse.ArgumentParser(
        description="Time the strict JSON functions, the check of a store and two questions to it."
    )
    parser.add_argument("--output", type=Path, required=True, help="the report to write")
    parser.add_argument("--warm-up", type=int, default=50, help="calls not kept per round")
    parser.add_argument("--samples", type=int, default=400, help="calls kept per round")
    parser.add_argument("--rounds", type=int, default=5, help="repetitions of the whole")
    arguments = list(sys.argv[1:] if argv is None else argv)
    chosen = parser.parse_args(arguments)
    if chosen.warm_up < 0 or min(chosen.samples, chosen.rounds) < 2:
        parser.error("at least two samples, two rounds and no negative count")
    result = report(
        ["benchmarks/measure.py", *arguments],
        warm_up=chosen.warm_up,
        samples=chosen.samples,
        rounds=chosen.rounds,
    )
    try:
        chosen.output.write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    except OSError:
        parser.exit(3, f"{parser.prog}: the report cannot be written\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
