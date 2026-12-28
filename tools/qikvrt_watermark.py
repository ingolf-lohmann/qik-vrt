# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT provenance watermark: the origin signature every QIK-VRT-produced
artifact traces back to.

Owner 28.12.2026: a suitable watermark, traceable to the 6-bit seed of the
Infrastructure-as-Code pipeline, is to be integrated in every ephemeral document
and ephemeral information in general, and in non-ephemeral hardware based on this
system. The 6-bit seed goes back to quantum-causality considerations and their
manifestation in informatics as IaC -- as one side of the causal light cone.

The Owner chose (28.12.2026) a reproducible, documented derivation of the seed
from an authoritative repository invariant, verifiable and Owner-overridable.
The authoritative historical owner seed is recorded as OPEN_UNBOUND in
AI_CONTEXT.json; this convention is the reproducible construction consistent with
the stated basis, not a claim to have recovered that historical seed.

Deterministic and offline: no network, no clock. The watermark binds the seed to
each artifact's own content digest, so it is a per-artifact signature that both
identifies the origin (the seed) and the artifact (its bytes).
"""
from __future__ import annotations

import hashlib
from typing import Mapping

SEED_BITS = 6
SEED_MASK = (1 << SEED_BITS) - 1  # 0x3F, 64 states
STAMP_SCHEMA = "QIKVRT-WM"
STAMP_VERSION = "v1"
SYS_ID = "qik-vrt"

# The forward (effect/future) half-cone is rooted at the permanent lineage root;
# the seed is its deterministic 6-bit projection. Documented preimage so the
# value is reproducible by anyone and tied to exactly this basis.
_SEED_PREIMAGE = "QIK-VRT|causal-light-cone|forward-half|quantum-causality-as-IaC|root={root}|seedbits=6|v1"


def derive_seed(lineage_root: str) -> int:
    """Reproducible 6-bit seed: the low SEED_BITS bits of the SHA-256 of a fixed,
    documented preimage over the authoritative lineage root. Same root -> same
    seed, for everyone, forever."""
    if not isinstance(lineage_root, str) or not lineage_root.strip():
        raise ValueError("lineage_root must be a non-empty string")
    pre = _SEED_PREIMAGE.format(root=lineage_root.strip())
    return int(hashlib.sha256(pre.encode("utf-8")).hexdigest(), 16) & SEED_MASK


def _content_digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def watermark(content: bytes, seed: int, *, sys_id: str = SYS_ID) -> str:
    """The stamp for one artifact: origin seed + artifact content digest + system.
    ``QIKVRT-WM:v1:s=<seed 2-digit>:d=<sha256 hex>:sys=<id>``."""
    if not isinstance(seed, int) or not 0 <= seed <= SEED_MASK:
        raise ValueError(f"seed must be a {SEED_BITS}-bit integer 0..{SEED_MASK}")
    return f"{STAMP_SCHEMA}:{STAMP_VERSION}:s={seed:02d}:d={_content_digest(content)}:sys={sys_id}"


def verify(content: bytes, stamp: str, seed: int, *, sys_id: str = SYS_ID) -> bool:
    """A stamp is valid iff it matches exactly the watermark recomputed from the
    same content and seed: it traces to the origin AND to the unchanged bytes."""
    try:
        return stamp == watermark(content, seed, sys_id=sys_id)
    except (TypeError, ValueError):
        return False


def seed_of_stamp(stamp: str) -> int | None:
    """Extract the 6-bit seed a stamp claims, or None if malformed."""
    try:
        parts = dict(p.split("=", 1) for p in stamp.split(":")[2:])
        s = int(parts["s"])
        return s if 0 <= s <= SEED_MASK else None
    except (ValueError, KeyError):
        return None


# Scope (Owner 28.12.2026): every ephemeral document, ephemeral information in
# general, and non-ephemeral hardware based on this system.
SCOPE = {
    "ephemeral_document": "embed the stamp as a comment/field (e.g. a license-adjacent header line)",
    "ephemeral_information": "carry the stamp in the information's own envelope/record",
    "non_ephemeral_hardware": "encode the same stamp physically (etched/marked) as the origin signature",
}


def embed_markdown(content: bytes, seed: int) -> str:
    """Return an HTML-comment watermark line to prepend to a markdown document."""
    return f"<!-- {watermark(content, seed)} -->"


def license_block(seed: int, lineage_root: str) -> Mapping[str, object]:
    """A machine-readable watermark block for JSON governance records, placed
    next to the _license block. The content digest is filled by the writer for
    the finalized bytes; here it records the seed and its derivation basis."""
    return {
        "schema": "qikvrt_watermark_v1",
        "seed": seed,
        "seed_bits": SEED_BITS,
        "seed_basis": "forward half of the causal light cone; reproducible 6-bit projection of the permanent lineage root",
        "lineage_root": lineage_root,
        "stamp_format": f"{STAMP_SCHEMA}:{STAMP_VERSION}:s=<seed>:d=<sha256(content)>:sys={SYS_ID}",
        "owner_overridable": True,
        "historical_owner_seed": "OPEN_UNBOUND (AI_CONTEXT.json); this is a reproducible construction, not a recovery",
    }
