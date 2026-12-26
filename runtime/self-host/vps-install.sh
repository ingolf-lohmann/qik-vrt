#!/bin/sh
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
#
# Serves raumzeitterminal.de from the Owner's own Linux VPS (Owner decision of 25 December 2026).
#
#   sh vps-install.sh            install or repeat; keeps state, replaces the two containers
#   sh vps-install.sh --status   what runs, read only
#   sh vps-install.sh --remove   stop and remove the two containers; state and certificates stay
#
# What it starts, and nothing else: the sealed S1 package (every byte checked against the pin below) and Caddy
# in front of it, which obtains and renews the certificate by itself as soon as DNS points here. Visitors can
# only read: the edge passes GET and HEAD. No remote browser, no database, no Docker API on the network.
# It changes no DNS, stops no foreign service and prints no secret.
set -eu

DOMAIN="${QIKVRT_DOMAIN:-raumzeitterminal.de}"
SOURCE_HEAD=d5c46d38da9dd3a24ba6278eaf040ca7a9005c7e
MANIFEST_COMMIT=b0ed60a98a239018516ce39b98898b3853215ff8
MANIFEST_SHA256=f9ce85ab010ee3c88b1dc81581ac8ed906d09571692f6f43a8e4f8f1d7748785
NODE_IMAGE=node:24-bookworm-slim@sha256:0e0ff40c39bc087845bfb27465a0df4ea419520094bc35842ff83dd8cbe6f9b6
PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:54c85f3c47607a77f32adec749d3c81d1348bf25833671f512b26a9b6d778cb3
EDGE_IMAGE=caddy:2.10-alpine@sha256:4c6e91c6ed0e2fa03efd5b44747b625fec79bc9cd06ac5235a779726618e530d
IMAGE="qikvrt-s1-vps:$(printf %.12s "$MANIFEST_SHA256")"
NODE=qikvrt-s1 EDGE=qikvrt-edge NET=qikvrt-public
HTTP_PORT="${QIKVRT_HTTP_PORT:-80}" HTTPS_PORT="${QIKVRT_HTTPS_PORT:-443}"
EDGE_TLS="${QIKVRT_EDGE_TLS:-}"          # rehearsal only: "tls internal"
RAW=https://raw.githubusercontent.com/ingolf-lohmann/qik-vrt
ARCHIVE=https://codeload.github.com/ingolf-lohmann/qik-vrt/tar.gz

hold() { echo "HOLD: $*" >&2; exit 2; }
step() { echo; echo "== $*"; }

[ "$(id -u)" = 0 ] || hold "Bitte als root ausführen (sudo sh vps-install.sh)."

status() {
    docker ps -a --filter "name=^$NODE\$" --filter "name=^$EDGE\$" --format '{{.Names}}: {{.Status}}'
    docker exec "$NODE" python3 -c "import json,urllib.request as u; r=json.load(u.urlopen('http://127.0.0.1:8080/api/terminal',timeout=5)); print('Terminal:',r['state'],'| Paket',r['manifest_sha256'][:12])" 2>/dev/null || echo "Terminal: antwortet nicht"
}
case "${1:-}" in
    "") ;;
    --status) status; exit 0 ;;
    --remove) docker rm -f "$EDGE" "$NODE" >/dev/null 2>&1 || true; echo "Entfernt. Daten und Zertifikate bleiben erhalten."; exit 0 ;;
    *) hold "Unbekannte Option $1" ;;
esac

step "1/6 Server prüfen"
[ "$(uname -m)" = x86_64 ] || hold "Nur x86_64 wird unterstützt, dieser Server ist $(uname -m)."
[ "$(df -Pk /var | awk 'NR==2 {print $4}')" -gt 3000000 ] || hold "Unter /var sind weniger als 3 GB frei."
own() { docker port "$EDGE" 2>/dev/null | grep -q ":$1\$"; }
listening() { cat /proc/net/tcp /proc/net/tcp6 2>/dev/null | awk -v p=":$(printf %04X "$1")" '$4 == "0A" && substr($2, length($2) - 4) == p {f = 1} END {exit !f}'; }
for port in "$HTTP_PORT" "$HTTPS_PORT"; do
    user=$(ss -Hltnp "sport = :$port" 2>/dev/null | sed -n 's/.*users:(("\([^"]*\)".*/\1/p' | sort -u | tr '\n' ' ')
    if listening "$port" && ! own "$port"; then
        hold "Port $port ist schon belegt${user:+ von: $user}. Es wurde nichts verändert. Bitte diese Zeile weitergeben."
    fi
done
echo "in Ordnung"

step "2/6 Docker"
if ! command -v docker >/dev/null 2>&1 || ! command -v curl >/dev/null 2>&1; then
    command -v apt-get >/dev/null 2>&1 || hold "Docker fehlt und dieser Server ist kein Debian/Ubuntu."
    apt-get update -q >/dev/null
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends docker.io curl ca-certificates iproute2 >/dev/null
fi
docker info >/dev/null 2>&1 || systemctl enable --now docker >/dev/null 2>&1 || true
docker info >/dev/null 2>&1 || hold "Der Docker-Dienst startet nicht (journalctl -u docker)."
docker --version

