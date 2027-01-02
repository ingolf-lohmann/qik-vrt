#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""FX0: the QIK-VRT add-on in the Firefox that is present, against the repository's own terminal bridge.

The procedure of evidence/megast-firefox-addon/2026-12-30/REPRODUCE_REHEARSAL.py as a handler of the core:
the bridge of this checkout on loopback, the add-on of this checkout loaded temporarily (Mozilla's development
path), Prepare and Commit through the add-on's own terminal page, and a readback of the bridge that does not
pass through the browser. Standard library only.

Bounds: loopback bridge with a throwaway state directory, no credential in the children's environment, no
signed distribution (FX1), no sign-in (FX3, FX4), external_effects NONE. DONE means: this add-on source reached
this bridge and the bridge itself shows exactly one accepted local terminal input. It is no general
Effect Acknowledgement and accepts nothing beyond that.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import pathlib
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
import zipfile
from typing import Any

ADDON = "qikvrt-ai-terminal@goldkelch.local"
SOURCE = "browser/firefox/qikvrt-terminal"
# The seven files of the standard XPI, as tools/qikvrt_self_host.py packages them for Mozilla.
FILES = ("manifest.json", "background.js", "content.js", "options.html", "options.js", "terminal.css", "client.html")
BRIDGE = "src/qikvrt_effect_ack_http_terminal.py"
HOST, PORT = "127.0.0.1", 8771          # the only backend the add-on admits (ALLOWED_BACKENDS in background.js)
TEXT = "QIK-VRT FX0: add-on to terminal bridge on loopback, local terminal input only, no external effect"
COMPARED = ("addon", "addon_version", "addon_source_sha256", "prepare", "commit", "events", "event_kind",
            "external_effects")         # what a second machine has to find again; the browser build is not among it


def source_records(root: pathlib.Path) -> dict[str, bytes]:
    return {name: (root / SOURCE / name).read_bytes() for name in FILES}


def source_sha256(records: dict[str, bytes]) -> str:
    listing = {name: hashlib.sha256(raw).hexdigest() for name, raw in sorted(records.items())}
    return hashlib.sha256(json.dumps(listing, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def package(records: dict[str, bytes]) -> bytes:
    """The same deterministic archive layout as the standard packaging; unsigned, for a temporary load only."""
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name in FILES:
            info = zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, records[name])
    return stream.getvalue()


def firefox_binary() -> str | None:
    for candidate in (os.environ.get("QIKVRT_FIREFOX_BINARY"), "/usr/lib/firefox/firefox", shutil.which("firefox"),
                      shutil.which("firefox-esr")):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return probe.getsockname()[1]


def bridge_state(timeout: float = 5.0) -> dict[str, Any]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))     # loopback, never through a proxy
    with opener.open(f"http://{HOST}:{PORT}/terminal/state", timeout=timeout) as reply:
        return json.loads(reply.read())


class Marionette:
    def __init__(self, port: int) -> None:
        self.sock = socket.create_connection((HOST, port), timeout=20)
        self.n = 0
        self.hello = self._read()

    def _read(self) -> Any:
        size = b""
        while not size.endswith(b":"):
            chunk = self.sock.recv(1)
            if not chunk:
                raise RuntimeError("marionette closed")
            size += chunk
        need, data = int(size[:-1]), b""
        while len(data) < need:
            part = self.sock.recv(need - len(data))
            if not part:
                raise RuntimeError("marionette closed")
            data += part
        return json.loads(data)

    def call(self, name: str, **params: Any) -> Any:
        self.n += 1
        body = json.dumps([0, self.n, name, params]).encode()
        self.sock.sendall(str(len(body)).encode() + b":" + body)
        while True:
            reply = self._read()
            if reply[0] == 1 and reply[1] == self.n:
                if reply[2]:
                    raise RuntimeError(f"{name}: {reply[2].get('error')}: {str(reply[2].get('message'))[:200]}")
                return reply[3]

    def script(self, source: str, *args: Any) -> Any:
        return self.call("WebDriver:ExecuteScript", script=source, args=list(args)).get("value")


_PAGE = """const h = document.getElementById("qikvrt-ai-terminal-host");
    const q = s => h && h.querySelector(s);
    return {host: !!h, prepare: !!q("[data-act=prepare]"), commit: !!q("[data-act=commit]"),
            commit_disabled: q("[data-act=commit]") ? q("[data-act=commit]").disabled : null,
            status: q("[data-role=status]") ? q("[data-role=status]").textContent.slice(0, 160) : null};"""


