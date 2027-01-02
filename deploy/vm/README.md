<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
<!-- Copyright 2026 Ingolf Lohmann. -->
# Virtueller Mega ST als Maschinenimage

`build-megast-image.sh <checkout> <ausgabe>` erzeugt aus einem sauberen Checkout ein bootfähiges Image
(Ubuntu 24.04 minimal, BIOS/extlinux) mit dem Universalen Transputer am exakten HEAD/TREE: `raw`, `vdi`,
`vmdk` und eine `ova` für Oracle VirtualBox, dazu SHA-256, SBOM und das OVA-Manifest. Braucht root,
`mmdebstrap`, `qemu-utils`, `extlinux`.

Im Gast startet `qikvrt-transputer.service` bei jedem Boot auf `127.0.0.1:8765`. Jeder Boot hat sein
eigenes SQLite-Journal unter `/var/lib/qikvrt/boots/<boot_id>`, weil das Writer-Siegel ein Journal an
seinen Boot bindet; frühere Journale bleiben lesbar liegen. `qikvrt-readiness.service` schreibt nach jedem
Boot `QIKVRT_READINESS=PASS head=… tree=…` und die früheren Journale auf die serielle Konsole.

VirtualBox: Datei → Appliance importieren → `.ova`. Kein Passwort (root gesperrt), kein offener Port.
Nachweise und Grenzen: `evidence/vm/megast_image_e59d200b9481.json`.
