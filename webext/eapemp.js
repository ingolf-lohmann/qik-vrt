// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Copyright 2026 Ingolf Lohmann.
// Local, strictly typed vocabulary. No authority, network, or delivery semantics.
const EAPEMP = (() => {
  const D0 = Object.freeze({ NOOP: 0, HOLD: 1, REOBSERVE: 2, REQUEST_AUTHORITY: 3 });
  const EFFECT_ACK = Object.freeze({ NACK: 0, CONTINUE: 1, ISOLATE: 2, BLOCK: 3, DONE: 4 });
  const ACK_NAME = Object.fromEntries(Object.entries(EFFECT_ACK).map(([k, v]) => [v, k]));
  const code = (v, max) => Number.isInteger(v) && v >= 0 && v <= max;
  const record = v => v !== null && typeof v === "object" && !Array.isArray(v);
  function understand(m) {
    const { kind, schema, effect_ack, provenance, d0, obligation } = record(m) ? m : {};
    const seed = provenance?.seed;
    const valid = code(effect_ack, 4) && record(provenance) &&
      provenance.wm === "QIKVRT-WM:v1" && code(seed, 63) && (
        (kind === "EAP" && schema === "qikvrt_eap_v1" && code(d0, 3)) ||
        (kind === "EMP" && schema === "qikvrt_emp_v1" &&
          typeof obligation === "string" && obligation.trim().length > 0)
      );
    return { kind, effect_ack, effect_ack_name: valid ? ACK_NAME[effect_ack] : undefined, seed, valid };
  }
  function checked(message) {
    if (!understand(message).valid) throw new TypeError("Invalid " + message.kind + " fields");
    return message;
  }
  function speakEAP({ effect_ack, d0, seed }) {
    return checked({ schema: "qikvrt_eap_v1", kind: "EAP", effect_ack, d0,
      provenance: { wm: "QIKVRT-WM:v1", seed } });
  }
  function speakEMP({ obligation, effect_ack, seed }) {
    return checked({ schema: "qikvrt_emp_v1", kind: "EMP", obligation, effect_ack,
      provenance: { wm: "QIKVRT-WM:v1", seed } });
  }
  return Object.freeze({ D0, EFFECT_ACK, speakEAP, speakEMP, understand });
})();
if (typeof module !== "undefined") module.exports = EAPEMP;
