#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the read-only backlog selector (three-axis) and the real backlog."""
import importlib.util
import json
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
_TOOL = os.path.join(_REPO, "tools", "qikvrt_next_backlog_item.py")
_spec = importlib.util.spec_from_file_location("qikvrt_next_backlog_item", _TOOL)
sel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sel)


def items(*it):
    return list(it)


def I(id, authorization="granted", capability="in_session", gate="none",
      status="open", prio=1, blocked_by=None, handler=None, activation=None):
    it = {"id": id, "authorization": authorization, "capability": capability, "gate": gate,
          "status": status, "priority": prio, "blocked_by": blocked_by or [], "title": id}
    if handler:
        it["runner_handler"] = handler
    if activation:
        it["activation"] = activation
    return it


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_REPO, *rel.split("/")))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestSelector(unittest.TestCase):
    def test_all_axes_clear_is_auto(self):
        r = sel.select(items(I("A")))
        self.assertEqual(r["dispatch"], "assistant_may_proceed")
        self.assertEqual(r["next_auto_item"]["id"], "A")

    def test_human_production_gate_surfaced_precisely(self):
        r = sel.select(items(I("O", gate="human_production")))
        self.assertEqual(r["dispatch"], "human_production_gate")
        self.assertIsNone(r["next_auto_item"])

    def test_capability_block_is_not_owner_decision(self):
        r = sel.select(items(I("O", capability="needs_unproxied_vantage")))
        self.assertEqual(r["dispatch"], "blocked_capability:needs_unproxied_vantage")

    def test_owner_decision_distinct_from_capability(self):
        r = sel.select(items(I("O", authorization="owner_decision_required")))
        self.assertEqual(r["dispatch"], "requires_owner_decision")

    def test_blocked_by_open_dependency(self):
        r = sel.select(items(I("A", prio=5, blocked_by=["X"]), I("X", capability="needs_host")))
        # A blocked (X open); X actionable but capability-blocked -> surfaced
        self.assertIsNone(r["next_auto_item"])
        self.assertEqual(r["next_surfaced_item"]["id"], "X")

    def test_dependency_done_unblocks_auto(self):
        r = sel.select(items(I("A", prio=5, blocked_by=["X"]), I("X", status="done")))
        self.assertEqual(r["next_auto_item"]["id"], "A")

    def test_priority_order_among_auto(self):
        r = sel.select(items(I("A2", prio=2), I("A1", prio=1)))
        self.assertEqual(r["next_auto_item"]["id"], "A1")

    def test_backlog_complete(self):
        r = sel.select(items(I("A", status="done")))
        self.assertEqual(r["dispatch"], "backlog_complete")

    # Progress invariant (Owner 27.12.2026): only an empty set of open obligations is completion.
    def test_open_item_with_missing_predecessor_is_never_completion(self):
        r = sel.select(items(I("A", status="done"), I("B", blocked_by=["GONE"])))
        self.assertEqual(r["dispatch"], "blocked_unresolved_predecessors")
        self.assertEqual(r["unresolved"], [{"id": "B", "causes": ["missing:GONE"]}])

    def test_dependency_cycle_is_a_named_hold(self):
        r = sel.select(items(I("A", blocked_by=["B"]), I("B", blocked_by=["A"])))
        self.assertEqual(r["dispatch"], "blocked_unresolved_predecessors")
        self.assertEqual({u["id"]: u["causes"] for u in r["unresolved"]}, {"A": ["cycle"], "B": ["cycle"]})

    def test_non_terminal_predecessor_is_named(self):
        r = sel.select(items(I("A", status="hold"), I("B", blocked_by=["A"])))
        self.assertEqual(r["unresolved"], [{"id": "B", "causes": ["non_terminal:A=hold"]}])

    def test_blocked_top_priority_does_not_hold_an_independent_item(self):
        r = sel.select(items(I("P0", prio=0, gate="human_production"), I("W", prio=9),
                             I("T", prio=1, blocked_by=["P0"])))
        self.assertEqual(r["dispatch"], "assistant_may_proceed")
        self.assertEqual(r["next_auto_item"]["id"], "W")
        self.assertEqual([s["id"] for s in r["surfaced"]], ["P0"])  # the hold stays visible
        self.assertNotIn("T", [it["id"] for it in [r["next_auto_item"]]])  # its dependent stays blocked


