// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Copyright 2026 Ingolf Lohmann.
// Compare the locally computed value with the public v1 convention.
const EXPECTED_SEED = 18;
const seedLine = document.getElementById("seed");
const verdict = document.getElementById("verdict");
const details = document.getElementById("eap");

async function run() {
  const response = await fetch("qikvrt_witness.wasm");
  if (!response.ok) throw new Error("Cannot load the packaged WASM module");
  const { instance } = await WebAssembly.instantiate(await response.arrayBuffer(), {});
  const seed = instance.exports.qikvrt_seed();
  const bits = instance.exports.qikvrt_seed_bits();
  seedLine.textContent = "s=" + seed + "  /  " + seed.toString(2).padStart(6, "0") + "  /  " + bits + " bits";
  if (seed !== EXPECTED_SEED || bits !== 6) throw new Error("Unexpected seed or bit width");

  const effect_ack = EAPEMP.EFFECT_ACK.CONTINUE;
  const eap = EAPEMP.speakEAP({ effect_ack, d0: EAPEMP.D0.NOOP, seed });
  const emp = EAPEMP.speakEMP({ effect_ack, obligation: "local-seed-check", seed });
  const valid = [eap, emp].every(message => {
    const decoded = EAPEMP.understand(JSON.parse(JSON.stringify(message)));
    return decoded.valid && decoded.kind === message.kind &&
      decoded.effect_ack === effect_ack && decoded.seed === seed;
  });
  if (!valid) throw new Error("EAP/EMP validation failed");
  details.textContent = "Both messages validated · CONTINUE";
  verdict.className = "ok";
  verdict.textContent = "PASS — 6-bit reference value matches";
}
run().catch(error => {
  if (!seedLine.textContent.startsWith("s=")) seedLine.textContent = "WASM unavailable";
  details.textContent = "No acknowledgement issued";
  verdict.className = "no";
  verdict.textContent = "FAIL — " + error.message;
});
