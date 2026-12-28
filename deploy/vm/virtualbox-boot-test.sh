#!/bin/sh
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
# Import the OVA into Oracle VirtualBox, boot it headless twice, and read the readiness line from the
# guest's serial port. Usage: virtualbox-boot-test.sh <image.ova> <evidence-dir>
set -eu
OVA=$1; OUT=$2; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd); VM=qikvrt-megast-boot-test
VBoxManage --version > "$OUT/virtualbox.version"
VBoxManage import "$OVA" --vsys 0 --vmname "$VM" > "$OUT/import.log" 2>&1
for n in 1 2; do
  VBoxManage modifyvm "$VM" --uart1 0x3F8 4 --uartmode1 file "$OUT/serial-$n.log"
  VBoxManage startvm "$VM" --type headless
  # widening waits (docs/QIKVRT_WIDENING_WAIT_V1.md), bounded
  d=1; t=0; until grep -aq 'QIKVRT_READINESS=' "$OUT/serial-$n.log" 2>/dev/null; do
    [ $t -ge 900 ] && { echo "TIMEOUT boot $n"; break; }; sleep "$d"; t=$((t+d)); [ $d -lt 30 ] && d=$((d*2)); done
  VBoxManage controlvm "$VM" acpipowerbutton || true
  d=1; t=0; until VBoxManage showvminfo "$VM" --machinereadable | grep -q 'VMState="poweroff"'; do
    [ $t -ge 120 ] && { VBoxManage controlvm "$VM" poweroff || true; break; }; sleep "$d"; t=$((t+d)); [ $d -lt 16 ] && d=$((d*2)); done
done
grep -ah 'QIKVRT_' "$OUT"/serial-*.log | sed 's/\x1b\[[0-9;]*m//g' | tee "$OUT/readiness.txt"
[ "$(grep -c '^QIKVRT_READINESS=PASS' "$OUT/readiness.txt")" -eq 2 ]
