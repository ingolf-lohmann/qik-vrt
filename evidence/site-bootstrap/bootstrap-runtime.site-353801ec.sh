#!/bin/sh
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
# F102 prerequisites and separate opt-in S1 readback.
# No package changes, downloads, service starts or host admission.
set -eu
PROFILE=
RECOVERY=0
CHECK_ONLY=0
JSON_OUTPUT=0
OVERALL=0
usage() {
    echo 'Recovery: sh tools/bootstrap-runtime.sh --recovery-readback --profile self-host-systemd --adapter none --json'
    echo 'Usage: sh tools/bootstrap-runtime.sh --check-only --profile self-host|self-host-firefox|self-host-systemd [--adapter none] [--json]'
}
while [ "$#" -gt 0 ]; do
    case "$1" in
        --check-only) CHECK_ONLY=1 ;;
        --recovery-readback) RECOVERY=1 ;;
        --json) JSON_OUTPUT=1 ;;
        --profile)
            [ "$#" -ge 2 ] && [ -z "$PROFILE" ] || { usage >&2; exit 2; }
            PROFILE=$2
            shift ;;
        --adapter)
            [ "$#" -ge 2 ] && [ "$2" = none ] || { usage >&2; exit 2; }
            shift ;;
        --help|-h) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
    shift
done
case "$PROFILE" in
    self-host|self-host-firefox|self-host-systemd) ;;
    *) usage >&2; exit 2 ;;
esac
if [ "$RECOVERY" = 1 ] && { [ "$CHECK_ONLY" = 1 ] || [ "$PROFILE" != self-host-systemd ] || [ "$JSON_OUTPUT" != 1 ]; }; then
    usage >&2
    exit 2
fi
ADAPTER=none
# Keep diagnostics off the JSON stream. Profile names have passed the allowlist.
if [ "$JSON_OUTPUT" = 1 ]; then
    exec 3>&1 1>&2
fi

mark_continue() {
    printf '%s\n' "CONTINUE: $*" >&2
    OVERALL=20
}

python_is_312() {
    "$1" -I -B -c 'import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)' >/dev/null 2>&1
}

find_python_312() {
    for command_name in python3.12 python3 python; do
        if command -v "$command_name" >/dev/null 2>&1; then
            candidate=$(command -v "$command_name")
            if python_is_312 "$candidate"; then
                printf '%s\n' "$candidate"
                return 0
            fi
        fi
    done
    return 1
}

node_24_is_available() {
    command -v node >/dev/null 2>&1 || return 1
    node_version=$(node --version 2>/dev/null) || return 1
    case "$node_version" in v24.*) return 0 ;; *) return 1 ;; esac
}

if ! node_24_is_available; then
    mark_continue "self-host: operator-provisioned Node 24.x is absent"
else
    printf '%s\n' "PASS: self-host Node 24.x ($(node --version)); adapter=$ADAPTER"
fi
node_python=$(find_python_312 || true)
if [ -z "$node_python" ]; then
    mark_continue "self-host: operator-provisioned Python 3.12.x is absent"
else
    printf '%s\n' "PASS: self-host Python 3.12.x; exact executable identities are frozen by the package builder"
fi
if [ "$PROFILE" = self-host-firefox ]; then
    [ "$(uname -s)" = Linux ] || mark_continue "self-host-firefox: Linux is required"
    for browser_tool in firefox-esr Xvfb x11vnc websockify xdpyinfo xwininfo; do
        command -v "$browser_tool" >/dev/null 2>&1 || mark_continue "self-host-firefox: operator-provisioned $browser_tool is absent"
    done
    test -s /usr/share/novnc/vnc.html && test -s /usr/share/novnc/core/rfb.js || mark_continue "self-host-firefox: complete noVNC source is absent"
fi