step "3/6 Paket holen und jede Datei prüfen"
WORK=$(mktemp -d /var/tmp/qikvrt.XXXXXX); trap 'rm -rf "$WORK"' EXIT
mkdir "$WORK/source" "$WORK/context"
curl -fsSL --retry 3 "$ARCHIVE/$SOURCE_HEAD" | tar -xz -C "$WORK/source" --strip-components=1
curl -fsSL --retry 3 "$RAW/$MANIFEST_COMMIT/evidence/s1-successor/MANIFEST.f9ce85ab.json" -o "$WORK/MANIFEST.json"
echo "$MANIFEST_SHA256  $WORK/MANIFEST.json" | sha256sum -c --quiet || hold "Das Manifest stimmt nicht mit der Prüfsumme überein."
docker pull -q "$PYTHON_IMAGE" >/dev/null
docker run --rm --network none -v "$WORK:/w" "$PYTHON_IMAGE" python3 -B -c '
import hashlib, json, pathlib
m = json.loads(pathlib.Path("/w/MANIFEST.json").read_bytes())
for name, entry in m["files"].items():
    data = (pathlib.Path("/w/source") / name).read_bytes()
    assert len(data) == entry["bytes"] and hashlib.sha256(data).hexdigest() == entry["sha256"], name
    out = pathlib.Path("/w/context/package") / name
    out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(data)
    out.chmod(0o755 if entry["mode"] == "100755" else 0o644)
raw = pathlib.Path("/w/context/package/MANIFEST.json"); raw.write_bytes(pathlib.Path("/w/MANIFEST.json").read_bytes()); raw.chmod(0o644)
print(len(m["files"]), "Dateien geprüft, alle gleich")' || hold "Eine Datei weicht vom Manifest ab."

step "4/6 Terminal bauen und starten"
# The native journal admits its writer for one system start only (writer seal: boot and file identity). That guard
# stays: after a restart of the server the old journal is kept unchanged under archive/ and a new one begins.
cat > "$WORK/context/start.py" <<'EOF'
import os, pathlib, sys, time
base = pathlib.Path("/var/lib/qikvrt"); node, mark = base / "node", base / "started-on"
now = pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip() + " %d" % base.stat().st_dev
if node.exists() and (not mark.exists() or mark.read_text() != now):
    kept = base / "archive" / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    kept.parent.mkdir(mode=0o700, exist_ok=True); node.rename(kept)
    print("Neuer Systemstart: früheres Journal aufbewahrt unter", kept, flush=True)
node.mkdir(mode=0o700, exist_ok=True); mark.write_text(now)
os.execv(sys.executable, [sys.executable, "/opt/qikvrt/tools/qikvrt_self_host.py", "run", "--root", "/opt/qikvrt", *sys.argv[1:]])
EOF
cat > "$WORK/context/Dockerfile" <<EOF
FROM $NODE_IMAGE AS node
FROM $PYTHON_IMAGE
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/lib/x86_64-linux-gnu/libstdc++.so.6 /usr/lib/x86_64-linux-gnu/libstdc++.so.6
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
COPY --chown=10001:10001 package /opt/qikvrt
COPY start.py /usr/local/lib/qikvrt-start.py
WORKDIR /opt/qikvrt
USER 10001:10001
RUN python3 -B tools/qikvrt_self_host.py verify --root /opt/qikvrt --manifest-sha256 $MANIFEST_SHA256 >/dev/null
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 CMD ["python3", "-c", "import json,urllib.request; assert json.load(urllib.request.urlopen('http://127.0.0.1:8080/api/terminal',timeout=4))['state']=='NATIVE_TEMDD_READY'"]
ENTRYPOINT ["python3", "-B", "/usr/local/lib/qikvrt-start.py"]
EOF
docker build -q -t "$IMAGE" "$WORK/context" >/dev/null
docker network inspect "$NET" >/dev/null 2>&1 || docker network create "$NET" >/dev/null
for volume in qikvrt-s1-config qikvrt-s1-state qikvrt-edge-data qikvrt-edge-config; do docker volume create "$volume" >/dev/null; done
# The terminal token is created once, inside the volume, and never shown.
docker run --rm --network none --user 0:0 --entrypoint python3 -v qikvrt-s1-config:/conf -v qikvrt-s1-state:/state "$IMAGE" -B -c '
import json, os, pathlib, secrets, sys
m = json.loads(pathlib.Path("/opt/qikvrt/MANIFEST.json").read_bytes()); p = pathlib.Path("/conf")
config = {"schema": "qikvrt-self-host-config/v1", "node_id": "vps:" + sys.argv[1], "adapter": "none",
          "source_head": m["source_head"], "source_tree": m["source_tree"], "source_repository": m["source_repository"],
          "state_dir": "/var/lib/qikvrt/node", "host": "0.0.0.0", "port": 8080, "terminal_port": 8771,
          "terminal_profile": "temdd", "subject_pr": 934, "terminal_token_file": "/run/qikvrt/terminal.token"}
