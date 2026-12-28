# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Execute the persisted release obligation graph with the production backlog selector.

A JSON edge alone proves nothing. This runner maps the obligation-graph nodes onto the
same item shape the executor consumes and selects causally-connectable successors through
qikvrt_next_backlog_item.is_actionable -- the identical blocked_by evaluation the backlog
executor uses -- so successor selection is executed, not merely declared.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from tools import qikvrt_next_backlog_item as selector

ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / "state" / "autonomy" / "QIKVRT_RELEASE_OBLIGATION_GRAPH_V1.json"


def load_graph() -> dict:
    return json.loads(GRAPH.read_text(encoding="utf-8"))


def _items_from_graph(graph: dict, done: set[str]) -> list[dict]:
    """Edge [X, Y] means X must complete before Y: Y.blocked_by includes X.
    A node that declares its own terminal status ("done") counts as done as well, so the
    persisted graph is self-describing of completed obligations, not only the caller's set."""
    blocked: dict[str, list[str]] = {n["id"]: [] for n in graph["nodes"]}
    for src, dst in graph["edges"]:
        blocked.setdefault(src, [])
        blocked.setdefault(dst, []).append(src)
    items = []
    for n in graph["nodes"]:
        nid = n["id"]
        complete = nid in done or n.get("status") == "done"
        items.append({"id": nid, "blocked_by": blocked.get(nid, []),
                      "status": "done" if complete else "open"})
    return items


def ready_successors(done: Iterable[str], graph: dict | None = None) -> list[str]:
    graph = graph or load_graph()
    items = _items_from_graph(graph, set(done))
    index = selector._by_id(items)
    return sorted(it["id"] for it in items if selector.is_actionable(it, index))


def next_successor(done: Iterable[str], graph: dict | None = None) -> str | None:
    ready = ready_successors(done, graph)
    return ready[0] if ready else None


def main(argv: list[str] | None = None) -> int:
    done = set(argv or [])
    print(json.dumps({"done": sorted(done),
                      "ready": ready_successors(done),
                      "next": next_successor(done)}))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
