#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Rehearsal inside the virtual Mega ST image: the QIK-VRT add-on in the image's own Firefox against the
image's own terminal bridge on loopback. No network, no credential, no external effect. Standard library only.
It loads the add-on temporarily (Mozilla's development path); that is no signed distribution and accepts nothing."""
import json, os, socket, subprocess, sys, time, urllib.request

ROOT = "/opt/qikvrt"
XPI = ROOT + "/runtime/bootstrap-profile/extensions/qikvrt-ai-terminal@goldkelch.local.xpi"
FIREFOX = os.environ.get("QIKVRT_FIREFOX_BINARY", "/usr/lib/firefox/firefox")
ADDON = "qikvrt-ai-terminal@goldkelch.local"
out = {"schema": "qikvrt_megast_firefox_addon_rehearsal_v1", "scope": "TEMPORARY_DEVELOPMENT_LOAD_INSIDE_THE_IMAGE; NO_SIGNED_DISTRIBUTION; NO_EXTERNAL_EFFECT",
       "steps": {}, "effect_ack_done": False}


def step(name, **value):
    out["steps"][name] = value
    print(json.dumps({name: value}, ensure_ascii=False)[:900], file=sys.stderr, flush=True)


def get(path, timeout=10):
    with urllib.request.urlopen("http://127.0.0.1:8771" + path, timeout=timeout) as reply:
        return reply.status, reply.read()


class Marionette:
    def __init__(self, port=2828):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=60)
        self.n = 0
        self.hello = self._read()

    def _read(self):
        size = b""
        while not size.endswith(b":"):
            chunk = self.sock.recv(1)
            if not chunk:
                raise RuntimeError("marionette closed")
            size += chunk
        need, data = int(size[:-1]), b""
        while len(data) < need:
            data += self.sock.recv(need - len(data))
        return json.loads(data)

    def call(self, name, **params):
        self.n += 1
        body = json.dumps([0, self.n, name, params]).encode()
        self.sock.sendall(str(len(body)).encode() + b":" + body)
        while True:
            reply = self._read()
            if reply[0] == 1 and reply[1] == self.n:
                if reply[2]:
                    raise RuntimeError(f"{name}: {reply[2].get('error')}: {str(reply[2].get('message'))[:300]}")
                return reply[3]

    def script(self, source, *args):
        return self.call("WebDriver:ExecuteScript", script=source, args=list(args)).get("value")


