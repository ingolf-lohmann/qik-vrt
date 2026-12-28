// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// P2 (docs/QIKVRT_OPERATIVE_SITE_V1.md, rules 2 and 3): a signed, explicitly granted peer may only
// ask the existing executor workflow to run. It never selects a step; claim decides.
import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {randomBytes} from 'node:crypto';
import {createMonitor, replicationSignature} from './server.mjs';

const PATH = '/api/mesh-work/executor-dispatch';
const secret = 'p'.repeat(40), other = 'q'.repeat(40);
const peers = [
  {node_id: 'site:cognition-workspace', repository: 'ingolf-lohmann/qik-vrt', secret, grants: ['executor:dispatch']},
  {node_id: 'peer:no-grant', repository: 'ingolf-lohmann/qik-vrt', secret: other},
  {node_id: 'peer:foreign', repository: 'Goldkelch/qik-vrt', secret: 'r'.repeat(40), grants: ['executor:dispatch']},
];

function github({pending = [], dispatchStatus = 204} = {}) {
  const calls = [];
  const fetch = async (url, init = {}) => {
    calls.push({url: String(url), method: init.method || 'GET', headers: init.headers, body: init.body});
    if ((init.method || 'GET') === 'GET')
      return new Response(JSON.stringify({workflow_runs: pending}), {status: 200, headers: {'content-type': 'application/json'}});
    return new Response(null, {status: dispatchStatus});
  };
  return {calls, fetch};
}

async function start(t, dispatch) {
  const dir = mkdtempSync(join(tmpdir(), 'qikvrt-dispatch-test-'));
  const monitor = createMonitor({env: {QIKVRT_GITHUB_WEBHOOK_SECRET: 's'.repeat(40)}, statePath: join(dir, 'node.json'),
    observe: async () => null, meshWorkPeers: peers, executorDispatch: dispatch});
  await new Promise(resolve => monitor.server.listen(0, '127.0.0.1', resolve));
  t.after(async () => {monitor.server.closeAllConnections(); await new Promise(r => monitor.server.close(r)); rmSync(dir, {recursive: true, force: true});});
  return 'http://127.0.0.1:' + monitor.server.address().port;
}

function body(extra = {}, at = new Date()) {
  return JSON.stringify({issued_at: at.toISOString(), nonce: randomBytes(16).toString('hex'), ...extra});
}

async function call(url, {node = peers[0].node_id, key = secret, raw = body(), method = 'POST', path = PATH} = {}) {
  const response = await fetch(url + path, {method, headers: {'content-type': 'application/json', 'x-qikvrt-mesh-node': node,
    'x-qikvrt-replication-signature': replicationSignature(method === 'GET' ? '' : raw, method, path, key)},
    body: method === 'GET' ? undefined : raw});
  return {status: response.status, value: await response.json()};
}

test('a granted peer starts only the fixed executor workflow on main, with the server-side token', async t => {
  const gh = github(); const url = await start(t, {token: 'server-side-token', fetch: gh.fetch});
  const r = await call(url);
  assert.equal(r.status, 202);
  assert.equal(r.value.dispatched, true);
  assert.equal(r.value.effect_ack_done, false);
  const post = gh.calls.find(c => c.method === 'POST');
  assert.equal(post.url, 'https://api.github.com/repos/ingolf-lohmann/qik-vrt/actions/workflows/qikvrt_backlog_executor.yml/dispatches');
  assert.deepEqual(JSON.parse(post.body), {ref: 'main'});        // no step, no input: claim selects
  assert.equal(post.headers.authorization, 'Bearer server-side-token');
  assert.ok(!JSON.stringify(r.value).includes('server-side-token'));
});

test('authentication without the explicit grant is refused', async t => {
  const gh = github(); const url = await start(t, {token: 'x', fetch: gh.fetch});
  const r = await call(url, {node: 'peer:no-grant', key: other});
  assert.equal(r.status, 403); assert.equal(r.value.error, 'EXECUTOR_DISPATCH_GRANT_REQUIRED');
  assert.equal(gh.calls.length, 0);
});