# The installed client and the running manager may have different versions.
systemd_supported() {
    case "$1" in ''|*[!0-9]*) return 1 ;; esac
    [ "$1" -ge 252 ]
}
check_systemd() {
    if [ "$(uname -s)" != Linux ]; then
        mark_continue 'self-host-systemd: Linux required'
        return
    fi
    if [ ! -x /usr/bin/systemctl ] || [ ! -x /usr/bin/systemd-analyze ]; then
        mark_continue 'self-host-systemd: systemctl and systemd-analyze required'
        return
    fi
    client=$(/usr/bin/systemctl --version | awk 'NR==1 && $1=="systemd" {print $2}')
    if ! systemd_supported "$client"; then
        mark_continue 'self-host-systemd: systemctl >= 252 required'
        return
    fi
    if [ "$(cat /proc/1/comm 2>/dev/null || true)" != systemd ]; then
        mark_continue 'self-host-systemd: ACTIVE_HOST_SYSTEMD_REQUIRED (PID 1)'
        return
    fi
    # Query the local system manager only. Never infer readiness from env or CLI version.
    if ! version=$(/usr/bin/timeout 5 /usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C /usr/bin/systemctl --system --no-pager show --property=Version --value 2>/dev/null); then
        mark_continue 'self-host-systemd: local manager unavailable'
        return
    fi
    manager=$(printf '%s\n' "$version" | sed -n '1s/^\([0-9][0-9]*\)\([. +~-].*\)\{0,1\}$/\1/p')
    if ! systemd_supported "$manager"; then
        mark_continue 'self-host-systemd: running systemd >= 252 required'
        return
    fi
    printf 'PASS: self-host-systemd manager=%s client=%s (prerequisites only)\n' "$manager" "$client"
}
if [ "$PROFILE" = self-host-systemd ]; then
    check_systemd
fi
# This separate mode reads the protected S1 bindings locally. It is never
# selected by --check-only or by web requests. One SSH read at most.
if [ "$RECOVERY" = 1 ]; then
    if [ -z "$node_python" ]; then
        printf '%s\n' '{"schema":"qikvrt_s1_recovery_readback_v1","profile":"self-host-systemd","package":"HOLD_PYTHON_REQUIRED","ssh":{"state":"NOT_ATTEMPTED"},"systemd":{"state":"NOT_ATTEMPTED"},"independent_client":"NOT_ATTEMPTED","automatic_retry":false,"writer_admitted":false,"execution_verified":false,"restart_verified":false,"effect_ack_done":false,"exit_code":20,"state":"HOLD"}' >&3
        exit 20
    fi
    exec "$node_python" -I -B -S - "$OVERALL" >&3 <<'PY'
import hashlib, json, os, re, subprocess, sys
from pathlib import Path

PIN = "94b1638eed78141fcf67dbb34972adf587db3991855bcecf7e107cdd799af553"
env = os.environ
result = dict(schema="qikvrt_s1_recovery_readback_v1", profile="self-host-systemd",
              package="HOLD_PACKAGE_REQUIRED", ssh={"state": "NOT_ATTEMPTED"},
              systemd={"state": "HOLD_MANAGER_PREREQUISITES" if int(sys.argv[1]) else "HOLD_ADMISSION_REQUIRED"},
              independent_client="NOT_ATTEMPTED", automatic_retry=False, writer_admitted=False, execution_verified=False,
              restart_verified=False, effect_ack_done=False)

def require(condition):
    if not condition:
        raise ValueError()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def verified_package(root):
    # Check every byte against the independent release pin before importing
    # anything from the distribution, including the verifier itself.
    require(root.is_absolute() and root.resolve(strict=True) == root)
    raw = (root / "MANIFEST.json").read_bytes()
    require(sha(raw) == PIN)
    files = json.loads(raw)["files"]
    require({p.relative_to(root).as_posix() for p in root.rglob("*")
             if p.is_file() or p.is_symlink()} == set(files) | {"MANIFEST.json"})
    for name, spec in files.items():
        p = root / name
        require(p.is_file() and p.stat().st_size == spec["bytes"] and sha(p.read_bytes()) == spec["sha256"])
    sys.path.insert(0, str(root))
    from tools import qikvrt_self_host as host
    host.verify(root, PIN)
    return host, files["tools/qikvrt_self_host.py"]["sha256"]

