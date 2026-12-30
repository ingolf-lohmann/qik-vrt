#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Opt-in observation only; never derive trust from the inspected package."""
import hashlib, json, os, re, stat, subprocess, sys
from pathlib import Path

# Independently supplied Authority release binding. No default/site pin,
# no calculation of the expected hash from the candidate MANIFEST.json.
# These inputs must come from the admitted release record; matching the
# inputs alone does not establish writer admission or production acceptance.
PIN = None
env = os.environ
result = {}

def require(condition):
    if not condition:
        raise ValueError()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def verified_package(root, pin, head, tree):
    # Reject symlinks before opening/importing any package file. The supplied
    # pin and exact subject are independent of candidate bytes.
    require(root.is_absolute() and root.resolve(strict=True) == root and root.is_dir())
    require(re.fullmatch(r"[a-f0-9]{64}", pin or "") and pin != "0" * 64)
    require(all(re.fullmatch(r"[a-f0-9]{40}", v or "") and v != "0" * 40 for v in (head, tree)))
    manifest = root / "MANIFEST.json"
    require(not manifest.is_symlink() and manifest.is_file())
    raw = manifest.read_bytes()
    require(sha(raw) == pin)
    value = json.loads(raw)
    require(value.get("schema") == "qikvrt-self-host-package/v1" and value.get("effect_ack_done") is False)
    require(value.get("source_head") == head and value.get("source_tree") == tree)
    files = value["files"]
    require(isinstance(files, dict) and "tools/qikvrt_self_host.py" in files)
    entries = list(root.rglob("*"))
    require(all(not p.is_symlink() and (p.is_file() or p.is_dir()) for p in entries))
    require({p.relative_to(root).as_posix() for p in entries if p.is_file()} == set(files) | {"MANIFEST.json"})
    for name, spec in files.items():
        relative = Path(name)
        require(not relative.is_absolute() and ".." not in relative.parts and relative.as_posix() == name)
        p = root / relative
        require(not p.is_symlink() and p.is_file() and type(spec["bytes"]) is int and spec["bytes"] >= 0)
        require(spec["mode"] in ("100644", "100755") and stat.S_IMODE(p.stat().st_mode) == (0o755 if spec["mode"] == "100755" else 0o644))
        require(p.stat().st_size == spec["bytes"] and sha(p.read_bytes()) == spec["sha256"])
    # Use the original package verifier, only after complete byte checking.
    # It rechecks inventory, runtime executable identity, and package policy.
    sys.path.insert(0, str(root))
    from tools import qikvrt_self_host as host
    require(Path(host.__file__).resolve() == root / "tools/qikvrt_self_host.py")
    host.verify(root, pin)
    return host, files["tools/qikvrt_self_host.py"]["sha256"]

def read_ssh():
    from types import SimpleNamespace
    path = env.get("QIKVRT_STATIC_BINDING_FILE")
    pin = env.get("QIKVRT_STATIC_BINDING_SHA256")
    if not path and not pin:
        return {"state": "HOLD_EXISTING_SSH_BINDING_REQUIRED"}
    from tools import qikvrt_self_host_provider as provider
    if not callable(getattr(provider, "recovery_readback", None)):
        return {"state": "HOLD_PROVIDER_RECOVERY_READBACK_UNAVAILABLE"}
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
    pairs = [line.split("=", 1) for line in raw.splitlines()]
    data = dict(pairs)
    require(len(pairs) == len(data))
    require(set(data) == set(fields) and data["Id"] == unit and data["NeedDaemonReload"] == "no"
            and not data["DropInPaths"] and data["UnitFileState"] == "enabled")
    fragment = Path(data["FragmentPath"])
    require(fragment.is_absolute() and fragment.name == unit and fragment.is_file() and not fragment.is_symlink()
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
    if not all(env.get(k) for k in ("QIKVRT_S1_MANIFEST_SHA256", "QIKVRT_S1_SOURCE_HEAD", "QIKVRT_S1_SOURCE_TREE")):
        result["package"] = "HOLD_INDEPENDENT_RELEASE_BINDING_REQUIRED"
        return
    if not env.get("QIKVRT_S1_PACKAGE_PATH"):
        return
    root = Path(env["QIKVRT_S1_PACKAGE_PATH"])
    result["package"] = "HOLD_PACKAGE_OR_RUNTIME_MISMATCH"
    host, tool_pin = verified_package(root, PIN, env.get("QIKVRT_S1_SOURCE_HEAD"), env.get("QIKVRT_S1_SOURCE_TREE"))
    result["package"] = "EXACT_PACKAGE_RUNTIME_VERIFIED"
    try:
        result["ssh"] = read_ssh()
    except Exception:
        result["ssh"] = {"state":"HOLD_SSH_READBACK_UNVERIFIED"}
    if result["systemd"]["state"] != "HOLD_MANAGER_PREREQUISITES" and all(env.get(k) for k in
            ("QIKVRT_S1_CONFIG_PATH","QIKVRT_S1_ADMISSION_PATH","QIKVRT_S1_ADMISSION_SHA256")):
        result["systemd"] = {"state":"HOLD_ORIGINAL_UNIT_UNVERIFIED"}
        read_unit(root, host, tool_pin)

def run(prerequisites):
    global PIN, result
    PIN = env.get("QIKVRT_S1_MANIFEST_SHA256")
    result = dict(schema="qikvrt_s1_recovery_readback_v1", profile="self-host-systemd",
                  package="HOLD_PACKAGE_REQUIRED", ssh={"state": "NOT_ATTEMPTED"},
                  systemd={"state": "HOLD_MANAGER_PREREQUISITES" if prerequisites else "HOLD_ADMISSION_REQUIRED"},
                  independent_client="NOT_ATTEMPTED", automatic_retry=False, writer_admitted=False,
                  execution_verified=False, restart_verified=False, effect_ack_done=False)
    try:
        main()
    except Exception:
        pass  # Only allowlisted phases escape; never expose private diagnostics.
    ok = (result["ssh"]["state"] == "SSH_FILE_READ_BACK" and result["systemd"]["state"] == "EXISTING_UNIT_OBSERVED"
          and result["independent_client"] == "CLIENT_BYTE_READBACK_VERIFIED")
    result.update(exit_code=0 if ok else 20, state="OBSERVATIONS_COMPLETE" if ok else "HOLD")
    return result

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("0", "20"):
        sys.exit(2)
    reply = run(int(sys.argv[1]))
    print(json.dumps(reply, sort_keys=True))
    sys.exit(reply["exit_code"])
