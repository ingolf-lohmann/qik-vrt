#!/bin/sh
# Re-runs the kernel checks of README.md in a fresh scratch directory; tracked sources stay unchanged.
# Usage: sh verify.sh <mathlib4 checkout at v4.19.0 with its cache>   (lean and lake 4.19.0 on PATH)
set -eu
here=$(cd "$(dirname "$0")" && pwd); root=$(cd "$here/../../.." && pwd); mathlib=$(cd "$1" && pwd)
test "$(git -C "$mathlib" rev-parse HEAD)" = c44e0c8ee63ca166450922a373c7409c5d26b00b
case "$(lean --version)" in *"version 4.19.0,"*) ;; *) echo "HOLD: Lean 4.19.0 required"; exit 1;; esac
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cp "$here"/successor/*.lean "$here"/original/AxiomAudit.lean "$here"/original/MetatransistorInvariant.lean "$work"
(cd "$here" && sha256sum -c SOURCES.sha256)
effect=$root/formalization/QIKVRT_Formalization_v2.0
(cd "$effect" && lake build QIKVRTEffectAck.SeedArchitecture)
LEAN_PATH=$(cd "$mathlib" && lake env printenv LEAN_PATH | tr ':' '\n' | sed "s#^\./*#$mathlib/#" | paste -sd: -)
LEAN_PATH=$LEAN_PATH:$effect/.lake/build/lib/lean:$work; export LEAN_PATH
cd "$work"
for module in MetatransistorInvariant MetaTransistorLowerBounds TransfiniteEmergence RecursiveEmergence; do
  lean --root="$work" -E hasSorry -o "$module.olean" "$module.lean" > "$module.log" 2>&1 || { cat "$module.log"; exit 1; }
done
for pair in MetatransistorInvariantAudit:16 AxiomAudit:59 EmergenceAudit:40; do
  lean --root="$work" -E hasSorry "${pair%:*}.lean" > audit.log 2>&1 || { cat audit.log; exit 1; }
  python3 -I - audit.log "${pair#*:}" <<'PY'
import re, sys
text = re.sub(r"\s+", " ", open(sys.argv[1]).read())
found = re.findall(r"'([\w.']+)' (?:does not depend on any axioms|depends on axioms: \[([^\]]*)\])", text)
names = {name for name, _ in found}
used = {axiom.strip() for _, axioms in found for axiom in axioms.split(",") if axiom.strip()}
if len(found) != int(sys.argv[2]) or len(names) != len(found) or not used <= {"propext", "Classical.choice", "Quot.sound"}:
    raise SystemExit(f"HOLD: {len(found)} audits, axioms {sorted(used)}")
print(f"PASS {len(found)} theorems, axioms {sorted(used)}")
PY
done
printf 'import RecursiveEmergence\nexample : RecursiveEmergence.growth 5 = 65535 := by decide\n' > False.lean
if lean --root="$work" -E hasSorry False.lean > /dev/null 2>&1; then echo "HOLD: false control accepted"; exit 1; fi
echo "PASS false control rejected"
