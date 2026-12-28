// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Copyright 2026 Ingolf Lohmann.
// Loads the freestanding WASM witness and verifies the 6-bit provenance seed
// in-browser. Same source of truth as the native binaries (qikvrt_witness.c).
const EXPECTED_SEED = 18; // reproducible from the lineage root; the WASM re-derives it, never trusts this.
async function run() {
  const url = (typeof chrome !== "undefined" && chrome.runtime) ? chrome.runtime.getURL("qikvrt_witness.wasm") : "qikvrt_witness.wasm";
  const { instance } = await WebAssembly.instantiateStreaming
    ? await WebAssembly.instantiateStreaming(fetch(url), {})
    : await WebAssembly.instantiate(await (await fetch(url)).arrayBuffer(), {});
  const seed = instance.exports.qikvrt_seed();
  const bits = instance.exports.qikvrt_seed_bits();
  document.getElementById("seed").innerHTML =
    `WASM-derived seed: <code>s=${seed}</code> (${bits}-bit, independent SHA-256)`;
  const ok = seed === EXPECTED_SEED;
  const v = document.getElementById("verdict");
  v.textContent = ok ? "PASS — provenance seed verified in-browser" : "FAIL — seed mismatch";
  v.className = ok ? "ok b" : "no b";
  // EAP/EMP: speak an Effect-Acknowledgement carrying the provenance stamp, then understand it back.
  const msg = EAPEMP.speakEAP({ effect_ack: EAPEMP.EFFECT_ACK.CONTINUE, d0: EAPEMP.D0.NOOP, seed });
  const parsed = EAPEMP.understand(msg);
  document.getElementById("eap").innerHTML =
    `spoke+understood: <code>${parsed.kind}</code> ack=<code>${parsed.effect_ack_name}</code> stamp s=<code>${parsed.seed}</code> valid=<code>${parsed.valid}</code>`;
}
run().catch(e => { document.getElementById("verdict").textContent = "error: " + e; });
