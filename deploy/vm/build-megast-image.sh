#!/bin/sh
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
#
# Build a bootable machine image of the virtual Mega ST (Issue #765, Owner 27.12.2026):
# Ubuntu 24.04 minimal + the Universal Transputer (src/qikvrt_temdd_event_ledger.py, SQLite) at an
# exact repository HEAD/TREE, started by systemd at every boot. Outputs raw, VDI, VMDK and an OVA for
# Oracle VirtualBox, with SHA-256 sums, an SBOM and a manifest. Needs root, mmdebstrap, qemu-utils,
# extlinux. Usage: build-megast-image.sh <repository-checkout> <output-dir>
set -eu
REPO=$(cd "$1" && pwd); OUT=$2; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
HEAD=$(git -C "$REPO" rev-parse HEAD); TREE=$(git -C "$REPO" rev-parse 'HEAD^{tree}')
NAME=qikvrt-megast-${HEAD%"${HEAD#????????????}"}
WORK=$(mktemp -d); ROOTFS=$WORK/rootfs; RAW=$OUT/$NAME.raw
trap 'umount -R "$WORK/mnt" 2>/dev/null || true; [ -n "${LOOP:-}" ] && losetup -d "$LOOP" 2>/dev/null || true' EXIT

mmdebstrap --variant=minbase --components=main,universe \
  --include=linux-image-virtual,systemd-sysv,systemd-resolved,udev,python3,git,ca-certificates,curl,iproute2,kmod,extlinux,initramfs-tools,sqlite3 \
  --customize-hook='echo qikvrt-megast > "$1/etc/hostname"' \
  noble "$ROOTFS" http://archive.ubuntu.com/ubuntu

# The repository at the exact commit, with its git identity (the Transputer binds HEAD/TREE).
git init -q "$ROOTFS/opt/qikvrt"
git -C "$ROOTFS/opt/qikvrt" fetch -q --depth 1 "file://$REPO" "$HEAD"
git -C "$ROOTFS/opt/qikvrt" -c advice.detachedHead=false checkout -q FETCH_HEAD
[ "$(git -C "$ROOTFS/opt/qikvrt" rev-parse 'HEAD^{tree}')" = "$TREE" ]

install -d -m 0755 "$ROOTFS/etc/systemd/network" "$ROOTFS/var/lib/qikvrt" "$ROOTFS/etc/qikvrt"
printf '[Match]\nName=en* eth*\n[Network]\nDHCP=yes\n' > "$ROOTFS/etc/systemd/network/20-dhcp.network"
printf 'QIKVRT_REPOSITORY=ingolf-lohmann/qik-vrt\nQIKVRT_PR=765\nQIKVRT_PORT=8765\n' > "$ROOTFS/etc/qikvrt/megast.env"
cat > "$ROOTFS/etc/systemd/system/qikvrt-transputer.service" <<'UNIT'
[Unit]
Description=QIK-VRT Universal Transputer (virtual Mega ST, SQLite journal)
After=network-online.target
Wants=network-online.target
[Service]
EnvironmentFile=/etc/qikvrt/megast.env
# The writer seal binds the journal to this boot (boot_id, inode): after a reboot the old journal is
# no longer an admitted writer (COPIED_OR_UNADMITTED_LEDGER_WRITER). Each boot therefore owns a new
# journal under boots/<boot_id>; every predecessor stays on disk, read-only, as evidence.
# The Transputer gives git 5 s to prove a clean checkout. After the copy onto the disk every index
# entry is stale, and a first full refresh can take longer on slow or emulated CPUs (QEMU without KVM:
# EXACT_SUBJECT_UNOBSERVABLE_OR_DIRTY, 27.12.2026). Refresh the index first, without a deadline.
ExecStartPre=/usr/bin/git -C /opt/qikvrt update-index -q --refresh
ExecStart=/usr/bin/python3 -B /opt/qikvrt/src/qikvrt_temdd_event_ledger.py serve --host 127.0.0.1 --port ${QIKVRT_PORT} --state-dir /var/lib/qikvrt/boots/%b --root /opt/qikvrt --repository ${QIKVRT_REPOSITORY} --pr ${QIKVRT_PR}
Restart=always
RestartSec=2
[Install]
WantedBy=multi-user.target
UNIT
cat > "$ROOTFS/usr/local/sbin/qikvrt-readiness" <<'SH'
#!/bin/sh
# Readiness and restart proof on the serial console: capability document and the journal identity.
# Widening wait (docs/QIKVRT_WIDENING_WAIT_V1.md): 1, 2, 4, 8, 16, 16 ... s, at most 10 minutes.
d=1; t=0; until curl -fsS -m 2 http://127.0.0.1:8765/.well-known/effect-ack >/dev/null 2>&1; do
  [ $t -ge 600 ] && { echo "QIKVRT_READINESS=FAIL" > /dev/console; exit 1; }
  sleep "$d"; t=$((t+d)); [ $d -lt 16 ] && d=$((d*2)); done
