// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Copyright 2026 Ingolf Lohmann.
// Minimal EAP (Effect Acknowledgement) / EMP (Effect Management) vocabulary, as
// used in the repository's MC68000 boundary: D0 boundary codes 0..3 and the
// EFFECT_ACK codes 0..4. The add-on SPEAKS (encodes) and UNDERSTANDS (decodes +
// validates) these; a live Trusted-Mesh connection is a separate endpoint.
const EAPEMP = (() => {
  const D0 = { NOOP:0, HOLD:1, REOBSERVE:2, REQUEST_AUTHORITY:3 };
  const EFFECT_ACK = { NACK:0, CONTINUE:1, ISOLATE:2, BLOCK:3, DONE:4 };
  const ACK_NAME = Object.fromEntries(Object.entries(EFFECT_ACK).map(([k,v]) => [v,k]));
  const d0ok = v => (v & ~3) === 0;
  const ackok = v => v >= 0 && v <= 4;
  function speakEAP({ effect_ack, d0, seed }) {
    if (!ackok(effect_ack) || !d0ok(d0)) throw new Error("invalid EAP codes");
    return { schema:"qikvrt_eap_v1", kind:"EAP", effect_ack, d0, provenance:{ wm:"QIKVRT-WM:v1", seed } };
  }
  function speakEMP({ obligation, effect_ack, seed }) {
    return { schema:"qikvrt_emp_v1", kind:"EMP", obligation:String(obligation||""), effect_ack, provenance:{ wm:"QIKVRT-WM:v1", seed } };
  }
  function understand(m) {
    const kind = m && m.kind;
    const effect_ack = m && m.effect_ack;
    const valid = !!m && (kind === "EAP" || kind === "EMP") && ackok(effect_ack) &&
                  (kind !== "EAP" || d0ok(m.d0)) && !!m.provenance && m.provenance.wm === "QIKVRT-WM:v1";
    return { kind, effect_ack, effect_ack_name: ACK_NAME[effect_ack], seed: m && m.provenance && m.provenance.seed, valid };
  }
  return { D0, EFFECT_ACK, speakEAP, speakEMP, understand };
})();
if (typeof module !== "undefined") module.exports = EAPEMP;
