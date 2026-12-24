#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Name the conflicts that make a new processing attempt pointless.

The processor resolves only the generated integrity projections; every other conflict ends
its run with ISSUE_BRANCH_CONFLICT. A restart cannot change that, so the same merge is computed
here first, in memory: no checkout, no ref, no API call. Exit 0: mergeable. Exit 3: conflicts,
one path per line. Exit 2: not decidable; the caller then behaves as before.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

PROJECTIONS = {"REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt"}


def conflicts(branch: str, base: str, repository: str = ".") -> list[str]:
    result = subprocess.run(["git", "-C", repository, "merge-tree", "--write-tree", "--name-only", "--no-messages",
                             "-z", branch, base], capture_output=True, text=True, check=False)
    tree, *paths = result.stdout.split("\0")
    # Git also exits 1 for an unknown revision; only a written tree proves a computed merge.
    if result.returncode not in (0, 1) or not re.fullmatch(r"[0-9a-f]{40,64}", tree.strip()):
        raise RuntimeError(result.stderr.strip() or "merge-tree failed")
    return sorted({path for path in paths if path} - PROJECTIONS)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--base", required=True)
    args = parser.parse_args()
    try:
        found = conflicts(args.branch, args.base)
    except (OSError, RuntimeError) as exc:
        print(f"UNDECIDED: {exc}", file=sys.stderr)
        return 2
    print("\n".join(found))
    return 3 if found else 0


if __name__ == "__main__":
    sys.exit(main())