def read_ssh():
    from types import SimpleNamespace
    from tools import qikvrt_self_host_provider as provider
    path = env.get("QIKVRT_STATIC_BINDING_FILE")
    pin = env.get("QIKVRT_STATIC_BINDING_SHA256")
    require(bool(path) == bool(pin))
    if path:
        require(re.fullmatch("[0-9a-f]{64}", pin) and pin != "0"*64)
    args = SimpleNamespace(production_binding=Path(path) if path else None, binding_sha256=pin)
    # No DNS credentials. The original implementation owns the shared
    # admission journal, host key check and read-only index.html command.
    reply = provider.recovery_readback(args, environment={})
    require(reply["schema"] == "qikvrt-ionos-recovery-readback/v1" and
            reply["write_authorized"] is False and reply["effect_ack_done"] is False)
    data = reply["ssh"]
    state = data["state"]
    if state in ("HOLD_EXISTING_SSH_BINDING_REQUIRED", "HOLD_SHARED_AUTH_CIRCUIT", "HOLD_SSH_READBACK_UNVERIFIED"):
        return {"state": state}
    require(state == "VERIFIED" and path and data["binding_sha256"] == pin)
    size, digest = data["bytes"], data["file_sha256"]
    require(type(size) is int and 0 <= size <= 32768)
    if digest is None and size == 0:
        return {"state": "SSH_INDEX_ABSENT"}
    require(re.fullmatch("[a-f0-9]{64}", digest))
    return {"state": "SSH_FILE_READ_BACK", "file_sha256": digest, "bytes": size}

def unit_snapshot(plan):
    fields = ("MainPID", "InvocationID", "NRestarts", "ExecMainStatus", "ActiveState",
              "UnitFileState", "SubState", "FragmentPath", "DropInPaths", "NeedDaemonReload", "Id")
    unit = plan["unit_name"]
    raw = subprocess.check_output(["/usr/bin/systemctl", "--system", "--no-pager", "--all", "show",
        "--property=" + ",".join(fields), "--", unit], stderr=subprocess.DEVNULL,
        env={"PATH":"/usr/bin:/bin","LC_ALL":"C"}, timeout=5, text=True)
    data = dict(line.split("=", 1) for line in raw.splitlines())
    require(set(data) == set(fields) and data["Id"] == unit and data["NeedDaemonReload"] == "no"
            and not data["DropInPaths"] and data["UnitFileState"] == "enabled")
    fragment = Path(data["FragmentPath"])
    require(fragment.is_absolute() and fragment.name == unit and fragment.is_file()
            and sha(fragment.read_bytes()) == plan["unit_sha256"])
    require(data["ActiveState"] == "active" and data["SubState"] == "running"
            and re.fullmatch("[1-9][0-9]*", data["MainPID"])
            and re.fullmatch("[a-f0-9]{32}", data["InvocationID"]) and data["InvocationID"] != "0"*32
            and re.fullmatch("[0-9]+", data["NRestarts"]) and data["ExecMainStatus"] == "0")
    proc = Path("/proc") / data["MainPID"]
    require((proc / "cmdline").read_bytes() == b"".join(os.fsencode(arg)+b"\0" for arg in plan["run_argv"]))
    require(sha((proc / "exe").read_bytes()) == sha(Path(plan["run_argv"][0]).read_bytes()))
    return {k:data[k] for k in fields[:6]}

