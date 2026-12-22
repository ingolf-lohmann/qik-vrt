#!/usr/bin/env bash
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
set -euo pipefail
cd "$(dirname "$0")"
export SOURCE_DATE_EPOCH=1797850800
N=QIK-VRT_Planck_Kausale_Information_DE_2026-12-21
for _ in 1 2 3; do xelatex -interaction=nonstopmode -halt-on-error "$N.tex" >/dev/null; done
grep -E 'undefined|Overfull|Missing character' "$N.log" || true
rm -f "$N".{aux,log,out,toc}
