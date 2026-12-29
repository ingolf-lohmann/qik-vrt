#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""docs/control/index.html: the acceptance and recovery surface orders what the core says and selects nothing.

The page's rules are one script without network or DOM (id "control-logic"). These tests run exactly that
text under Node, and read the rest of the page for what it must never do: write, hold a credential, act on a
clock, or name a state "current" that it has not just read (docs/QIKVRT_OPERATIVE_SITE_V1.md, rules 1 to 5).
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "control" / "index.html"
TEXT = PAGE.read_text(encoding="utf-8")
SCRIPTS = re.findall(r"<script([^>]*)>(.*?)</script>", TEXT, flags=re.S)
LOGIC = next(body for attrs, body in SCRIPTS if 'id="control-logic"' in attrs)
SHELL = next(body for attrs, body in SCRIPTS if 'id="control-logic"' not in attrs)

HARNESS = r"""
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const box = {}; vm.createContext(box); vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), box);
const K = box.QIKVRTControl;
const A = 'a'.repeat(40), B = 'b'.repeat(40), M = 'c'.repeat(40), N = 'd'.repeat(40), NOW = Date.parse('2026-12-29T12:00:00Z');
const eq = (got, want, what) => assert.deepStrictEqual(JSON.parse(JSON.stringify(got)), want, what);
const state = (r, want, what) => assert.strictEqual(r.state, want, what + ': ' + r.why);
let n = 0; const test = (name, fn) => { fn(); n++; };

// A small world in the shapes the core publishes (qikvrt_operative_projection_v1 and its two sources).
function world(change = {}) {
  const projection = {schema: 'qikvrt_operative_projection_v1', authority: false, scheduler: false, grants_execution: false, source_head: M,
    control: {commit: A, epoch: 7, phase: 'OPEN', writer_active: false}, ready: [], next_step: null,
    items: {D1: {status: 'done', title: 'seen by the core'}, D2: {status: 'done', title: 'entered by an author'}, LS3: {status: 'done', title: 'proof'},
      P1: {status: 'open', title: 'needs a session'}, P2: {status: 'open', title: 'waits for P1'}, E1: {status: 'open', title: 'provider'},
      E2: {status: 'open', title: 'owner decides'}, X1: {status: 'open', title: 'host'}, X2: {status: 'open', title: 'human gate'},
      Q1: {status: 'open', title: 'asked a peer'}, T1: {status: 'open', title: 'origin refuses'}, W1: {status: 'open', title: 'tried'}, U1: {status: 'open', title: 'nothing known'}},
    receipts: {D1: {state: 'DONE', cause: 'SEEN', observed_at: '2026-12-29T10:00:00Z', run_id: 1}, LS3: {state: 'DONE', cause: 'MEASURED', observed_at: '2026-12-28T09:00:00Z', run_id: 2},
      Q1: {state: 'ATTEMPTED', cause: 'NO_BOUND_REPLY_ON_CHANNEL', observed_at: '2026-12-29T11:00:00Z', run_id: 3},
      T1: {state: 'ATTEMPTED', cause: 'ORIGIN_HOST_REJECTS_TLS_FOR_HOSTNAME', observed_at: '2026-12-27T11:00:00Z', run_id: 4},
      W1: {state: 'ATTEMPTED', cause: 'NO_QUALIFIED_CANDIDATE', observed_at: '2026-12-29T11:30:00Z', run_id: 5}},
    open: {human_interventions: [], obligations: [
      {id: 'P1', carrier: 'capability:in_session', carrier_item: 'P1', carrier_class: 'CAPABILITY_UNRESOLVED', missing: 'capability:in_session', recovery_chain: []},
      {id: 'P2', carrier: null, carrier_item: 'P1', carrier_class: 'INTRINSIC_EXECUTABLE', missing: 'blocked_by:P1', recovery_chain: ['P1']},
      {id: 'E1', carrier: 'capability:needs_authenticated_provider_access', carrier_item: 'E1', carrier_class: 'INTRINSIC_RECOVERABLE', missing: 'capability:needs_authenticated_provider_access', recovery_chain: []},
      {id: 'E2', carrier: 'authorization:owner_decision_required', carrier_item: 'E2', carrier_class: 'CAPABILITY_UNRESOLVED', missing: 'authorization:owner_decision_required', recovery_chain: []},
      {id: 'X1', carrier: 'capability:needs_host', carrier_item: 'X1', carrier_class: 'INTRINSIC_RECOVERABLE', missing: 'capability:needs_host', recovery_chain: []},
      {id: 'X2', carrier: 'gate:human_production', carrier_item: 'X2', carrier_class: 'POLICY_GATE', missing: 'gate:human_production', recovery_chain: []}]}};
  const ack = state => ({state, ordinary_release: state === 'EFFECT_ACK_DONE'});
  const control = {epoch: 7, phase: 'OPEN', receipts: {D1: {...projection.receipts.D1, item_id: 'D1', item_digest: 'x', effect_ack: ack('EFFECT_ACK_DONE')},
    LS3: {...projection.receipts.LS3, item_id: 'LS3', item_digest: 'y', effect_ack: ack('EFFECT_ACK_DONE')},
    Q1: {...projection.receipts.Q1, item_id: 'Q1', effect_ack: ack('EFFECT_ACK_CONTINUE')}}};
  const ledger = {epoch: 7, through: A, violations: [], withdrawn_violations: [], rehearsals: {'R2@1': {verdict: 'INTRINSIC_CONTINUATION_VERIFIED'}},
    obligations: {'D1@1': {item_id: 'D1', state: 'FULFILLED', fulfilled_epoch: 5, observed_at: '2026-12-29T10:00:00Z'}, 'LS3@1': {item_id: 'LS3', state: 'FULFILLED', fulfilled_epoch: 6, observed_at: '2026-12-28T09:00:00Z'},
      'Q1@1': {item_id: 'Q1', state: 'OPEN', fulfilled_epoch: null}}};
  const x = {now: NOW, projection, control, controlSha: A, ledger, queue: {epoch: 3, lease: null, queue: []}, main: {sha: M, tree: N}, digests: {D1: 'x', LS3: 'y'},
    ci: {run: {status: 'completed', conclusion: 'success'}}, red: {count: 0, more: false}, running: false, ...change};
  x.valid = K.validity(x.projection, x.controlSha, x.main && x.main.sha);
  x.rows = x.projection ? K.obligations(x) : [];
  x.standstill = K.standstill(x.projection || {}, x.valid, x.running);
  x.tiles = K.tiles(x); x.gates = K.gates(x); x.done = K.done(x.gates); x.tiles = K.tiles(x);
  return x;
}
const by = (x, id) => x.rows.find(r => r.id === id);
const gate = (x, id) => x.gates.find(g => g.id === id);
const clone = v => JSON.parse(JSON.stringify(v));

test('eight states, each with a meaning and a rule', () => {
  eq(K.STATES, ['VERIFIED', 'PENDING', 'READY', 'STALE', 'BLOCKED_EXTERNAL', 'BLOCKED_PRODUCTION', 'REFUSED', 'UNKNOWN']);
  for (const s of K.STATES) assert.ok(K.MEANING[s][0] && K.MEANING[s][1], s);
});

test('a projection of another state is never current', () => {
  const p = world().projection;
  state(K.validity(p, A, M), 'VERIFIED', 'same control state and main');
  state(K.validity(p, B, M), 'STALE', 'the control state moved');
  state(K.validity(p, A, N), 'STALE', 'main moved');
  state(K.validity(null, A, M), 'UNKNOWN', 'no projection');
  state(K.validity(p, null, M), 'UNKNOWN', 'no control state');
  state(K.validity(p, A, null), 'UNKNOWN', 'no main');
  const old = world({controlSha: B});
  for (const r of old.rows) state(r, 'STALE', r.id);
  const blind = world({main: null});
  for (const r of blind.rows) state(r, 'UNKNOWN', r.id);
});

test('every obligation gets exactly the state its evidence carries', () => {
  const x = world();
  state(by(x, 'D1'), 'VERIFIED', 'effect seen by the core');
  state(by(x, 'D2'), 'UNKNOWN', 'entered as done by an author, no receipt');
  state(by(x, 'P1'), 'PENDING', 'needs a session');
  state(by(x, 'P2'), 'PENDING', 'waits for a predecessor');
  state(by(x, 'E1'), 'BLOCKED_EXTERNAL', 'provider access');
  state(by(x, 'E2'), 'BLOCKED_EXTERNAL', 'owner decision');
  state(by(x, 'X1'), 'BLOCKED_PRODUCTION', 'host');
  state(by(x, 'X2'), 'BLOCKED_PRODUCTION', 'human production gate');
  state(by(x, 'Q1'), 'BLOCKED_EXTERNAL', 'asked, no reply');
  state(by(x, 'T1'), 'BLOCKED_PRODUCTION', 'the origin answers no valid TLS');
  state(by(x, 'W1'), 'PENDING', 'tried, waits for a changed premise');
  state(by(x, 'U1'), 'UNKNOWN', 'no carrier, no receipt');
  assert.strictEqual(x.rows.length, Object.keys(x.projection.items).length);
});

test('ready is the core\'s word, a violation refuses, a changed item makes its receipt stale', () => {
  const p = clone(world().projection); p.ready = ['P1'];
  state(by(world({projection: p}), 'P1'), 'READY', 'the executor names it');
  const l = clone(world().ledger); l.violations = [{item: 'D1', kind: 'FULFILLED_TWICE'}];
  state(by(world({ledger: l}), 'D1'), 'REFUSED', 'violation in the ledger');
  state(by(world({digests: {D1: 'other', LS3: 'y'}}), 'D1'), 'STALE', 'the receipt is for an earlier wording');
  state(by(world({digests: null}), 'D1'), 'VERIFIED', 'without a backlog the wording is not compared');
});

test('the ledger alone can carry a fulfilment; superseded entries say nothing', () => {
  const p = clone(world().projection); delete p.receipts.D1;
  state(by(world({projection: p}), 'D1'), 'VERIFIED', 'fulfilled in the ledger');
  const l = clone(world().ledger); l.obligations['D1@1'].state = 'SUPERSEDED';
  state(by(world({projection: p, ledger: l}), 'D1'), 'UNKNOWN', 'only a superseded entry');
  assert.strictEqual(K.ledgerOf(l, 'D1'), null);
  l.obligations['D1@2'] = {item_id: 'D1', state: 'OPEN'};
  assert.strictEqual(K.ledgerOf(l, 'D1').state, 'OPEN');
});

test('the six conjuncts in the best world this page can read: five can be verified, the first cannot', () => {
  const p = clone(world().projection), c = clone(world().control), l = clone(world().ledger);
  p.items = {D1: p.items.D1, LS3: p.items.LS3}; p.open.obligations = []; p.receipts = {D1: p.receipts.D1, LS3: p.receipts.LS3};
  delete c.receipts.Q1; delete l.obligations['Q1@1'];
  const x = world({projection: p, control: c, ledger: l});
  eq(x.gates.map(g => [g.id, g.state]), [['ROOT_CAUSE_ELIMINATED', 'UNKNOWN'], ['INTRINSIC_CONTINUATION_VERIFIED', 'VERIFIED'], ['ALL_SAFETY_INVARIANTS_VERIFIED', 'VERIFIED'],
    ['EAP_VERIFIED', 'VERIFIED'], ['EMP_VERIFIED', 'VERIFIED'], ['ALL_OBLIGATIONS_FULFILLED', 'VERIFIED']]);
  assert.strictEqual(x.done, false, 'five verified conjuncts do not make up for the sixth');
  state(x.tiles.prod, 'PENDING', 'not accepted');
  state(gate(world({projection: p, control: c, ledger: l, red: {count: 2, more: false}}), 'ROOT_CAUSE_ELIMINATED'), 'PENDING', 'red runs are evidence against');
  state(gate(world({projection: p, control: c, ledger: l, red: null}), 'ROOT_CAUSE_ELIMINATED'), 'UNKNOWN', 'runs not read');
  assert.strictEqual(K.done(x.gates.map(g => ({...g, state: 'VERIFIED'}))), true);
  assert.strictEqual(K.done(x.gates.slice(1).map(g => ({...g, state: 'VERIFIED'}))), false, 'six, not five');
});

test('the real mixed world: nothing is verified that is not', () => {
  const x = world();
  eq(x.gates.map(g => [g.id, g.state]), [['ROOT_CAUSE_ELIMINATED', 'UNKNOWN'], ['INTRINSIC_CONTINUATION_VERIFIED', 'VERIFIED'], ['ALL_SAFETY_INVARIANTS_VERIFIED', 'VERIFIED'],
    ['EAP_VERIFIED', 'PENDING'], ['EMP_VERIFIED', 'PENDING'], ['ALL_OBLIGATIONS_FULFILLED', 'PENDING']]);
  assert.match(gate(x, 'ALL_OBLIGATIONS_FULFILLED').why, /^2 von 13 /);
  state(x.tiles.prod, 'BLOCKED_PRODUCTION', 'host, human gate, origin');
  assert.match(x.tiles.prod.why, /T1, X1, X2/);
});

test('each conjunct fails on its own evidence', () => {
  const base = world();
  const p = clone(base.projection); p.items.LS3.status = 'open'; delete p.receipts.LS3;
  state(gate(world({projection: p}), 'INTRINSIC_CONTINUATION_VERIFIED'), 'PENDING', 'LS3 is open');
  const l0 = clone(base.ledger); l0.rehearsals = {'R1@1': {verdict: 'RECOVERY_WITHOUT_INTERVENTION_VERIFIED'}};
  state(gate(world({ledger: l0}), 'INTRINSIC_CONTINUATION_VERIFIED'), 'PENDING', 'no rehearsal with this verdict');
  const h = clone(base.projection); h.open.human_interventions = [{id: 'x'}];
  state(gate(world({projection: h}), 'INTRINSIC_CONTINUATION_VERIFIED'), 'PENDING', 'a human intervention is needed');
  const r = clone(base.projection); r.ready = ['P1'];
  state(gate(world({projection: r}), 'INTRINSIC_CONTINUATION_VERIFIED'), 'REFUSED', 'executable and nobody executes');
  state(gate(world({projection: r, running: true}), 'INTRINSIC_CONTINUATION_VERIFIED'), 'VERIFIED', 'the executor works on it');

  state(gate(world({ci: {run: {status: 'completed', conclusion: 'failure'}}}), 'ALL_SAFETY_INVARIANTS_VERIFIED'), 'REFUSED', 'the test of the exact commit is red');
  state(gate(world({ci: {run: {status: 'in_progress', conclusion: null}}}), 'ALL_SAFETY_INVARIANTS_VERIFIED'), 'PENDING', 'the test runs');
  state(gate(world({ci: {run: null}}), 'ALL_SAFETY_INVARIANTS_VERIFIED'), 'PENDING', 'no test of this commit yet');
  state(gate(world({ci: null}), 'ALL_SAFETY_INVARIANTS_VERIFIED'), 'UNKNOWN', 'runs not read');
  const a = clone(base.projection); a.grants_execution = true;
  state(gate(world({projection: a}), 'ALL_SAFETY_INVARIANTS_VERIFIED'), 'REFUSED', 'a projection that grants execution');
  const l1 = clone(base.ledger); l1.through = B;
  state(gate(world({ledger: l1}), 'ALL_SAFETY_INVARIANTS_VERIFIED'), 'STALE', 'the ledger ends before the control state');
  state(gate(world({ledger: l1}), 'EMP_VERIFIED'), 'STALE', 'the ledger ends before the control state');
  const l2 = clone(base.ledger); l2.violations = [{item: 'Q1', kind: 'FULFILLED_TWICE'}];
  for (const id of ['ALL_SAFETY_INVARIANTS_VERIFIED', 'EMP_VERIFIED', 'ALL_OBLIGATIONS_FULFILLED']) state(gate(world({ledger: l2}), id), 'REFUSED', id);
  state(world({ledger: l2}).tiles.writer, 'REFUSED', 'violation');
  state(gate(world({ledger: null}), 'EMP_VERIFIED'), 'UNKNOWN', 'ledger not read');

  const c = clone(base.control); c.receipts.D1.effect_ack.state = 'EFFECT_ACK_CONTINUE';
  state(gate(world({control: c}), 'EAP_VERIFIED'), 'REFUSED', 'DONE without a completed effect');
  state(gate(world({control: null}), 'EAP_VERIFIED'), 'UNKNOWN', 'control state not read');
  for (const g of world({controlSha: B}).gates.filter(g => !/ROOT|SAFETY|EMP/.test(g.id))) state(g, 'STALE', g.id);
});

test('writer and lease', () => {
  state(world().tiles.writer, 'VERIFIED', 'nobody writes');
  assert.strictEqual(world().tiles.writer.value, 'kein Writer');
  const c = clone(world().control); c.phase = 'CLAIMED'; c.holder = {run_id: 9}; c.lease_expires_at = '2026-12-29T12:30:00Z';
  const live = world({control: c}); state(live.tiles.writer, 'VERIFIED', 'one writer with a live lease'); assert.strictEqual(live.tiles.writer.value, 'ein Writer');
  c.lease_expires_at = '2026-12-29T11:00:00Z';
  state(world({control: c}).tiles.writer, 'STALE', 'the lease ran out');
  const idle = clone(world().control); idle.phase = 'IDLE';
  assert.strictEqual(world({control: idle}).tiles.writer.value, 'kein Writer');
  state(world({queue: {epoch: 3, queue: [], lease: {pr: 5, expires_at: '2026-12-29T11:59:00Z'}}}).tiles.writer, 'STALE', 'the queue lease ran out');
  state(world({queue: {epoch: 3, queue: [], lease: {pr: 5, expires_at: '2026-12-29T12:59:00Z'}}}).tiles.writer, 'VERIFIED', 'one pull request holds main');
  state(world({queue: null}).tiles.writer, 'UNKNOWN', 'queue not read');
  state(world({control: null}).tiles.writer, 'UNKNOWN', 'control state not read');
  state(world({control: null}).tiles.epoch, 'UNKNOWN', 'not read back');
  state(world({main: null}).tiles.head, 'UNKNOWN', 'main not read');
  state(world({ci: {run: {status: 'completed', conclusion: 'failure'}}}).tiles.head, 'REFUSED', 'red test');
});

test('four dimensions of a pull request stay apart', () => {
  const H = 'e'.repeat(40), O = 'f'.repeat(40), pr = {number: 9, head: {sha: H}, user: {login: 'author'}};
  const user = login => ({login, type: 'User'}), ok = [{name: 'test', status: 'completed', conclusion: 'success'}];
  const gate = (state, description) => [{context: 'QIKVRT required code-owner review', state, description}];
  const entry = '<!-- qikvrt-owner-principal-review-v1 -->\n```json\n{}\n```\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_';
  let d = K.dimensions(pr, gate('success', 'OWNER_PRINCIPAL_REVIEW_CURRENT'), ok, [{user: user('author'), state: 'COMMENTED', commit_id: H, body: entry}]);
  eq([d.normative.state, d.technical.state, d.independent.state, d.self.state], ['VERIFIED', 'VERIFIED', 'PENDING', 'REFUSED'], 'a green gate and a self-entry are no independent approval');
  d = K.dimensions(pr, gate('pending', 'OWNER_PRINCIPAL_REVIEW_MISSING'), ok, [{user: user('reviewer'), state: 'APPROVED', commit_id: H, body: ''}]);
  eq([d.normative.state, d.technical.state, d.independent.state, d.self.state], ['PENDING', 'VERIFIED', 'VERIFIED', 'VERIFIED'], 'an independent approval does not open the gate here');
  d = K.dimensions(pr, [], [], [{user: user('reviewer'), state: 'APPROVED', commit_id: O, body: ''}]);
  eq([d.normative.state, d.technical.state, d.independent.state], ['UNKNOWN', 'UNKNOWN', 'STALE'], 'an approval of an earlier head is stale');
  d = K.dimensions(pr, gate('failure', 'X'), [{name: 'test', status: 'completed', conclusion: 'failure'}], [{user: {login: 'github-actions[bot]', type: 'Bot'}, state: 'APPROVED', commit_id: H, body: ''},
    {user: user('author'), state: 'APPROVED', commit_id: H, body: ''}, {user: user('author'), state: 'COMMENTED', commit_id: H, body: '<!-- qikvrt-owner-principal-review-v1 -->'}]);
  eq([d.normative.state, d.technical.state, d.independent.state, d.self.state], ['REFUSED', 'REFUSED', 'PENDING', 'UNKNOWN'], 'a bot and the author are not independent; an unmarked entry is unknown');
  d = K.dimensions(pr, [], [{name: 'test', status: 'in_progress'}, {name: 'other', status: 'completed', conclusion: 'failure'}], []);
  eq([d.technical.state, d.self.state], ['PENDING', 'VERIFIED']);
});

test('progress in two windows and the difference since the last readback', () => {
  const x = world({commits: {last: 152, before: 31}});
  const w = K.windows(x);
  eq(w.map(r => r.n), [[152, 31], [2, 1], [1, 1]]);
  eq(K.windows(world({commits: null, control: null, ledger: null})).map(r => r.n), [null, null, null]);
  const a = K.summary(world()), l = clone(world().ledger); l.violations = [{item: 'D1', kind: 'K'}];
  const b = K.summary(world({ledger: l, main: {sha: N, tree: N}}));
  assert.strictEqual(K.changes(null, a), null);
  eq(K.changes(a, a), []);
  const diff = K.changes(a, b);
  assert.ok(diff.includes('main: cccccccc → dddddddd') && diff.some(t => /^EMP_VERIFIED: PENDING → REFUSED$/.test(t)) && diff.some(t => /^D1: VERIFIED → STALE$/.test(t)), diff.join(' | '));
});

console.log('ok ' + n);
"""