def _until(read: Any, accept: Any, seconds: float, first: float = 0.05) -> Any:
    """Widening wait (docs/QIKVRT_WIDENING_WAIT_V1.md): look at once, then at doubling distances; the last
    look lies on the deadline. What is looked at here stays visible once it is there."""
    start, pause = time.monotonic(), first
    while True:
        value = read()
        left = start + seconds - time.monotonic()
        if accept(value) or left <= 0:
            return value
        time.sleep(min(pause, left))
        pause *= 2


def _family(marker: str) -> set[int]:
    """Every process that carries this run's mark in its environment, read from /proc while they still live.

    A browser is many processes, and some detach from their parent at once (its crash helper does); the mark
    is inherited by all of them, a parent number is not.
    """
    found: set[int] = set()
    try:
        names = os.listdir("/proc")
    except OSError:
        return found
    for name in names:
        if name.isdigit() and int(name) != os.getpid():
            try:
                if marker.encode() in pathlib.Path("/proc", name, "environ").read_bytes():
                    found.add(int(name))
            except OSError:
                continue
    return found


def _stop(started: list[subprocess.Popen[Any]], marker: str) -> None:
    """Nothing of bridge or browser outlives its obligation: the groups, every marked process, and what is
    left of them.

    Inside the machine this handler runs under process 1, which inherits the orphans; they are reaped here
    by their own numbers, so that no other child of the caller is touched.
    """
    family = _family(marker)
    for kill, target in (*((os.killpg, process.pid) for process in started), *((os.kill, member) for member in family)):
        try:
            kill(target, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    for process in started:
        try:
            process.wait(timeout=2)
        except Exception:
            pass
    left = family - {process.pid for process in started}

    def reap() -> set[int]:
        for member in list(left):
            try:
                if os.waitpid(member, os.WNOHANG)[0]:
                    left.discard(member)
            except ChildProcessError:       # not inherited (yet): gone once its own parent has reaped it
                if not os.path.exists(f"/proc/{member}"):
                    left.discard(member)
        return left
    _until(reap, lambda rest: not rest, 2, first=0.02)


def _hold(cause: str, findings: dict[str, Any], **detail: Any) -> dict[str, Any]:
    return {"state": "ATTEMPTED", "cause": cause, "findings": {**findings, **detail}}


def rehearse(root: pathlib.Path) -> dict[str, Any]:
    root = pathlib.Path(root)
    records = source_records(root)
    manifest = json.loads(records["manifest.json"])
    findings: dict[str, Any] = {
        "addon": manifest["browser_specific_settings"]["gecko"]["id"], "addon_version": manifest["version"],
        "addon_source_sha256": source_sha256(records), "load": "TEMPORARY_UNSIGNED_DEVELOPMENT_LOAD",
        "bridge": f"{BRIDGE} on http://{HOST}:{PORT}",
        "scope": "LOOPBACK_ONLY; NO_SIGNED_DISTRIBUTION; NO_SIGN_IN; NO_EXTERNAL_EFFECT; NO_GENERAL_EFFECT_ACK"}
    if findings["addon"] != ADDON:
        return _hold("ADDON_IDENTITY_UNEXPECTED", findings)
    binary = firefox_binary()
    if binary is None:
        return _hold("FIREFOX_NOT_PRESENT", findings)
    started: list[subprocess.Popen[Any]] = []
    with tempfile.TemporaryDirectory(prefix="qikvrt-fx0-") as folder:
        work = pathlib.Path(folder)
        # No token of the surrounding job reaches the bridge or the browser.
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(work), "TMPDIR": str(work),
               "MOZ_HEADLESS": "1", "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1", "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8",
               "QIKVRT_FX0_RUN": uuid.uuid4().hex}      # the mark by which everything started here is found again
        try:
            (work / "state").mkdir()
            bridge = subprocess.Popen([sys.executable, "-B", BRIDGE, "serve", "--host", HOST, "--port", str(PORT),
                                       "--state-dir", str(work / "state")], cwd=root, env=env, start_new_session=True,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            started.append(bridge)

            def first_state() -> Any:
                try:
                    return bridge_state(2.0)
                except Exception:
                    return None
            before = _until(first_state, lambda s: s is not None or bridge.poll() is not None, 15)
            if before is None:
                return _hold("BRIDGE_NOT_STARTED", findings, bridge_exit=bridge.poll())
            if before.get("external_effects") != "NONE" or before.get("events") != 0:
                return _hold("BRIDGE_NOT_FRESH_OR_NOT_LOCAL", findings, events=before.get("events"),
                             external_effects=before.get("external_effects"))

            xpi = work / (ADDON + ".xpi")
            xpi.write_bytes(package(records))
            port, host = free_port(), str(uuid.uuid4())
            profile = work / "profile"
            profile.mkdir()
            prefs = {"browser.cache.disk.enable": "false", "browser.shell.checkDefaultBrowser": "false",
                     "datareporting.policy.dataSubmissionEnabled": "false", "toolkit.telemetry.reportingpolicy.firstRun": "false",
                     "browser.startup.homepage": '"about:blank"', "app.update.enabled": "false",
                     "extensions.update.enabled": "false", "dom.ipc.processCount": "1", "marionette.port": str(port),
                     "extensions.webextensions.uuids": json.dumps(json.dumps({ADDON: host}))}
            (profile / "user.js").write_text("".join(f'user_pref("{k}", {v});\n' for k, v in prefs.items()))
            version = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=30, env=env).stdout.strip()
            findings["firefox"] = version.splitlines()[-1][:80] if version else None
            firefox = subprocess.Popen([binary, "--headless", "--no-remote", "--marionette", "--remote-allow-system-access",
                                        "--profile", str(profile), "about:blank"], env=env, start_new_session=True,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            started.append(firefox)

            def connect() -> Any:
                try:
                    return Marionette(port)
                except OSError:
                    return None
            client = _until(connect, lambda c: c is not None or firefox.poll() is not None, 45)
            if client is None:
                return _hold("FIREFOX_NOT_STARTED", findings, firefox_exit=firefox.poll())
            client.call("WebDriver:NewSession", capabilities={"alwaysMatch": {"acceptInsecureCerts": False}})
            installed = client.call("Addon:Install", path=str(xpi), temporary=True)
            if (installed.get("value") if isinstance(installed, dict) else installed) != ADDON:
                return _hold("ADDON_NOT_INSTALLED", findings)
            client.call("WebDriver:Navigate", url=f"moz-extension://{host}/client.html")
            page = _until(lambda: client.script(_PAGE), lambda p: bool(p and p.get("host") and p.get("prepare")), 15)
            if not (page and page.get("host") and page.get("prepare") and page.get("commit")):
                return _hold("ADDON_TERMINAL_PAGE_NOT_PRESENT", findings, page=page)

            # The page first observes the repository on its own; without network that ends in a HOLD of the
            # observation. Prepare is asked for only after that has settled, so the two are never confused.
            _until(lambda: client.script(_PAGE), lambda p: bool(p) and not str(p["status"]).startswith("OBSERVE · reobserving"), 10)
            client.script("""const c = document.getElementById("qv-command"); c.value = arguments[0];
                c.dispatchEvent(new Event("input", {bubbles: true}));
                document.querySelector("#qikvrt-ai-terminal-host [data-act=prepare]").click();""", TEXT)
            prepared = _until(lambda: client.script(_PAGE), lambda p: bool(p) and p["commit_disabled"] is False, 20)
            findings["page_status_after_prepare"] = prepared and prepared.get("status")
            if not prepared or prepared["commit_disabled"] is not False or not str(prepared["status"]).startswith("PREPARED_DONE"):
                return _hold("PREPARE_NOT_REACHED", findings, events=bridge_state().get("events"))
            findings["prepare"] = "PREPARED_DONE"
            if bridge_state().get("events") != 0:      # a preparation is no input yet
                return _hold("PREPARE_ALREADY_CHANGED_THE_BRIDGE", findings)

            client.script("""document.querySelector("#qikvrt-ai-terminal-host [data-act=commit]").click();""")
            # Independent readback: the bridge itself, not the browser and not the add-on's own page. The page
            # passes through "COMMIT" before the input has landed, so the bridge decides when it is there.
            after = _until(bridge_state, lambda s: s.get("events") != 0, 20)
            committed = _until(lambda: client.script(_PAGE),
                               lambda p: bool(p) and not str(p["status"]).startswith(("COMMIT", "PREPARED")), 10)
            findings["page_status_after_commit"] = committed and committed.get("status")
            last = after.get("last_event") or {}
            findings.update(events=after.get("events"), external_effects=after.get("external_effects"),
                            event_kind=last.get("kind"), event_external_effect=last.get("external_effect"),
                            input_sha256=hashlib.sha256(TEXT.encode()).hexdigest())
            accepted = (after.get("events") == 1 and after.get("external_effects") == "NONE"
                        and last.get("kind") == "TERMINAL_INPUT_ACCEPTED" and last.get("external_effect") == "NONE"
                        and last.get("text") == TEXT)
            if not accepted:
                return _hold("COMMIT_NOT_READ_BACK_FROM_THE_BRIDGE", findings)
            findings["commit"] = "TERMINAL_INPUT_ACCEPTED"
            return {"state": "DONE", "cause": "ADDON_LOOPBACK_TERMINAL_INPUT_READ_BACK", "findings": findings}
        finally:
            _stop(started, env["QIKVRT_FX0_RUN"])


def main() -> int:
    result = rehearse(pathlib.Path(__file__).resolve().parents[1])
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["state"] == "DONE" else 1


if __name__ == "__main__":
    sys.exit(main())
