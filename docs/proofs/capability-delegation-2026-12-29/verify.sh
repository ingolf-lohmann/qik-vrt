#!/bin/sh
# Re-checks README.md with the kernel in a scratch directory; tracked sources stay unchanged.
# Usage: sh verify.sh <path to the lean 4.19.0 binary>
set -eu
here=$(cd "$(dirname "$0")" && pwd); lean=$1
case "$("$lean" --version)" in *"version 4.19.0,"*) ;; *) echo "HOLD: Lean 4.19.0 required"; exit 1;; esac
(cd "$here" && sha256sum -c SOURCES.sha256)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
"$lean" -E hasSorry -o "$work/CapabilityDelegation.olean" "$here/CapabilityDelegation.lean"
LEAN_PATH=$work "$lean" -E hasSorry "$here/CapabilityDelegationAxiomAudit.lean" > "$work/audit.log"
python3 -I - "$work/audit.log" <<'PY'
import re, sys
text = re.sub(r"\s+", " ", open(sys.argv[1]).read())
found = re.findall(r"'([\w.']+)' (?:does not depend on any axioms|depends on axioms: \[([^\]]*)\])", text)
used = {a.strip() for _, axioms in found for a in axioms.split(",") if a.strip()}
want = {"CapabilityDelegation." + n for n in ("no_secret_transfer", "delegation_delivers_without_transfer",
                                             "eventually_verified", "unreachable_carrier_never_executes")}
if {name for name, _ in found} != want or len(found) != 4 or not used <= {"propext", "Quot.sound"}:
    raise SystemExit(f"HOLD: audits {sorted(n for n, _ in found)}, axioms {sorted(used)}")
print(f"PASS 4 theorems, axioms {sorted(used)}")
PY
for control in "$here"/negative/*.lean; do
  if LEAN_PATH=$work "$lean" -E hasSorry "$control" > /dev/null 2>&1; then echo "HOLD: false control accepted: $control"; exit 1; fi
done
echo "PASS $(ls "$here"/negative/*.lean | wc -l | tr -d ' ') false controls rejected"