class Rules(unittest.TestCase):
    def test_the_rules_of_the_page_under_node(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required: the rules of the page are JavaScript and are tested as written")
        with tempfile.TemporaryDirectory() as folder:
            logic, harness = pathlib.Path(folder) / "logic.js", pathlib.Path(folder) / "harness.js"
            logic.write_text(LOGIC, encoding="utf-8")
            harness.write_text(HARNESS, encoding="utf-8")
            done = subprocess.run([node, str(harness), str(logic)], capture_output=True, text=True, timeout=120)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "ok 11"), done.stderr[-3000:])

    def test_the_rules_touch_neither_network_nor_page(self):
        for word in ("fetch(", "document.", "localStorage", "XMLHttpRequest", "setInterval", "setTimeout", "window."):
            self.assertNotIn(word, LOGIC, word)


class Surface(unittest.TestCase):
    """What the page must never be: a writer, a holder of credentials, a clock, a second selection."""

    def test_it_only_reads_and_only_from_github(self):
        self.assertEqual(len(SCRIPTS), 2)
        self.assertEqual(TEXT.count("fetch("), 1, "one reader for every request")
        self.assertIn("const r = await fetch(url, {headers: url.startsWith(API) ? {accept: 'application/vnd.github+json'} : {}, cache: 'no-store'});", SHELL)
        for word in ("method:", "'POST'", '"POST"', "PATCH", "PUT'", "DELETE", "sendBeacon", "XMLHttpRequest", "WebSocket", "<form", "navigator.credentials"):
            self.assertNotIn(word, TEXT, word)
        hosts = set(re.findall(r"https://[a-z0-9.-]+", SHELL))
        self.assertEqual(hosts, {"https://api.github.com", "https://raw.githubusercontent.com", "https://github.com"})
        self.assertNotRegex(TEXT, r"(?i)authorization|bearer|token|secret|password|apikey")
        self.assertNotRegex(TEXT, r"<(?:script|link|img|iframe)[^>]+(?:src|href)=\"https?://", "nothing is loaded from a third host")

    def test_no_clock_starts_a_reading_and_nothing_is_dispatched(self):
        for word in ("setInterval", "setTimeout", "requestAnimationFrame", "/dispatches", "workflow_dispatch'"):
            self.assertNotIn(word, SHELL, word)
        self.assertEqual(SHELL.count("load();"), 1, "read once on opening")
        self.assertIn("$('reload').addEventListener('click', load);", SHELL)
        self.assertIn("$('rest').addEventListener('click', loadRest);", SHELL)
        self.assertEqual(SHELL.count("addEventListener("), 4, "two buttons at the top, one filter, one per pull request")

    def test_one_reading_costs_what_the_page_says(self):
        core = re.search(r"await Promise\.all\(\[\n(.*?)\]\);\n  const controlSha", SHELL, flags=re.S).group(1)
        rest = re.search(r"before\] = await Promise\.all\(\[\n(.*?)\]\);\n  S\.rest = ", SHELL, flags=re.S).group(1)
        self.assertEqual((core.count("get(API + "), core.count("count(API + ")), (8, 0))
        self.assertEqual((rest.count("get(API + "), rest.count("count(API + ")), (4, 2))
        self.assertEqual((SHELL.count("get(API + "), SHELL.count("count(API + ")), (15, 2), "three more for one pull request, on request only")
        self.assertIn("Der Kern der Seite braucht 8, der Rest 6;", TEXT)
        self.assertIn("// The core of the page: 8 reads of the API;", SHELL)
        self.assertIn("// The rest costs 6 more reads.", SHELL)
        self.assertIn("if (!limit || limit.left >= 14) await loadRest(); else showFresh();", SHELL)
        self.assertIn(">Auch den Rest lesen (6 Lesezugriffe)</button>", TEXT)

    def test_files_are_read_at_the_exact_commit_never_at_a_moving_name(self):
        raw = re.findall(r"get\(RAW \+ ([^)]*?) \+ '/", SHELL)
        self.assertEqual(sorted(raw), ["controlSha", "main.sha", "refL.object.sha", "refP.object.sha"])

    def test_data_reaches_the_page_as_text_only(self):
        for word in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            self.assertNotIn(word, TEXT, word)

    def test_it_says_what_it_is(self):
        for sentence in ("Sie wählt keinen Schritt aus, gibt nichts frei und löst nichts aus: keine Autorität, kein Scheduler, kein zweiter Controller.",
                         "Die Auswahl trifft allein der Executor; diese Seite gibt sie wieder.",
                         "Nicht kompensierbar: Alle sechs Bedingungen müssen einzeln nachgewiesen sein.",
                         "Was die Seite nicht lesen kann, heißt UNKNOWN. Was für einen älteren Stand gilt, heißt STALE."):
            self.assertIn(sentence, TEXT)
        for section in ("predicate", "next", "obligations", "blockers", "prs", "ci", "authority", "checkpoints", "continuation", "eap", "anchors", "legend"):
            self.assertIn(f'<section id="{section}">', TEXT)
        for tile in ("Entwicklungsepoche", "Exact-HEAD/TREE", "Writer / Lease", "Produktive Abnahme"):
            self.assertIn(f"<h2>{tile}</h2>", TEXT)
        for name in ("normative Gültigkeit", "technische Prüfung", "unabhängige Code-Owner-Freigabe", "Selbstfreigabe"):
            self.assertIn(name, TEXT)

    def test_the_site_document_lists_the_surface(self):
        doc = (ROOT / "docs" / "QIKVRT_OPERATIVE_SITE_V1.md").read_text(encoding="utf-8")
        self.assertIn("docs/control/index.html", doc)
        self.assertIn("https://ingolf-lohmann.github.io/qik-vrt/control/", doc)
        ids = re.findall(r"const r\d = '", LOGIC)
        self.assertEqual(len(ids), 6)
        for gate in ("ROOT_CAUSE_ELIMINATED", "INTRINSIC_CONTINUATION_VERIFIED", "ALL_SAFETY_INVARIANTS_VERIFIED", "EAP_VERIFIED", "EMP_VERIFIED", "ALL_OBLIGATIONS_FULFILLED"):
            self.assertIn(gate, doc)


if __name__ == "__main__":
    unittest.main()
