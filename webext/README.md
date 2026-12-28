<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0  Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT Verifier 1.0.1

This offline MV3 extension runs the local 6-bit witness, compares its result with
the v1 reference, and round-trips one EAP message and one EMP message locally.
The reference for `Goldkelch/qik-vrt` is 18 (binary `010010`). This short public
value alone cannot authenticate an author, a message or an arbitrary artifact.
No mesh endpoint, account, site permission or external script is used.

## Load a local build

Unzip the package into its own folder. In Firefox open `about:debugging`,
select This Firefox and Load Temporary Add-on, and select `manifest.json`.
Open the extension action. The temporary installation lasts for the session.
For a separate Chromium-family check, load the unpacked folder in developer mode.
The manifest explicitly permits local WebAssembly in extension pages. The WASM
resource is kept private to the extension.

## Rebuild

Run this in `webext` with Ubuntu clang and LLD 18.1.3 (1ubuntu1).

```sh
clang-18 --target=wasm32 -nostdlib -Wl,--no-entry -Wl,--export-all -O2 qikvrt_wasm_witness.c -o qikvrt_witness.wasm
sha256sum qikvrt_witness.wasm
```

The expected SHA-256 is `ffdc408b2b9a5e22cd24887a2575dc917d505b54c6c4b1d332ceb9702868c646`.
The full-system verifier compiles this same C file for MC68000. The pre-existing
native Linux witness in `src/cloud_transputer/m68k_watermark_witness.c` is a
separate implementation of the same convention.

## Tests in the source checkout

```sh
node --test tests/qikvrt_webext.test.cjs
python3 -B tools/qikvrt_verify.py megast-full --tos /path/to/etos192de.img --outdir ../st-run
python3 -B tools/qikvrt_verify.py megast-full --tos /path/to/etos192de.img --outdir ../st-control --control
```

Use new output directories. The control builds an isolated copy with one byte of
the input changed. It should produce 22 (`010110`) and `matches_reference=false`.
The control command succeeds when it reproduces the changed vector correctly.
