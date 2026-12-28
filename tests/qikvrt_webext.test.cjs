// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Copyright 2026 Ingolf Lohmann.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const vm = require("node:vm");
const ext = path.join(__dirname, "..", "webext");
const api = require(path.join(ext, "eapemp.js"));
const asset = name => fs.readFileSync(path.join(ext, name));
const wasm = asset("qikvrt_witness.wasm");

test("MV3 permits local WASM without making extension files public", () => {
  const manifest = JSON.parse(asset("manifest.json"));
  assert.equal(manifest.manifest_version, 3);
  assert.equal(manifest.action.default_popup, "popup.html");
  assert.equal(manifest.content_security_policy.extension_pages,
               "script-src 'self' 'wasm-unsafe-eval'; object-src 'self'");
  for (const key of ["web_accessible_resources", "permissions", "host_permissions"])
    assert.deepEqual(manifest[key] ?? [], []);
});

test("original module bytes, no imports, six bits, independently derived seed", () => {
  assert.equal(crypto.createHash("sha256").update(wasm).digest("hex"),
    "ffdc408b2b9a5e22cd24887a2575dc917d505b54c6c4b1d332ceb9702868c646");
  const mod = new WebAssembly.Module(wasm);
  assert.deepEqual(WebAssembly.Module.imports(mod), []);
  const fn = new WebAssembly.Instance(mod).exports;
  const input = "QIK-VRT|causal-light-cone|forward-half|quantum-causality-as-IaC|root=Goldkelch/qik-vrt|seedbits=6|v1";
  assert.equal(fn.qikvrt_seed(), crypto.createHash("sha256").update(input).digest()[31] & 63);
  assert.equal(fn.qikvrt_seed(), 18);
  assert.equal(fn.qikvrt_seed_bits(), 6);
});

test("all D0 and ACK codes survive JSON, including seed boundaries", () => {
  for (const seed of [0, 18, 63]) for (let effect_ack = 0; effect_ack <= 4; ++effect_ack) {
    for (let d0 = 0; d0 <= 3; ++d0) {
      const msg = api.speakEAP({ effect_ack, d0, seed });
      const decoded = api.understand(JSON.parse(JSON.stringify(msg)));
      assert.equal(decoded.valid, true);
      assert.equal(decoded.effect_ack, effect_ack);
      assert.equal(decoded.seed, seed);
    }
    const emp = api.speakEMP({ effect_ack, obligation: "example", seed });
    assert.equal(api.understand(JSON.parse(JSON.stringify(emp))).valid, true);
  }
});

test("reject implicit numeric conversions, fractions, wraparound and invalid ranges", () => {
  const input = { d0: 0, effect_ack: 1, seed: 18, obligation: "example" };
  const msg = api.speakEAP(input);
  const bad = [null, undefined, true, false, "0", {}, [], NaN, Infinity, -1, 0.1, 2 ** 32];
  for (const value of [...bad, 4]) {
    assert.throws(() => api.speakEAP({ ...input, d0: value }));
    assert.equal(api.understand({ ...msg, d0: value }).valid, false);
  }
  for (const value of [...bad, 5]) {
    assert.throws(() => api.speakEMP({ ...input, effect_ack: value }));
    assert.equal(api.understand({ ...msg, effect_ack: value }).valid, false);
  }
  for (const seed of [...bad, 64]) {
    assert.throws(() => api.speakEAP({ ...input, seed }));
    assert.throws(() => api.speakEMP({ ...input, seed }));
    assert.equal(api.understand({ ...msg, provenance: { ...msg.provenance, seed } }).valid, false);
  }
});

test("reject wrong schema, missing stamp and absent or empty obligations", () => {
  const valid = api.speakEMP({ obligation: "example", effect_ack: 1, seed: 18 });
  for (const value of [null, {}, false, { ...valid, kind: "EAP" }, { ...valid, schema: "bad" },
    { ...valid, provenance: {} }, { ...valid, provenance: { wm: "wrong", seed: 18 } }])
    assert.equal(api.understand(value).valid, false);
  for (const obligation of [null, 1, false, {}, undefined, "", "  "]) {
    assert.throws(() => api.speakEMP({ obligation, effect_ack: 1, seed: 18 }));
    assert.equal(api.understand({ ...valid, obligation }).valid, false);
  }
});

async function popup(fetch, overrides = {}) {
  const nodes = { seed: {textContent: ""}, verdict: {}, eap: {} };
  await vm.runInNewContext(asset("popup.js").toString(), {
    document: { getElementById: id => nodes[id] }, EAPEMP: api, WebAssembly, fetch, ...overrides
  }, {timeout: 2000});
  return nodes;
}
const localFetch = async () => ({ ok: true, arrayBuffer: async () => wasm });
test("popup with actual module and local EAP + EMP", async () => {
  const nodes = await popup(localFetch);
  assert.match(nodes.verdict.textContent, /^PASS/);
  assert.match(nodes.seed.textContent, /s=18.*010010/);
  assert.match(nodes.eap.textContent, /CONTINUE/);
});
test("popup refuses wrong width, wrong seed, invalid messages and unreadable modules", async () => {
  const fail = async (fetch, overrides) => {
    const nodes = await popup(fetch, overrides);
    assert.match(nodes.verdict.textContent, /^FAIL/);
    assert.doesNotMatch(nodes.eap.textContent, /CONTINUE/);
  };
  await fail(async () => ({ ok: false }));
  await fail(async () => ({ ok: true, arrayBuffer: async () => new Uint8Array([0]) }));
  await fail(localFetch, { EAPEMP: {...api, understand: () => ({ valid: false })} });
  for (const [seed, width] of [[18, 5], [22, 6]]) {
    const exports = { qikvrt_seed: () => seed, qikvrt_seed_bits: () => width };
    await fail(localFetch, { WebAssembly: { instantiate: async () => ({ instance: {exports} }) } });
  }
});