def main():
    procs = []
    try:
        os.makedirs("/tmp/state", exist_ok=True); os.makedirs("/tmp/profile", exist_ok=True)
        open("/tmp/profile/user.js", "w").write("\n".join(
            f'user_pref("{k}", {v});' for k, v in {
                "browser.cache.disk.enable": "false", "browser.shell.checkDefaultBrowser": "false", "datareporting.policy.dataSubmissionEnabled": "false",
                "toolkit.telemetry.reportingpolicy.firstRun": "false", "browser.startup.homepage": '"about:blank"', "app.update.enabled": "false",
                "extensions.update.enabled": "false", "dom.ipc.processCount": "1", "browser.tabs.remote.autostart": "true"}.items()) + "\n")
        bridge = subprocess.Popen([sys.executable, "-B", "src/qikvrt_effect_ack_http_terminal.py", "serve", "--host", "127.0.0.1", "--port", "8771",
                                   "--state-dir", "/tmp/state", *sys.argv[1:]], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        procs.append(bridge)
        ok = False
        for _ in range(40):
            time.sleep(0.5)
            if bridge.poll() is not None:
                break
            try:
                status, body = get("/terminal/state"); ok = True; break
            except Exception as e:
                last = repr(e)[:160]
        if not ok:
            step("bridge", started=False, exit=bridge.poll(), output=(bridge.stdout.read() if bridge.poll() is not None else last)[-600:])
            return 1
        before = json.loads(body)
        step("bridge", started=True, http=status, state_keys=sorted(before)[:14])

        version = subprocess.run([FIREFOX, "--version"], capture_output=True, text=True, timeout=60).stdout.strip().splitlines()[-1]
        firefox = subprocess.Popen([FIREFOX, "--headless", "--no-remote", "--marionette", "--remote-allow-system-access", "--profile", "/tmp/profile", "about:blank"],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "MOZ_HEADLESS": "1", "HOME": "/tmp", "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1"})
        procs.append(firefox)
        client = None
        for _ in range(120):
            time.sleep(0.5)
            if firefox.poll() is not None:
                break
            try:
                client = Marionette(); break
            except OSError:
                continue
        if client is None:
            step("firefox", started=False, version=version, exit=firefox.poll(), output=(firefox.stdout.read() if firefox.poll() is not None else "no marionette port")[-700:])
            return 1
        session = client.call("WebDriver:NewSession", capabilities={"alwaysMatch": {"acceptInsecureCerts": False}})
        caps = session.get("capabilities", {})
        step("firefox", started=True, version=version, browser=caps.get("browserName"), browser_version=caps.get("browserVersion"), headless=caps.get("moz:headless"),
             tasks=len(os.listdir("/proc/self/task")) and sum(len(os.listdir(f"/proc/{p}/task")) for p in os.listdir("/proc") if p.isdigit() and os.path.isdir(f"/proc/{p}/task")))

        installed = client.call("Addon:Install", path=XPI, temporary=True)
        client.call("Marionette:SetContext", value="chrome")
        info = client.script("""
            const {AddonManager} = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
            const [id, done] = [arguments[0], arguments[arguments.length - 1]];
            return AddonManager.getAddonByID(id).then(a => {
              const policy = WebExtensionPolicy.getByID(id);
              return {id: a && a.id, version: a && a.version, active: a && a.isActive, temporary: a && a.temporarilyInstalled,
                      signed_state: a && a.signedState, host: policy && policy.mozExtensionHostname,
                      background: !!(policy && policy.extension && policy.extension.backgroundContext !== undefined)};
            });""", ADDON)
        client.call("Marionette:SetContext", value="content")
        step("addon", install_result=installed.get("value") if isinstance(installed, dict) else installed, **(info or {}))
        if not (info and info.get("active") and info.get("host")):
            return 1

        client.call("WebDriver:Navigate", url=f"moz-extension://{info['host']}/client.html")
        time.sleep(2)
        ui = client.script("""
            const host = document.getElementById("qikvrt-ai-terminal-host");
            const q = s => host && host.querySelector(s);
            return {title: document.title, host: !!host, command: !!document.getElementById("qv-command"), prepare: !!q("[data-act=prepare]"),
                    commit: !!q("[data-act=commit]"), commit_disabled: q("[data-act=commit]") ? q("[data-act=commit]").disabled : null,
                    status: q("[data-role=status]") ? q("[data-role=status]").textContent.slice(0, 200) : null};""")
        step("terminal_page", **(ui or {}))
        if not (ui and ui.get("host") and ui.get("prepare")):
            return 1

        text = "QIK-VRT rehearsal inside the virtual Mega ST: add-on to terminal bridge on loopback, no external effect"
        client.script("""const c = document.getElementById("qv-command"); c.value = arguments[0]; c.dispatchEvent(new Event("input", {bubbles: true}));
                         document.querySelector("#qikvrt-ai-terminal-host [data-act=prepare]").click();""", text)
        prepared = None
        for _ in range(60):
            time.sleep(0.5)
            prepared = client.script("""const h = document.getElementById("qikvrt-ai-terminal-host");
                return {commit_disabled: h.querySelector("[data-act=commit]").disabled, status: h.querySelector("[data-role=status]").textContent.slice(0, 300),
                        output: h.querySelector("[data-role=output]").textContent.slice(-500)};""")
            if prepared and prepared["commit_disabled"] is False:
                break
        step("prepare", **(prepared or {}))
        if not prepared or prepared["commit_disabled"] is not False:
            status, body = get("/terminal/state"); step("bridge_after_prepare", http=status, body=body.decode()[:500])
            return 1
        client.script("""document.querySelector("#qikvrt-ai-terminal-host [data-act=commit]").click();""")
        committed = None
        for _ in range(60):
            time.sleep(0.5)
            committed = client.script("""const h = document.getElementById("qikvrt-ai-terminal-host");
                return {commit_disabled: h.querySelector("[data-act=commit]").disabled, status: h.querySelector("[data-role=status]").textContent.slice(0, 300),
                        output: h.querySelector("[data-role=output]").textContent.slice(-700)};""")
            if committed and committed["commit_disabled"] is True and committed["status"] != prepared["status"]:
                break
        step("commit", **(committed or {}))

        # Independent readback, not through the browser.
        status, body = get("/terminal/state")
        after = json.loads(body)
        events = None
        try:
            _s, raw = get("/api/temdd/events"); events = json.loads(raw)
        except Exception as e:
            events = {"error": repr(e)[:200]}
        step("independent_readback", http=status, state={k: after[k] for k in sorted(after)[:20] if not isinstance(after[k], (dict, list))},
             events=(len(events.get("events", events)) if isinstance(events, dict) and "error" not in events else events) if not isinstance(events, list) else len(events),
             last_event=((events.get("events") if isinstance(events, dict) else events) or [None])[-1] if not (isinstance(events, dict) and "error" in events) else None)
        out["result"] = "ADDON_ACTIVE_AND_TERMINAL_LOOP_OBSERVED" if committed else "PREPARE_ONLY"
        return 0
    except Exception as e:
        step("error", message=repr(e)[:600])
        return 1
    finally:
        for p in reversed(procs):
            try:
                p.terminate(); p.wait(timeout=10)
            except Exception:
                p.kill()
        print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