def read_unit(root, host, tool_pin):
    config = Path(env["QIKVRT_S1_CONFIG_PATH"])
    admission = Path(env["QIKVRT_S1_ADMISSION_PATH"])
    admission_pin = env["QIKVRT_S1_ADMISSION_SHA256"]
    plan = host.supervisor_plan(root, PIN, config, admission, admission_pin, tool_pin)
    require(plan["local_identity_and_mount_match"] is True)
    require(plan["readback_argv"][4] == "https://raumzeitterminal.de")
    first = unit_snapshot(plan)
    cfg = config.read_bytes()
    require(sha(cfg) == plan["config_sha256"])
    file = Path(json.loads(cfg)["state_dir"]) / "binding.json"
    host.private_path(file)
    raw = file.read_bytes()
    require(json.loads(raw) == {"schema":"qikvrt-self-host-volume/v1", **{k:plan[k]
        for k in ("node_id","manifest_sha256","config_sha256","source_head","source_tree")}})
    require(first == unit_snapshot(plan) and file.read_bytes() == raw
            and sha(admission.read_bytes()) == admission_pin and config.read_bytes() == cfg)
    observed = dict(state="EXISTING_UNIT_OBSERVED", **first, volume_binding_sha256=sha(raw),
                manifest_sha256=PIN, config_sha256=plan["config_sha256"], unit_sha256=plan["unit_sha256"])

    result["systemd"] = observed
    # Use the sealed monitor with the exact admitted origin. No caller-supplied
    # URL, public credentials or service start. Check for a concurrent restart.
    result["independent_client"] = "HOLD_PUBLIC_READBACK"
    try:
        reply = json.loads(subprocess.check_output(plan["readback_argv"], timeout=90,
            env={"PATH":env["PATH"], "LANG":"C.UTF-8"}, stderr=subprocess.DEVNULL))
        require(reply["schema"] == "qikvrt-monitor-independent-client-readback/v1"
                and reply["state"] == "CLIENT_BYTE_READBACK_VERIFIED"
                and reply["public_url"] == "https://raumzeitterminal.de"
                and reply["source_head"] == plan["source_head"] and reply["source_tree"] == plan["source_tree"]
                and reply["effect_ack_done"] is False)
    except Exception:
        return
    result["systemd"] = {"state":"HOLD_UNIT_CHANGED_DURING_READBACK"}
    require(unit_snapshot(plan) == first and file.read_bytes() == raw and config.read_bytes() == cfg
            and sha(admission.read_bytes()) == admission_pin)
    result["systemd"] = observed
    result["independent_client"] = "CLIENT_BYTE_READBACK_VERIFIED"

def main():
    if not env.get("QIKVRT_S1_PACKAGE_PATH"):
        return
    root = Path(env["QIKVRT_S1_PACKAGE_PATH"])
    result["package"] = "HOLD_PACKAGE_OR_RUNTIME_MISMATCH"
    host, tool_pin = verified_package(root)
    result["package"] = "EXACT_PACKAGE_RUNTIME_VERIFIED"
    try:
        result["ssh"] = read_ssh()
    except Exception:
        result["ssh"] = {"state":"HOLD_SSH_READBACK_UNVERIFIED"}
    if not int(sys.argv[1]) and all(env.get(k) for k in
            ("QIKVRT_S1_CONFIG_PATH","QIKVRT_S1_ADMISSION_PATH","QIKVRT_S1_ADMISSION_SHA256")):
        result["systemd"] = {"state":"HOLD_ORIGINAL_UNIT_UNVERIFIED"}
        read_unit(root, host, tool_pin)

try:
    main()
except Exception:
    pass  # Only the allowlisted phase may escape. No private diagnostic text.
ok = (result["ssh"]["state"] == "SSH_FILE_READ_BACK" and result["systemd"]["state"] == "EXISTING_UNIT_OBSERVED"
      and result["independent_client"] == "CLIENT_BYTE_READBACK_VERIFIED")
result.update(exit_code=0 if ok else 20, state="OBSERVATIONS_COMPLETE" if ok else "HOLD")
print(json.dumps(result, sort_keys=True))
sys.exit(result["exit_code"])
PY
fi
if [ "$JSON_OUTPUT" = 1 ]; then
    next=null
    state=CONTINUE
    if [ "$OVERALL" = 0 ]; then
        state=PREREQUISITES_ONLY
        next='"verify"'
    fi
    printf '{"schema":"qikvrt_bootstrap_check_v1","profile":"%s","adapter":"none","exit_code":%s,"state":"%s","next_operation":%s,"execution_verified":false,"effect_ack_done":false}\n' \
        "$PROFILE" "$OVERALL" "$state" "$next" >&3
fi
exit "$OVERALL"
