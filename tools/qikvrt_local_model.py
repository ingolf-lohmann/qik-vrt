#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Credential-free producer: an open-weight model on the runner's own CPU proposes a change.

The model only proposes. A proposal counts only if the task's acceptance command, which the model
cannot edit, is red on the unchanged base and green afterwards (docs/QIKVRT_SELF_DEVELOPMENT_V1.md).
This process needs no token and no network; the weights are bound by SHA-256 before they are read.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Mapping

SCHEMA = "qikvrt_local_model_proposal_v1"
MAX_ROUNDS = 6   # the first run on a runner needed four, about five minutes each (51702962541)
MAX_EDITS = 8
MAX_FEEDBACK = 2500
PROTECTED = (".git", "policy/", "state/", "AI", "AGENTS.md", "CLAUDE.md", "GEMINI.md", "LICENSE",
             "tools/qikvrt_local_model.py", "tools/qikvrt_self_development.py", "tools/qikvrt_failure_tasks.py", "tools/qikvrt_integrity.py",
             "docs/QIKVRT_SELF_DEVELOPMENT_TASKS.json")
EDITS = {"type": "object", "required": ["explanation", "edits"], "properties": {
    "explanation": {"type": "string"},
    "edits": {"type": "array", "minItems": 1, "maxItems": MAX_EDITS, "items": {
        "type": "object", "required": ["path", "search", "replace"], "properties": {
            "path": {"type": "string"}, "search": {"type": "string"}, "replace": {"type": "string"}}}}}}
SYSTEM = ("You change one existing Python repository. Reply with JSON only: "
          '{"explanation": "...", "edits": [{"path": "...", "search": "...", "replace": "..."}]}. '
          "'search' is copied exactly from the file, including indentation, and occurs exactly once. "
          "'replace' takes its place. Make the smallest change that makes the acceptance test pass. "
          "Never edit tests. Use only names that exist in the shown files.")


class ProposalHold(RuntimeError):
    """The proposal is refused; the worktree is back on its base."""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def permitted(path: str, allowed: list[str]) -> bool:
    if path.startswith("/") or "\\" in path or any(p in {"", ".", ".."} for p in path.split("/")):
        return False
    return path in allowed and not path.startswith(PROTECTED) and not path.startswith(("tests/", ".github/"))


def apply_edits(root: Path, edits: Any, allowed: list[str]) -> list[str]:
    """All edits or none; every anchor must be unique, so a guess cannot land in the wrong place."""
    if not isinstance(edits, list) or not 1 <= len(edits) <= MAX_EDITS:
        raise ProposalHold("EDIT_COUNT_INVALID")
    texts: dict[str, str] = {}
    for edit in edits:
        path, search, replace = (edit.get(k) for k in ("path", "search", "replace"))
        if not all(isinstance(v, str) for v in (path, search, replace)) or not search:
            raise ProposalHold("EDIT_FIELDS_INVALID")
        if not permitted(path, allowed) or (root / path).is_symlink() or not (root / path).is_file():
            raise ProposalHold(f"PATH_NOT_ALLOWED {path[:80]}")
        text = texts.get(path, (root / path).read_text(encoding="utf-8"))
        if text.count(search) != 1:
            raise ProposalHold(f"SEARCH_TEXT_OCCURS_{text.count(search)}_TIMES in {path}: {search[:120]!r}")
        texts[path] = text.replace(search, replace)
    changed = [p for p, t in texts.items() if t != (root / p).read_text(encoding="utf-8")]
    if not changed:
        raise ProposalHold("NO_CHANGE")
    for path in changed:
        (root / path).write_text(texts[path], encoding="utf-8")
    return sorted(changed)


