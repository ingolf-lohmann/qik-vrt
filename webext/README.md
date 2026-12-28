<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0  Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT Verifier — WebExtension (WASM)

QIK-VRT-conformant add-on: derives the 6-bit provenance watermark seed IN-BROWSER
via a freestanding WASM witness (`qikvrt_witness.wasm`, built from
`qikvrt_wasm_witness.c` -- the same source of truth as the native binaries) and
speaks/understands the EAP/EMP vocabulary (`eapemp.js`).

## Load (unpacked, any Chromium browser / Firefox)
- Chrome/Edge/Brave: chrome://extensions -> Developer mode -> Load unpacked -> this folder.
- Firefox: about:debugging -> This Firefox -> Load Temporary Add-on -> manifest.json.
Open the toolbar popup: it shows the in-browser-derived seed and PASS/FAIL, and an
EAP message it spoke and understood back.

## Rebuild the WASM
`clang --target=wasm32 -nostdlib -Wl,--no-entry -Wl,--export-all -O2 qikvrt_wasm_witness.c -o qikvrt_witness.wasm`

## Honest scope
Verifies provenance in-browser and speaks EAP/EMP. A LIVE Trusted-Mesh connection
needs the mesh endpoint (Universal Terminal), which is a separate, gated service.
Publishing to the browser stores (Chrome Web Store, AMO, Edge) and any ad/payment
model are the owner's distribution/business acts, not performed here.