test('a granted peer of another repository is refused', async t => {
  const gh = github(); const url = await start(t, {token: 'x', fetch: gh.fetch});
  const r = await call(url, {node: 'peer:foreign', key: 'r'.repeat(40)});
  assert.equal(r.status, 403); assert.equal(r.value.error, 'EXECUTOR_REPOSITORY_MISMATCH');
  assert.equal(gh.calls.length, 0);
});

test('unknown peers and wrong signatures never reach GitHub', async t => {
  const gh = github(); const url = await start(t, {token: 'x', fetch: gh.fetch});
  assert.equal((await call(url, {node: 'peer:unknown'})).status, 403);
  assert.equal((await call(url, {key: other})).status, 401);
  assert.equal(gh.calls.length, 0);
});

test('the request cannot choose a step, workflow, ref or input', async t => {
  const gh = github(); const url = await start(t, {token: 'x', fetch: gh.fetch});
  for (const extra of [{item: 'E1'}, {workflow: 'qikvrt_release.yml'}, {ref: 'evil'}, {inputs: {origin: '1'}}]) {
    const r = await call(url, {raw: body(extra)});
    assert.equal(r.status, 400, JSON.stringify(extra)); assert.equal(r.value.error, 'EXECUTOR_DISPATCH_REQUEST_INVALID');
  }
  assert.equal(gh.calls.length, 0);
});

test('a replayed or stale signed request is refused', async t => {
  const gh = github(); const url = await start(t, {token: 'x', fetch: gh.fetch});
  const raw = body();
  assert.equal((await call(url, {raw})).status, 202);
  const again = await call(url, {raw});
  assert.equal(again.status, 409); assert.equal(again.value.error, 'EXECUTOR_DISPATCH_REPLAY');
  const old = await call(url, {raw: body({}, new Date(Date.now() - 10 * 60 * 1000))});
  assert.equal(old.status, 409); assert.equal(old.value.error, 'EXECUTOR_DISPATCH_STALE');
  assert.equal(gh.calls.filter(c => c.method === 'POST').length, 1);
});

test('a pending executor run is not triggered twice', async t => {
  const gh = github({pending: [{id: 7, status: 'queued'}]}); const url = await start(t, {token: 'x', fetch: gh.fetch});
  const r = await call(url);
  assert.equal(r.status, 409); assert.equal(r.value.error, 'EXECUTOR_RUN_ALREADY_PENDING');
  assert.deepEqual(r.value.pending_runs, [7]);
  assert.equal(gh.calls.filter(c => c.method === 'POST').length, 0);
});

test('without a configured server-side identity nothing is dispatched', async t => {
  const url = await start(t, undefined);
  const r = await call(url);
  assert.equal(r.status, 503); assert.equal(r.value.error, 'EXECUTOR_DISPATCH_NOT_CONFIGURED');
});

test('a refusal by GitHub is reported, not turned into success', async t => {
  const gh = github({dispatchStatus: 403}); const url = await start(t, {token: 'x', fetch: gh.fetch});
  const r = await call(url);
  assert.equal(r.status, 502); assert.equal(r.value.error, 'EXECUTOR_DISPATCH_REFUSED'); assert.equal(r.value.github_status, 403);
});

test('only POST is accepted on the dispatch route', async t => {
  const gh = github(); const url = await start(t, {token: 'x', fetch: gh.fetch});
  assert.equal((await call(url, {method: 'GET'})).status, 405);
  assert.equal(gh.calls.length, 0);
});

test('the edge matches paths without case; the server does not, so /API/... never dispatches', async t => {
  const gh = github(); const url = await start(t, {token: 'x', fetch: gh.fetch});
  const raw = body(), path = '/API/mesh-work/executor-dispatch';
  const r = await fetch(url + path, {method: 'POST', headers: {'content-type': 'application/json', 'x-qikvrt-mesh-node': peers[0].node_id,
    'x-qikvrt-replication-signature': replicationSignature(raw, 'POST', path, secret)}, body: raw});
  assert.equal(r.status, 405);
  assert.equal(gh.calls.length, 0);
});
