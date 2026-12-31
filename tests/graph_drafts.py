# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — drafts for the tests
"""Write the records of an invented study as a draft, with a name wherever one names another."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from probantia_admission.record import record_bytes

from study_records import IDENTITY, Study, digest

SCHEMA_ID = "probantia_registry.graph_draft.v1"


def named(value: Any, names: Mapping[str, dict[str, str]]) -> Any:
    """Return a value in which a reference stands for every digest that has a name."""
    if isinstance(value, dict):
        return {name: named(one, names) for name, one in value.items()}
    if isinstance(value, list):
        return [named(one, names) for one in value]
    return names.get(value, value) if isinstance(value, str) else value


def name_of(title: str) -> str:
    """Return the name in a draft for the title of a record in a study."""
    return title.replace(" ", "-")


def draft_of(study: Study) -> dict[str, Any]:
    """Return the draft of the nodes, the edges and the archived bytes of a study."""
    titles = {study.sha(title): name_of(title) for title in study.nodes}
    files = {digest(data): f"received/{at}.bin" for at, data in enumerate(study.originals)}
    names = {sha256: {"$record": name} for sha256, name in titles.items()}
    names |= {sha256: {"$file": path} for sha256, path in files.items()}
    nodes = {
        titles[study.sha(title)]: json.loads(record_bytes(node))
        for title, node in study.nodes.items()
    }
    edges = [json.loads(record_bytes(edge)) for edge in study.edges]
    return {
        "schema_id": SCHEMA_ID,
        "artifact_identity": {
            "author_role_id": IDENTITY.author_role_id,
            "producer_commit_sha": IDENTITY.producer_commit_sha,
            "producer_distribution": IDENTITY.producer_distribution,
            "producer_version": IDENTITY.producer_version,
        },
        "nodes": {
            name: {"node_kind": node["node_kind"], "payload": named(node["payload"], names)}
            for name, node in nodes.items()
        },
        "edges": [
            {
                "edge_kind": edge["edge_kind"],
                "from": titles[edge["from_sha256"]],
                "to": titles[edge["to_sha256"]],
                "anchor_reference": edge["anchor_reference"],
            }
            for edge in edges
        ],
        "originals": list(files.values()),
    }


def write_draft(folder: Path, study: Study, draft: Mapping[str, Any]) -> Path:
    """Write a draft with the files of the study beside it, and return its path."""
    (folder / "received").mkdir(parents=True, exist_ok=True)
    for at, data in enumerate(study.originals):
        (folder / f"received/{at}.bin").write_bytes(data)
    path = folder / "draft.json"
    path.write_text(json.dumps(draft, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