(p / "config.json").write_text(json.dumps(config, sort_keys=True))
token = p / "terminal.token"
token.exists() or token.write_text(secrets.token_hex(32))
for f in p.iterdir(): os.chown(f, 10001, 10001); f.chmod(0o600)
os.chown("/state", 10001, 10001); os.chmod("/state", 0o700)' "$DOMAIN"
docker rm -f "$NODE" >/dev/null 2>&1 || true
docker run -d --name "$NODE" --init --restart unless-stopped --network "$NET" --user 10001:10001 --read-only \
    --cap-drop ALL --security-opt no-new-privileges:true --memory 1g --pids-limit 256 \
    --log-opt max-size=10m --log-opt max-file=3 --tmpfs /tmp:rw,noexec,nosuid,size=256m,mode=1777 \
    -v qikvrt-s1-config:/run/qikvrt:ro -v qikvrt-s1-state:/var/lib/qikvrt \
    "$IMAGE" --config /run/qikvrt/config.json --manifest-sha256 "$MANIFEST_SHA256" >/dev/null
pause=1; waited=0   # widening wait, two minutes at most
until status | grep -q NATIVE_TEMDD_READY; do
    [ "$waited" -lt 120 ] || { docker logs --tail 20 "$NODE" >&2; hold "Das Terminal wurde nicht bereit."; }
    sleep "$pause"; waited=$((waited + pause)); pause=$((pause * 2))
done
status

step "5/6 Öffentlicher Zugang mit HTTPS"
cat > "$WORK/Caddyfile" <<EOF
{
	admin off
}
$DOMAIN, www.$DOMAIN {
	$EDGE_TLS
	encode zstd gzip
	header -Server
	@write {
		not method GET HEAD
		not path /api/mesh-work/executor-dispatch
	}
	respond @write 405
	# P2 (Owner, 26.12.2026 05:27): the one public write; the monitor admits only a signed peer with grant executor:dispatch.
	@dispatch_method {
		path /api/mesh-work/executor-dispatch
		not method POST
	}
	respond @dispatch_method 405
	redir / /AI/ 302
	reverse_proxy $NODE:8080
}
EOF
docker run --rm -i --network none -v qikvrt-edge-config:/config --entrypoint sh "$EDGE_IMAGE" -c 'cat > /config/Caddyfile' < "$WORK/Caddyfile"
docker rm -f "$EDGE" >/dev/null 2>&1 || true
docker run -d --name "$EDGE" --restart unless-stopped --network "$NET" --read-only --cap-drop ALL --cap-add NET_BIND_SERVICE \
    --security-opt no-new-privileges:true --log-opt max-size=10m --log-opt max-file=3 --tmpfs /tmp \
    -p "$HTTP_PORT:80" -p "$HTTPS_PORT:443" -v qikvrt-edge-data:/data -v qikvrt-edge-config:/config \
    "$EDGE_IMAGE" caddy run --config /config/Caddyfile --adapter caddyfile >/dev/null
pause=1; while [ "$pause" -lt 5 ]; do sleep "$pause"; pause=$((pause + 1)); done   # a wrong configuration ends the container
[ "$(docker inspect -f '{{.State.Running}}' "$EDGE")" = true ] || { docker logs --tail 20 "$EDGE" >&2; hold "Der HTTPS-Zugang startet nicht."; }
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "^Status: active"; then ufw allow "$HTTP_PORT/tcp" >/dev/null; ufw allow "$HTTPS_PORT/tcp" >/dev/null; fi
echo "läuft"

step "6/6 DNS"
ipv4=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p')
case "$ipv4" in ""|10.*|192.168.*|172.1[6-9].*|172.2?.*|172.3[01].*) ipv4= ;; esac   # behind NAT: do not guess
current=$(getent ahostsv4 "$DOMAIN" 2>/dev/null | awk '{print $1}' | sort -u | tr '\n' ' ')
echo "Dieser Server:     ${ipv4:-unbekannt}"
echo "$DOMAIN zeigt auf: ${current:-nichts}"
if [ -n "$ipv4" ] && [ "${current% }" = "$ipv4" ]; then echo "FERTIG: DNS stimmt. Das Zertifikat wird jetzt automatisch geholt."
else echo "FERTIG auf dem Server. Noch nötig: bei IONOS die A-Einträge von $DOMAIN und www auf ${ipv4:-die öffentliche Adresse dieses Servers} setzen und die AAAA-Einträge löschen. Das Zertifikat kommt danach von selbst."; fi