class TestRealBacklog(unittest.TestCase):
    def setUp(self):
        with open(sel.DEFAULT_BACKLOG, encoding="utf-8") as fh:
            self.items = json.load(fh)["items"]
        self.ix = {it["id"]: it for it in self.items}

    def test_selects_without_error(self):
        d = sel.select(self.items)["dispatch"]
        self.assertTrue(
            d in ("assistant_may_proceed", "megast_executor", "human_production_gate",
                  "requires_owner_decision", "backlog_complete", "blocked_unresolved_predecessors")
            or d.startswith("blocked_capability:"),
            f"unexpected dispatch: {d}")

    def test_dns_cutover_is_human_production_gated(self):
        self.assertEqual(self.ix["O3"]["gate"], "human_production")

    def test_tls_diagnosis_is_capability_not_owner_decision(self):
        # Honors the critique: O1 is NOT a new owner normative decision.
        self.assertEqual(self.ix["O1"]["authorization"], "granted")
        self.assertEqual(self.ix["O1"]["capability"], "needs_unproxied_vantage")
        self.assertEqual(self.ix["O1"]["gate"], "none")

    def test_cross_client_is_capability_blocked(self):
        self.assertEqual(self.ix["O4"]["authorization"], "granted")
        self.assertEqual(self.ix["O4"]["capability"], "needs_cross_client_tool")


class MegaSTRouting(unittest.TestCase):
    """#924: host-independent work the Mega-ST executor admits is routed there, never held."""

    def setUp(self):
        self.bx = _load("bx_routing", "tools/qikvrt_backlog_executor.py")
        self.mx = _load("mx_routing", "tools/qikvrt_megast_executor.py")

    def test_admitted_megast_item_is_routed_while_the_host_is_down(self):
        r = sel.select(items(I("H", prio=1, capability="needs_host"),
                             I("E", prio=2, capability="needs_megast", handler="m68k_program_conformance")))
        self.assertEqual(r["dispatch"], "megast_executor")
        self.assertEqual(r["next_megast_item"]["id"], "E")
        self.assertEqual([x["id"] for x in r["routed"]], ["E"])
        self.assertEqual(sel.surface_reason(r["next_megast_item"]), "routed_to_megast:needs_megast")
        self.assertEqual(r["next_surfaced_item"]["id"], "H")  # the host item is still surfaced, not hidden

    def test_every_runner_capability_routes_with_an_admitted_handler(self):
        for cap in sorted(self.bx.RUNNER_CAPABILITIES):
            handler = sorted(self.bx.HANDLERS)[0]
            self.assertEqual(sel.surface_reason(I("X", capability=cap, handler=handler)), "routed_to_megast:" + cap)

    def test_unknown_handler_stays_blocked(self):
        it = I("E", capability="needs_megast", handler="not_a_handler")
        self.assertEqual(sel.surface_reason(it), "blocked_capability:needs_megast")
        self.assertEqual(sel.select(items(it))["dispatch"], "blocked_capability:needs_megast")

    def test_missing_handler_stays_blocked(self):
        self.assertEqual(sel.surface_reason(I("E", capability="needs_megast")), "blocked_capability:needs_megast")

    def test_missing_authorization_is_never_routed(self):
        it = I("E", authorization="owner_decision_required", capability="needs_megast", handler="m68k_program_conformance")
        self.assertEqual(sel.select(items(it))["dispatch"], "requires_owner_decision")

    def test_human_production_gate_is_never_routed(self):
        it = I("E", gate="human_production", capability="needs_megast", handler="m68k_program_conformance")
        self.assertEqual(sel.select(items(it))["dispatch"], "human_production_gate")

    def test_open_dependency_is_never_routed(self):
        r = sel.select(items(I("R2", capability="needs_megast", handler="falsification_probe", blocked_by=["R1"]),
                             I("R1", capability="needs_host")))
        self.assertNotIn("R2", [x["id"] for x in r["routed"]])
        self.assertNotEqual(r["dispatch"], "megast_executor")

    def test_stale_receipt_does_not_complete_a_changed_item(self):
        it = I("E", capability="needs_megast", handler="m68k_program_conformance")
        receipt = {"schema": self.bx.RECEIPT_SCHEMA, "state": "DONE", "item_id": "E",
                   "item_digest": self.bx.item_digest(dict(it, title="before the change"))}
        view = self.bx.overlay([it], [receipt])
        self.assertEqual(sel.select(view)["dispatch"], "megast_executor")

    def test_in_session_work_still_comes_first(self):
        r = sel.select(items(I("A", prio=9), I("E", prio=1, capability="needs_megast", handler="m68k_program_conformance")))
        self.assertEqual(r["dispatch"], "assistant_may_proceed")
        self.assertEqual(r["next_megast_item"]["id"], "E")

    def test_a_named_prerequisite_is_a_dependency(self):
        """R3 calls itself the prerequisite of O2; without the edge O2 was shown as ready (27.12.2026)."""
        import pathlib
        import re
        items = {i["id"]: i for i in json.loads((pathlib.Path(__file__).resolve().parents[1] / "docs/QIKVRT_BACKLOG.json").read_text(encoding="utf-8"))["items"]}
        named = [(i, target) for i in items.values() for target in re.findall(r"Voraussetzung von ([A-Z]+[0-9.]*[0-9])", i["title"])]
        self.assertTrue(named)
        for item, target in named:
            self.assertIn(item["id"], items[target]["blocked_by"])

    def test_routing_is_exactly_what_the_executor_accepts(self):
        # The selector reuses runner_executable; it never routes what the executor would refuse, nor holds what it takes.
        with open(sel.DEFAULT_BACKLOG, encoding="utf-8") as fh:
            real = json.load(fh)["items"]
        synthetic = [I("E", capability="needs_megast", handler="m68k_program_conformance"),
                     I("U", capability="needs_megast", handler="unknown"),
                     I("G", gate="human_production", capability="needs_megast", handler="falsification_probe"),
                     I("C", capability="needs_megast", handler="falsification_probe", activation="clock")]
        now = self.mx.parse_time("2026-12-25T12:00:00Z")
        for backlog in (real, synthetic):
            routed = {x["id"] for x in sel.select(backlog)["routed"]}
            accepted = {x["id"] for x in self.mx.ready_items(backlog, {}, now, clock=True, limit=None)}  # a run takes ten, the rest follows
            self.assertEqual(routed, accepted)