def acceptance(root: Path, command: list[str], timeout: int = 600) -> tuple[bool, str]:
    environment = {k: v for k, v in os.environ.items() if "TOKEN" not in k and "SECRET" not in k and "KEY" not in k}
    try:
        done = subprocess.run(command, cwd=root, env=dict(environment, PYTHONDONTWRITEBYTECODE="1"), timeout=timeout,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
    return done.returncode == 0, (done.stdout + done.stderr)[-MAX_FEEDBACK:]


def excerpt(text: str, names: list[str] | None) -> str:
    """The whole file, or its imports and the named top-level definitions, byte for byte."""
    if not names:
        return text
    tree, lines, spans, found = ast.parse(text), text.splitlines(keepends=True), [], set()
    for node in tree.body:
        name = getattr(node, "name", None)
        if name in names or isinstance(node, (ast.Import, ast.ImportFrom)):
            found.add(name)
            start = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
            spans.append("".join(lines[start - 1:node.end_lineno]))
    if missing := set(names) - found:
        raise ProposalHold(f"FOCUS_NOT_FOUND {sorted(missing)}")
    return "\n# [...]\n".join(spans)


def task_prompt(root: Path, task: Mapping[str, Any]) -> str:
    focus = task.get("focus", {})
    parts = [f"Task {task['id']}: {task['goal']}", "You may edit only: " + ", ".join(task["allowed_paths"])]
    for path in dict.fromkeys([*task["allowed_paths"], *task.get("context_paths", [])]):
        parts.append(f"=== {path} ===\n{excerpt((root / path).read_text(encoding='utf-8'), focus.get(path))}")
    return "\n\n".join(parts)


def propose(root: Path, task: Mapping[str, Any], ask: Callable[[list[dict[str, str]]], str]) -> dict[str, Any]:
    """Red on the base, then at most MAX_ROUNDS proposals until green. Every refused one is undone."""
    command = list(task["acceptance"])
    green, output = acceptance(root, command)
    if green:
        return {"schema": SCHEMA, "state": "NOTHING_TO_DO", "task": task["id"], "rounds": []}
    allowed = list(task["allowed_paths"])
    base = {p: (root / p).read_bytes() for p in allowed}
    first = [{"role": "system", "content": SYSTEM},
             {"role": "user", "content": task_prompt(root, task) + "\n\nThe acceptance test fails now:\n" + output}]
    messages, rounds = list(first), []
    for number in range(1, MAX_ROUNDS + 1):
        started = time.monotonic()
        reply = ask(messages)
        entry: dict[str, Any] = {"round": number, "seconds": round(time.monotonic() - started),
                                 "reply_sha256": hashlib.sha256(reply.encode()).hexdigest()}
        rounds.append(entry)
        print(f"round {number}: {entry['seconds']} s, {len(reply)} characters", file=sys.stderr, flush=True)
        try:
            proposal = json.loads(reply)
            changed = apply_edits(root, proposal.get("edits") if isinstance(proposal, dict) else None, allowed)
            green, output = acceptance(root, command)
            entry.update(changed=changed, green=green)
            if green:
                return {"schema": SCHEMA, "state": "PROPOSED", "task": task["id"], "changed": changed, "rounds": rounds,
                        "explanation": str(proposal.get("explanation", ""))[:2000]}
            reason = "The edits were applied, but the acceptance test still fails:\n" + output
        except json.JSONDecodeError:
            reason = entry["refused"] = "REPLY_IS_NOT_JSON"
        except ProposalHold as exc:
            reason = entry["refused"] = str(exc)
        for path, data in base.items():
            (root / path).write_bytes(data)
        # Only the last attempt is shown again: the context stays bounded.
        messages = first + [{"role": "assistant", "content": reply[:6000]},
                            {"role": "user", "content": reason + "\n\nYour edits were undone. Send a corrected, "
                                                                 "complete set of edits against the original files."}]
    return {"schema": SCHEMA, "state": "HOLD", "reason": "NO_GREEN_PROPOSAL", "task": task["id"], "rounds": rounds}


def llama(model: Path, *, context: int, threads: int, seed: int) -> Callable[[list[dict[str, str]]], str]:
    from llama_cpp import Llama
    engine = Llama(model_path=str(model), n_ctx=context, n_threads=threads, n_batch=512, seed=seed, verbose=False)

    def ask(messages: list[dict[str, str]]) -> str:
        # A model that repeats its refused answer needs more variation, not another identical round.
        temperature = 0.2 if len(messages) == 2 else 0.7
        out = engine.create_chat_completion(messages=messages, temperature=temperature, max_tokens=2500,
                                            response_format={"type": "json_object", "schema": EDITS})
        return out["choices"][0]["message"]["content"] or ""
    return ask


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--task", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--model-sha256", required=True)
    parser.add_argument("--context", type=int, default=12288)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    if file_sha256(args.model) != args.model_sha256:
        raise SystemExit("HOLD MODEL_DIGEST_MISMATCH")
    ask = llama(args.model, context=args.context, threads=os.cpu_count() or 2, seed=args.seed)
    result = propose(args.root, json.loads(args.task.read_text(encoding="utf-8")), ask)
    result.update(model_sha256=args.model_sha256, effect_ack_done=False)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0 if result["state"] in {"PROPOSED", "NOTHING_TO_DO"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