ids=$(curl -sS -m 3 http://127.0.0.1:8765/api/temdd/events | sed -n 's/^id: \([0-9a-f]*\):\([0-9]*\)$/\1 \2/p' | tail -1)
prior=$(for d in /var/lib/qikvrt/boots/*/temdd/events.sqlite3; do b=$(basename "$(dirname "$(dirname "$d")")"); [ "$b" = "$(cat /proc/sys/kernel/random/boot_id)" ] && continue; printf '%s:%s ' "$b" "$(sqlite3 -readonly "$d" 'select count(*) from events' 2>/dev/null || echo unreadable)"; done)
echo "QIKVRT_PRIOR_JOURNALS=${prior:-none}" > /dev/console
echo "QIKVRT_READINESS=PASS head=$(git -C /opt/qikvrt rev-parse HEAD) tree=$(git -C /opt/qikvrt rev-parse 'HEAD^{tree}') last_event=${ids}" > /dev/console
SH
chmod 0755 "$ROOTFS/usr/local/sbin/qikvrt-readiness"
cat > "$ROOTFS/etc/systemd/system/qikvrt-readiness.service" <<'UNIT'
[Unit]
Description=QIK-VRT readiness readback on the console
After=qikvrt-transputer.service
Requires=qikvrt-transputer.service
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/qikvrt-readiness
StandardOutput=journal+console
[Install]
WantedBy=multi-user.target
UNIT
chroot "$ROOTFS" systemctl enable systemd-networkd qikvrt-transputer.service qikvrt-readiness.service >/dev/null
chroot "$ROOTFS" passwd -l root >/dev/null

# Disk: one MBR partition, ext4, extlinux (BIOS boot, VirtualBox default).
truncate -s 4G "$RAW"
printf 'label: dos\n,,L,*\n' | sfdisk -q "$RAW"
# The partition through its own loop device at its byte offset (works without udev partition nodes).
START=$(sfdisk -J "$RAW" | python3 -c 'import json,sys; print(json.load(sys.stdin)["partitiontable"]["partitions"][0]["start"])')
LOOP=$(losetup --find --show --offset $((START*512)) "$RAW")
mkfs.ext4 -q -L qikvrt-root "$LOOP"
mkdir -p "$WORK/mnt"; mount "$LOOP" "$WORK/mnt"
cp -a "$ROOTFS/." "$WORK/mnt/"
UUID=$(blkid -s UUID -o value "$LOOP")
echo "UUID=$UUID / ext4 defaults 0 1" > "$WORK/mnt/etc/fstab"
KVER=$(ls "$WORK/mnt/boot" | sed -n 's/^vmlinuz-//p' | sort -V | tail -1)
install -d "$WORK/mnt/boot/extlinux"
cat > "$WORK/mnt/boot/extlinux/extlinux.conf" <<CFG
DEFAULT qikvrt
TIMEOUT 1
LABEL qikvrt
  LINUX /boot/vmlinuz-$KVER
  INITRD /boot/initrd.img-$KVER
  APPEND root=UUID=$UUID ro console=tty0 console=ttyS0,115200n8
CFG
extlinux --install "$WORK/mnt/boot/extlinux" >/dev/null 2>&1
dd if=/usr/lib/EXTLINUX/mbr.bin of="$RAW" bs=440 count=1 conv=notrunc status=none
chroot "$ROOTFS" dpkg-query -W -f='${Package}\t${Version}\t${Architecture}\n' > "$OUT/$NAME.sbom.tsv"
umount "$WORK/mnt"; losetup -d "$LOOP"; LOOP=

qemu-img convert -O vdi "$RAW" "$OUT/$NAME.vdi"
qemu-img convert -O vmdk -o subformat=streamOptimized "$RAW" "$OUT/$NAME.vmdk"
SIZE=$(stat -c %s "$OUT/$NAME.vmdk")
sed -e "s/@NAME@/$NAME/g" -e "s/@SIZE@/$SIZE/g" "$(dirname "$0")/megast.ovf.in" > "$OUT/$NAME.ovf"
(cd "$OUT" && sha256sum "$NAME.ovf" "$NAME.vmdk" | sed 's/^\([0-9a-f]*\)  \(.*\)$/SHA256(\2)= \1/' > "$NAME.mf" \
  && tar -cf "$NAME.ova" --format=ustar "$NAME.ovf" "$NAME.mf" "$NAME.vmdk")
(cd "$OUT" && sha256sum "$NAME.raw" "$NAME.vdi" "$NAME.ova" "$NAME.sbom.tsv" > "$NAME.sha256")
echo "$OUT/$NAME head=$HEAD tree=$TREE kernel=$KVER"