if __name__ == "__main__":
    unittest.main()


class DurableReceiptOverlay(unittest.TestCase):
    """The selector reuses the executor's durable receipts; it never shows a fulfilled item as open."""

    def _run(self, state, fetch_rc=0, ref_ok=True):
        import subprocess as sp
        def run(*args):
            if args[0] == "fetch":
                return sp.CompletedProcess(args, fetch_rc, "", "")
            if args[0] == "rev-parse":
                return sp.CompletedProcess(args, 0 if ref_ok else 1, "c" * 40 + "\n" if ref_ok else "", "")
            return sp.CompletedProcess(args, 0, json.dumps(state), "")
        return run

    def test_done_receipt_with_current_digest_completes_item(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("bx", os.path.join(_REPO, "tools", "qikvrt_backlog_executor.py"))
        bx = importlib.util.module_from_spec(spec); spec.loader.exec_module(bx)
        item = {"id": "O9", "title": "t", "priority": 1, "status": "open", "authorization": "granted",
                "capability": "needs_cross_client_tool", "gate": "none", "blocked_by": []}
        receipt = {"schema": bx.RECEIPT_SCHEMA, "item_id": "O9", "item_digest": bx.item_digest(item), "state": "DONE"}
        receipts, source = sel.durable_receipts(run=self._run({"receipts": {"O9": receipt}}))
        self.assertEqual(source, "refs/qikvrt/megast-executor/control@" + "c" * 40)
        items, done = sel.with_receipts([item], receipts)
        self.assertEqual((items[0]["status"], done), ("done", ["O9"]))
        edited = dict(item, title="changed")
        self.assertEqual(sel.with_receipts([edited], receipts)[1], [])  # edited item voids its receipt
        attempted = dict(receipt, state="ATTEMPTED")
        self.assertEqual(sel.with_receipts([item], [attempted])[1], [])

    def test_unreadable_control_is_named_never_an_empty_inventory(self):
        self.assertEqual(sel.durable_receipts(run=self._run({}, fetch_rc=1, ref_ok=False)),
                         (None, "CONTROL_REF_UNREADABLE (fetch failed)"))
        self.assertEqual(sel.durable_receipts(run=self._run({"no": "receipts"}))[0], None)
