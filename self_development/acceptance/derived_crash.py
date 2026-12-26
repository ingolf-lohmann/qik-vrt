# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Acceptance for tasks the repository derives from a crash of its own (tools/qikvrt_failure_tasks.py).

The log of a failed run names the tool, the function its main() called and the exception that escaped. Here the same
function raises the same exception again. Required: main() names the cause and still ends unsuccessfully. A hidden
failure is as red as a traceback. No network, no program except reading git commands.

Exit 0: named. 1: red, with the reason. 3: this crash cannot be replayed.
"""
import contextlib
import importlib
import inspect
import io
import json
import pathlib
import socket
import subprocess
import sys
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
CAUSE = "QIKVRT_DERIVED_CAUSE"
READING = {"rev-parse", "status", "diff", "show", "cat-file", "ls-files", "ls-tree", "log", "merge-base", "rev-list", "config"}


def exception(name):
    module, _, short = name.rpartition(".")
    found = getattr(importlib.import_module(module or "builtins"), short)
    if not (isinstance(found, type) and issubclass(found, Exception)):
        raise TypeError(name)
    if issubclass(found, subprocess.CalledProcessError):
        return found, found(1, [CAUSE])
    try:
        return found, found(CAUSE)
    except TypeError:
        made = found.__new__(found)
        made.args = (CAUSE,)
        return found, made


def owners(tool, called, name):
    """Where main() finds the function: its module, an imported alias, or the one class that defines it."""
    if inspect.isroutine(getattr(called, name, None)):
        original = getattr(called, name)
        return [called, *([tool] if tool is not called and getattr(tool, name, None) is original else [])]
    classes = [c for c in vars(called).values() if inspect.isclass(c) and c.__module__ == called.__name__ and name in vars(c)]
    return classes if len(classes) == 1 else []


def reachable(tool, wanted):
    """How the tool can already write the exception's name, if it can."""
    for name, value in vars(tool).items():
        if value is wanted:
            return name
    for name, value in vars(tool).items():
        if inspect.ismodule(value) and getattr(value, wanted.__name__, None) is wanted:
            return f"{name}.{wanted.__name__}"
    return wanted.__name__ if wanted.__module__ == "builtins" else ""


def popen(command, *args, **kwargs):
    words = command if isinstance(command, (list, tuple)) else [command]
    plain = [w for w in map(str, words[1:]) if not w.startswith("-")]
    if str(words[0]) != "git" or not any(w in READING for w in plain[:2]):
        raise OSError(f"not started in the replay: {words[0]}")
    return REAL(command, *args, **kwargs)


REAL = subprocess.Popen


def main():
    crash = json.loads(sys.argv[1])
    sys.path.insert(0, str(ROOT))
    try:
        tool, called = importlib.import_module(crash["module"]), importlib.import_module(crash["callee_module"])
        wanted, raised = exception(crash["exception"])
        places = owners(tool, called, crash["callee"])
    except Exception as exc:  # noqa: BLE001 - whatever hinders the replay is the finding
        print(f"NOT_REPLAYABLE {type(exc).__name__}: {exc}")
        return 3
    if not places or not callable(getattr(tool, "main", None)):
        print("NOT_REPLAYABLE the called function or main() is not found")
        return 3
    if sys.argv[2:] == ["--describe"]:
        print(json.dumps({"reachable": reachable(tool, wanted)}))
        return 0
    reached = []

    def fail(*_, **__):
        reached.append(True)
        raise raised

    def refuse(*_, **__):
        raise OSError("no network in the replay")
    out, escaped, code = io.StringIO(), None, None
    takes = [p for p in inspect.signature(tool.main).parameters.values() if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    with contextlib.ExitStack() as stack:
        for place in places:
            stack.enter_context(mock.patch.object(place, crash["callee"], fail))
        stack.enter_context(mock.patch.object(sys, "argv", [crash["module"], *crash["argv"]]))
        stack.enter_context(mock.patch.object(socket.socket, "connect", refuse))
        stack.enter_context(mock.patch.object(subprocess, "Popen", popen))
        stack.enter_context(contextlib.redirect_stdout(out))
        stack.enter_context(contextlib.redirect_stderr(out))
        try:
            code = tool.main(list(crash["argv"])) if takes else tool.main()
        except SystemExit as exc:
            code = exc.code
            if isinstance(code, str):
                out.write(code)
        except Exception as exc:  # noqa: BLE001
            escaped = exc
    if not reached:
        print(f"NOT_REPLAYABLE main() did not reach {crash['callee']}(); {type(escaped).__name__ if escaped else code}")
        return 3
    if escaped is not None:
        print(f"ESCAPED {type(escaped).__name__}: main() lets it pass as a traceback. "
              "Expected: main() catches it, prints str(exc) and returns a nonzero code.")
        return 1
    if code in (0, None, False):
        print("HIDDEN main() ends successfully although the call failed. Expected: a nonzero code.")
        return 1
    if CAUSE not in out.getvalue():
        print("UNNAMED main() ends unsuccessfully but does not print str(exc).")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
