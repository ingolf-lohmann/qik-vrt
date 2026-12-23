#!/bin/sh
set -eu
mode="${QIKVRT_SERVICE_MODE:-terminal}"
if [ "$#" -gt 0 ]; then exec "$@"; fi
case "$mode" in
  cloud) exec /usr/local/bin/qikvrt-cloud-terminal ;;
  terminal) exec /usr/local/bin/qikvrt-universal-terminal ;;
  gateway)
    mkdir -p /tmp/nginx-client-body /tmp/nginx-proxy /tmp/nginx-fastcgi /tmp/nginx-uwsgi /tmp/nginx-scgi
    # Compose shares the terminal network namespace, not its filesystem. Bind
    # gateway health to observed terminal endpoints before nginx publishes it;
    # the remaining Mesh roles stay separately bound by the exact-head workflow.
    ready=0
    waited=0 gap=1 # widening wait: doubling gaps, last probe after 60 s
    while :; do
      if curl --max-time 2 -fsS http://127.0.0.1:8771/.well-known/effect-ack >/dev/null 2>&1 \
        && curl --max-time 2 -fsS http://127.0.0.1:6080/vnc.html >/dev/null 2>&1; then
        ready=1
        break
      fi
      [ "$waited" -lt 60 ] || break
      if [ $((waited + gap)) -gt 60 ]; then gap=$((60 - waited)); fi
      sleep "$gap"
      waited=$((waited + gap))
      gap=$((gap * 2))
    done
    [ "$ready" = 1 ] || {
      echo 'BLOCK: Compose gateway terminal endpoints did not become ready' >&2
      exit 1
    }
    cat > /tmp/qikvrt-mesh-health.json.tmp <<'EOF'
{"schema":"qikvrt_compose_mesh_gateway_health_v1","state":"READY","roles":{"terminal":"OBSERVED","gateway":"READY","m68k":"SEPARATELY_REOBSERVED","smtp":"SEPARATELY_REOBSERVED","dns":"SEPARATELY_REOBSERVED","snmp":"SEPARATELY_REOBSERVED"},"effect_ack":"NOT_IMPLIED"}
EOF
    mv /tmp/qikvrt-mesh-health.json.tmp /tmp/qikvrt-mesh-health.json
    exec nginx -c /opt/qikvrt/deploy/universal-terminal/nginx.conf -g 'daemon off;'
    ;;
  smtpd)
    mkdir -p "${QIKVRT_SMTP_SPOOL:-/var/lib/qikvrt/smtp}"
    exec /usr/local/bin/qikvrt-smtpd --host 0.0.0.0 --port "${QIKVRT_SMTP_PORT:-2525}" --spool "${QIKVRT_SMTP_SPOOL:-/var/lib/qikvrt/smtp}"
    ;;
  snmpd)
    mkdir -p /tmp/qikvrt-snmp
    export SNMP_PERSISTENT_DIR=/tmp/qikvrt-snmp
    exec /usr/sbin/snmpd -f -Lo -C -c /opt/qikvrt/deploy/universal-terminal/snmpd.conf
    ;;
  dnsd)
    exec /usr/sbin/named -g -c /opt/qikvrt/deploy/universal-terminal/named.conf -p "${QIKVRT_DNS_PORT:-5353}"
    ;;
  sshd)
    SSH_STATE="${QIKVRT_SSH_STATE_DIR:-/var/lib/qikvrt/ssh}"
    mkdir -p "$SSH_STATE" /run/sshd
    if [ ! -f "$SSH_STATE/ssh_host_ed25519_key" ]; then ssh-keygen -q -t ed25519 -N '' -f "$SSH_STATE/ssh_host_ed25519_key"; fi
    if [ -n "${QIKVRT_SSH_AUTHORIZED_KEYS:-}" ]; then
      umask 077; printf '%s\n' "$QIKVRT_SSH_AUTHORIZED_KEYS" > "$SSH_STATE/authorized_keys"
    elif [ ! -f "$SSH_STATE/authorized_keys" ]; then
      : > "$SSH_STATE/authorized_keys"; chmod 600 "$SSH_STATE/authorized_keys"
    fi
    exec /usr/sbin/sshd -D -e -f /opt/qikvrt/deploy/universal-terminal/sshd_config
    ;;
  sqld)
    DB_PASSWORD="${QIKVRT_DB_PASSWORD:-}"
    [ -n "$DB_PASSWORD" ] || { echo 'QIKVRT_DB_PASSWORD is required for sqld' >&2; exit 64; }
    PG_MAJOR="$(ls -1 /usr/lib/postgresql | sort -V | tail -1)"
    PG_BIN="/usr/lib/postgresql/${PG_MAJOR}/bin"
    PGDATA="${QIKVRT_PGDATA:-/var/lib/qikvrt/postgres}"
    mkdir -p "$PGDATA"; chown -R postgres:postgres "$PGDATA"; install -d -m 700 -o postgres -g postgres /run/postgresql
    cleanup_sql() { rm -f /run/qikvrt-db.pass; runuser -u postgres -- "$PG_BIN/pg_ctl" -D "$PGDATA" -m fast -w -t 30 stop >/dev/null 2>&1 || true; }
    trap cleanup_sql EXIT; trap 'exit 143' TERM; trap 'exit 130' INT
    if [ ! -s "$PGDATA/PG_VERSION" ]; then
      umask 077; printf '%s\n' "$DB_PASSWORD" > /run/qikvrt-db.pass; chown postgres:postgres /run/qikvrt-db.pass
      runuser -u postgres -- "$PG_BIN/initdb" -D "$PGDATA" --username=qikvrt --pwfile=/run/qikvrt-db.pass --auth-local=scram-sha-256 --auth-host=scram-sha-256 --encoding=UTF8
      rm -f /run/qikvrt-db.pass
      { printf "%s\n" "listen_addresses='0.0.0.0'"; printf "%s\n" "port=5432"; printf "%s\n" "password_encryption='scram-sha-256'"; } >> "$PGDATA/postgresql.conf"
      printf '%s\n' 'host all all 0.0.0.0/0 scram-sha-256' >> "$PGDATA/pg_hba.conf"
    fi
    export PGPASSWORD="$DB_PASSWORD"
    runuser -u postgres -- "$PG_BIN/pg_ctl" -D "$PGDATA" -o "-c listen_addresses='' -c unix_socket_directories=/run/postgresql" -l "$PGDATA/bootstrap.log" -w -t 30 start
    exists="$(runuser -u postgres -- "$PG_BIN/psql" -X -w -h /run/postgresql -U qikvrt -d postgres -At -v ON_ERROR_STOP=1 -c "SELECT 1 FROM pg_database WHERE datname = 'qikvrt'")"
    [ "$exists" = 1 ] || runuser -u postgres -- "$PG_BIN/createdb" -w -h /run/postgresql -U qikvrt qikvrt
    runuser -u postgres -- "$PG_BIN/pg_ctl" -D "$PGDATA" -m fast -w -t 30 stop
    unset PGPASSWORD DB_PASSWORD; trap - EXIT INT TERM
    exec runuser -u postgres -- "$PG_BIN/postgres" -D "$PGDATA" -c unix_socket_directories=/run/postgresql
    ;;
  mirror) exec /usr/local/bin/qikvrt-mirror-bootstrap ;;
  m68k)
    qemu-m68k /usr/local/bin/qikvrt-m68k-selftest
    if [ -x /var/lib/qikvrt/personal-posix/build-qikvrt-m68k.sh ]; then
      export CC=m68k-linux-gnu-gcc CFLAGS='-m68000 -std=c90 -pedantic -Wall -Wextra -Werror -static' QIKVRT_M68K_RUNNER=qemu-m68k
      exec /var/lib/qikvrt/personal-posix/build-qikvrt-m68k.sh
    fi
    if [ "${QIKVRT_REQUIRE_PERSONAL_POSIX:-0}" = 1 ]; then
      echo 'PERSONAL_POSIX_UNBOUND' >&2; exit 78
    fi
    exec sh -c 'while :; do sleep 3600; done'
    ;;
  *) echo "unknown QIKVRT_SERVICE_MODE: $mode" >&2; exit 64 ;;
esac
