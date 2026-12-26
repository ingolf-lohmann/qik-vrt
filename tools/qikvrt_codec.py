#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""QIK-VRT universal lossless codec, V1.

What it guarantees, and what no codec can:

* Lossless: decompress(compress(x)) == x for every byte string x, checked by
  a CRC-32 in the container.
* Bounded expansion: the output is never longer than len(x) + HEADER_MAX
  bytes. A stream that the model cannot shorten is stored as it is.
  (No lossless codec shortens every input: there are 2**n inputs of length n
  but only 2**n - 1 shorter outputs.)
* Best of several coders: the container keeps the shortest of stored,
  context-tree weighting, a dictionary coder (LZMA2) and a block-sorting
  coder (bzip2), so it is never
  worse than the best of them by more than the header.
* Universality of the model: each bit is coded with a Bayesian mixture over the context
  orders 0..K. Each order uses Krichevsky-Trofimov estimates. The mixture's
  ideal code length exceeds that of the best single order, chosen in hindsight
  for the whole stream, by at most log2(K + 1) bits. Each order itself pays
  the learning cost of about (k/2) log2 n bits for its k parameters on n
  symbols (Rissanen's lower bound for any code).

The time-slice question ("how long must a slice be before it pays for its
own learning?") is measured, not assumed: `measure` codes the stream in
independent slices of growing length. It reports the bits per byte and the
excess over coding the whole stream at once.

The model uses integers only: no floating point anywhere. Logarithm and
sigmoid are two ROM tables, computed exactly from integer arithmetic. Every
implementation (Python, C, a circuit) therefore codes bit-identically.
"""
from __future__ import annotations

import argparse
import bz2
import json
import sys
import lzma
import zlib
from typing import Iterable, Sequence

MAGIC = b"QKC1"
STORED, MODELLED, DICTIONARY, BLOCK_SORT = 0, 1, 2, 3
# Long-range repetition is not a tree source of small depth; a dictionary
# coder (LZMA2, Python's own lzma) catches it. Fixed filters, no container.
LZMA_FILTERS = [{"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME}]
DEFAULT_ORDER = 4          # contexts of 0..4 preceding bytes
LIMIT_MAX = 32767          # keeps (2 n + 1) * 65536 inside 32 bits
DEFAULT_LIMIT = LIMIT_MAX  # count limit: halving beyond it = finite memory
HEADER_MAX = 4 + 1 + 5 + 5 + 10 + 4  # magic, mode, order, limit, length, crc


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def _read_varint(data: bytes, pos: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        if pos >= len(data) or shift > 63:
            raise ValueError("QKC_TRUNCATED_VARINT")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return value, pos


def _log_table() -> tuple[int, ...]:
    """L[i] = floor(16 * log2(i / 4096)) for i in 1..4095, exactly:
    floor(16 * log2 i) is the bit length of i**16 minus one."""
    return (0,) + tuple((i ** 16).bit_length() - 1 - 192 for i in range(1, 4096))


def _squash_table() -> tuple[int, ...]:
    """S[lb] = floor(65536 * t / (1 + t)), t = 2**(lb/16), lb in -LB..LB,
    exactly: s qualifies iff s**16 * 2**-lb <= (65536 - s)**16."""
    table = []
    for lb in range(-LB_MAX, LB_MAX + 1):
        lo, hi = 0, 65535
        while lo < hi:                      # largest s that qualifies
            mid = (lo + hi + 1) // 2
            left, right = mid ** 16, (65536 - mid) ** 16
            ok = left <= (right << lb) if lb >= 0 else (left << -lb) <= right
            lo, hi = (mid, hi) if ok else (lo, mid - 1)
        table.append(lo)
    return tuple(table)


LB_MAX = 960                 # |log2 beta| <= 60 bits, in 1/16 bit
LOG = _log_table()           # ROM 1: 4096 x 9 bit
SQUASH = _squash_table()     # ROM 2: 1921 x 16 bit


def _clamp(p: int) -> int:
    return 1 if p < 1 else 65535 if p > 65535 else p


def _mul16(r: int, p: int) -> int:
    """floor(r * p / 65536) with no product wider than 32 bits."""
    return (r >> 16) * p + (((r & 0xFFFF) * p) >> 16)


class _Model:
    """Context-tree weighting (Willems, Shtarkov, Tjalkens 1995) along the
    suffix path of the last `order` bytes, in integers only.

    Every node holds the counts n0, n1 and lb = log2 of beta in 1/16 bit,
    where beta = P_e(node) / P_w(child) over the bits it has seen.
        kt_d = (2 n1 + 1) * 65536 // (2 (n0 + n1) + 2)
        pw_K = kt_K
        pw_d = pw_{d+1} + (kt_d - pw_{d+1}) * SQUASH[lb_d] // 65536
    which is (beta kt_d + pw_{d+1}) / (beta + 1). After the bit,
        lb_d += LOG[e >> 4] - LOG[w >> 4]
    with e and w the probabilities that kt_d and pw_{d+1} gave that bit.
    Adders, one multiplier, shifts and two ROM tables: nothing else."""

    def __init__(self, order: int, limit: int):
        if not 0 <= order <= 16 or not 2 <= limit <= LIMIT_MAX:
            raise ValueError("QKC_PARAMETERS_INVALID")
        self.order, self.limit = order, limit
        self.nodes: list[dict[tuple[bytes, int], list[int]]] = [{} for _ in range(order + 1)]
        self.history = bytearray()
        self.node = 1          # position in the bit tree of the current byte
        self._path: list[list[int]] = []
        self._kt: list[int] = []
        self._pw: list[int] = []

    def p1(self) -> int:
        """Probability of a 1 bit, 1..65535 of 65536."""
        h, node, order = self.history, self.node, self.order
        path = []
        for k in range(order + 1):
            context = (bytes(h[-k:]) if k <= len(h) else b"\x00" * (k - len(h)) + bytes(h)) if k else b""
            path.append(self.nodes[k].setdefault((context, node), [0, 0, 0]))
        kt = [_clamp((2 * c[1] + 1) * 65536 // (2 * (c[0] + c[1]) + 2)) for c in path]
        pw = [0] * (order + 1)
        pw[order] = kt[order]
        for d in range(order - 1, -1, -1):
            pw[d] = _clamp(pw[d + 1] + (kt[d] - pw[d + 1]) * SQUASH[path[d][2] + LB_MAX] // 65536)
        self._path, self._kt, self._pw = path, kt, pw
        return pw[0]

    def update(self, bit: int) -> None:
        path, kt, pw = self._path, self._kt, self._pw
        for d in range(self.order):
            e = kt[d] if bit else 65536 - kt[d]
            w = pw[d + 1] if bit else 65536 - pw[d + 1]
            lb = path[d][2] + LOG[(e >> 4) or 1] - LOG[(w >> 4) or 1]
            path[d][2] = -LB_MAX if lb < -LB_MAX else LB_MAX if lb > LB_MAX else lb
        for cell in path:
            cell[bit] += 1
            if cell[0] + cell[1] > self.limit:
                cell[0], cell[1] = (cell[0] + 1) // 2, (cell[1] + 1) // 2
        self.node = (self.node << 1) | bit
        if self.node >= 256:
            self.history.append(self.node & 0xFF)
            if len(self.history) > self.order:
                del self.history[0]
            self.node = 1


def _native():
    """The ANSI C core (src/qkc.c) as a shared library, if one is built:
    `make qkc-lib`, or QIKVRT_QKC_LIB=<path>. QIKVRT_QKC_PURE=1 forces the
    Python specification. Both code bit-identically; tests run them
    against each other."""
    import ctypes
    import os
    if os.environ.get("QIKVRT_QKC_PURE"):
        return None
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.environ.get("QIKVRT_QKC_LIB") or os.path.join(root, "build", "libqkc.so")
    if not os.path.isfile(path):
        return None
    try:
        lib = ctypes.CDLL(path)
    except OSError:
        return None
    lib.qkc_encode_body.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_ulong,
                                    ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_size_t)]
    lib.qkc_decode_body.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_int,
                                    ctypes.c_ulong, ctypes.c_char_p]
    libc = ctypes.CDLL(None)
    libc.free.argtypes = [ctypes.c_void_p]
    return lib, libc, ctypes


def _encode(data: bytes, order: int, limit: int) -> bytes:
    found = _native()
    if found is None:
        return _encode_py(data, order, limit)
    lib, libc, ct = found
    out, outn = ct.c_void_p(), ct.c_size_t()
    if lib.qkc_encode_body(data, len(data), order, limit, ct.byref(out), ct.byref(outn)):
        raise ValueError("QKC_NATIVE_ENCODE_FAILED")
    try:
        return ct.string_at(out, outn.value)
    finally:
        libc.free(out)


def _decode_py(code: bytes, length: int, order: int, limit: int) -> bytes:
    found = _native()
    if found is None:
        return _decode_py(code, length, order, limit)
    lib, _, ct = found
    buffer = ct.create_string_buffer(max(1, length))
    if lib.qkc_decode_body(code, len(code), length, order, limit, buffer):
        raise ValueError("QKC_PARAMETERS_INVALID")
    return buffer.raw[:length]


def _encode_py(data: bytes, order: int, limit: int) -> bytes:
    model, out = _Model(order, limit), bytearray()
    x1, x2 = 0, 0xFFFFFFFF
    for byte in data:
        for i in range(7, -1, -1):
            bit = (byte >> i) & 1
            xmid = x1 + _mul16(x2 - x1, model.p1())
            if bit:
                x2 = xmid
            else:
                x1 = xmid + 1
            model.update(bit)
            while not (x1 ^ x2) & 0xFF000000:
                out.append(x2 >> 24)
                x1 = (x1 << 8) & 0xFFFFFFFF
                x2 = ((x2 << 8) & 0xFFFFFFFF) | 0xFF
    out += x1.to_bytes(4, "big")
    return bytes(out)


def _decode(code: bytes, length: int, order: int, limit: int) -> bytes:
    model, out = _Model(order, limit), bytearray()
    x1, x2, pos = 0, 0xFFFFFFFF, 4
    x = int.from_bytes(code[:4].ljust(4, b"\x00"), "big")
    for _ in range(length):
        byte = 0
        for _ in range(8):
            xmid = x1 + _mul16(x2 - x1, model.p1())
            bit = 1 if x <= xmid else 0
            if bit:
                x2 = xmid
            else:
                x1 = xmid + 1
            model.update(bit)
            byte = (byte << 1) | bit
            while not (x1 ^ x2) & 0xFF000000:
                x1 = (x1 << 8) & 0xFFFFFFFF
                x2 = ((x2 << 8) & 0xFFFFFFFF) | 0xFF
                x = ((x << 8) & 0xFFFFFFFF) | (code[pos] if pos < len(code) else 0)
                pos += 1
        out.append(byte)
    return bytes(out)


def compress(data: bytes, order: int = DEFAULT_ORDER, limit: int = DEFAULT_LIMIT) -> bytes:
    data = bytes(data)
    head = MAGIC + bytes([MODELLED]) + _varint(order) + _varint(limit) + _varint(len(data))
    crc = zlib.crc32(data).to_bytes(4, "big")
    # A mixture over whole coders: keep the shortest. This costs the mode byte
    # and guarantees min(stored, context-tree weighting, dictionary) + header.
    candidates = [MAGIC + bytes([STORED]) + _varint(len(data)) + crc + data]
    if data:
        candidates.append(head + crc + _encode(data, order, limit))
        candidates.append(MAGIC + bytes([DICTIONARY]) + _varint(len(data)) + crc
                          + lzma.compress(data, format=lzma.FORMAT_RAW, filters=LZMA_FILTERS))
        candidates.append(MAGIC + bytes([BLOCK_SORT]) + _varint(len(data)) + crc
                          + bz2.compress(data, 9))   # Burrows-Wheeler: repetitive logs
    return min(candidates, key=len)   # ties keep the earlier, simpler mode


def decompress(blob: bytes) -> bytes:
    if blob[:4] != MAGIC or len(blob) < 5:
        raise ValueError("QKC_MAGIC_MISSING")
    mode, pos = blob[4], 5
    if mode == STORED:
        length, pos = _read_varint(blob, pos)
        crc, data = blob[pos:pos + 4], blob[pos + 4:]
        if len(data) != length:
            raise ValueError("QKC_LENGTH_MISMATCH")
    elif mode in (DICTIONARY, BLOCK_SORT):
        length, pos = _read_varint(blob, pos)
        crc = blob[pos:pos + 4]
        try:
            data = (lzma.decompress(blob[pos + 4:], format=lzma.FORMAT_RAW, filters=LZMA_FILTERS)
                    if mode == DICTIONARY else bz2.decompress(blob[pos + 4:]))
        except (lzma.LZMAError, OSError, ValueError, EOFError) as exc:
            raise ValueError("QKC_CODER_CORRUPT") from exc
        if len(data) != length:
            raise ValueError("QKC_LENGTH_MISMATCH")
    elif mode == MODELLED:
        order, pos = _read_varint(blob, pos)
        limit, pos = _read_varint(blob, pos)
        length, pos = _read_varint(blob, pos)
        crc = blob[pos:pos + 4]
        data = _decode(blob[pos + 4:], length, order, limit)
    else:
        raise ValueError("QKC_MODE_UNKNOWN")
    if zlib.crc32(data).to_bytes(4, "big") != crc:
        raise ValueError("QKC_CRC_MISMATCH")
    return data


def _body_bits(data: bytes, order: int, limit: int) -> int:
    """Model code length in bits, without the container (fixed per slice)."""
    return 8 * min(len(_encode(data, order, limit)), len(data)) if data else 0


def measure(data: bytes, slices: Iterable[int], order: int = DEFAULT_ORDER,
            limit: int = DEFAULT_LIMIT) -> dict:
    """Bits per byte when every slice of length s is coded on its own.

    The excess over the whole-stream code is the price of relearning in
    every slice. Theory (Rissanen) gives excess(n) ~ C * log2(n) / n for a
    stream of fixed statistics; C, half the number of effective parameters,
    is fitted from the measured rows. The fitted law then predicts the
    shortest slice that keeps the excess below a tolerance."""
    import math  # reporting only, never used by the coder
    data = bytes(data)
    whole = _body_bits(data, order, limit) / max(1, len(data))
    rows = []
    for size in sorted(set(int(s) for s in slices if 0 < int(s) < len(data))):
        total = sum(_body_bits(data[i:i + size], order, limit) for i in range(0, len(data), size))
        bpb = total / len(data)
        rows.append({"slice_bytes": size, "bits_per_byte": round(bpb, 4),
                     "excess_bits_per_byte": round(bpb - whole, 4)})
    for r in rows:   # C seen at this slice: excess * n / log2 n
        n = r["slice_bytes"]
        r["learning_cost_C_bits"] = round(max(0.0, r["excess_bits_per_byte"]) * n / math.log2(n), 1)
    c = rows[-1]["learning_cost_C_bits"] if rows else None
    growing = len(rows) > 1 and c > 1.1 * rows[-2]["learning_cost_C_bits"]
    return {"schema": "qikvrt_codec_slice_measurement_v2", "bytes": len(data),
            "order": order, "limit": limit, "whole_stream_bits_per_byte": round(whole, 4),
            "learning_cost_C_bits": c or None,
            # A C that still grows means the stream keeps revealing new
            # structure: the prediction is then a lower bound, not a size.
            "learning_cost_still_growing": growing, "slices": rows}


def predicted_sufficient_slice(report: dict, tolerance: float = 0.05) -> int | None:
    """Smallest n with C * log2(n) / n <= tolerance, from the fitted C."""
    import math
    c = report.get("learning_cost_C_bits")
    if not c:
        return None
    n = 2
    while c * math.log2(n) / n > tolerance:
        n *= 2
    lo = n // 2
    while lo + 1 < n:                    # bisect to the exact power-free size
        mid = (lo + n) // 2
        if c * math.log2(mid) / mid > tolerance:
            lo = mid
        else:
            n = mid
    return n


def shortest_sufficient_slice(report: dict, tolerance: float = 0.05) -> int | None:
    for row in report["slices"]:
        if row["excess_bits_per_byte"] <= tolerance:
            return row["slice_bytes"]
    return None


def c_tables() -> str:
    """include/qikvrt/qkc_tables.h, generated from the exact tables above."""
    def rows(values):
        values = list(values)
        return ",\n".join("    " + ", ".join(str(v) for v in values[i:i + 16])
                           for i in range(0, len(values), 16))
    return ("/* SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 */\n"
            "/* Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic). */\n"
            "/* Generated by: python3 -B tools/qikvrt_codec.py c-tables. Do not edit. */\n"
            "#ifndef QIKVRT_QKC_TABLES_H\n#define QIKVRT_QKC_TABLES_H\n\n"
            "#define QKC_LB_MAX %d\n\n"
            "/* ROM 1: LOG[i] = floor(16 * log2(i / 4096)), i = 1..4095 */\n"
            "static const short QKC_LOG[4096] = {\n%s\n};\n\n"
            "/* ROM 2: SQUASH[lb + LB_MAX] = floor(65536 * t / (1 + t)), t = 2^(lb/16) */\n"
            "static const unsigned short QKC_SQUASH[%d] = {\n%s\n};\n\n#endif\n"
            % (LB_MAX, rows(LOG), len(SQUASH), rows(SQUASH)))


def hex_tables() -> dict[str, str]:
    """ROM images for rtl/qkc/: one 16-bit hex word per line ($readmemh)."""
    return {"qkc_log.hex": "".join("%04x\n" % (v & 0xFFFF) for v in LOG),
            "qkc_squash.hex": "".join("%04x\n" % v for v in SQUASH)}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("compress", "decompress"):
        cmd = sub.add_parser(name)
        cmd.add_argument("source")
        cmd.add_argument("target")
    sub.add_parser("c-tables")
    hx = sub.add_parser("hex-tables")
    hx.add_argument("directory")
    m = sub.add_parser("measure")
    m.add_argument("source")
    m.add_argument("--slices", default="256,1024,4096,16384,65536")
    m.add_argument("--tolerance", type=float, default=0.05)
    for cmd in (sub.choices["compress"], m):
        cmd.add_argument("--order", type=int, default=DEFAULT_ORDER)
        cmd.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    args = parser.parse_args(argv)
    if args.command == "hex-tables":
        import os
        for name, text in hex_tables().items():
            with open(os.path.join(args.directory, name), "w") as handle:
                handle.write(text)
        return 0
    if args.command == "c-tables":
        sys.stdout.write(c_tables())
        return 0
    with open(args.source, "rb") as handle:
        data = handle.read()
    if args.command == "measure":
        report = measure(data, args.slices.split(","), args.order, args.limit)
        report["shortest_sufficient_slice"] = shortest_sufficient_slice(report, args.tolerance)
        report["predicted_sufficient_slice"] = predicted_sufficient_slice(report, args.tolerance)
        report["tolerance_bits_per_byte"] = args.tolerance
        print(json.dumps(report, indent=1))
        return 0
    result = (compress(data, args.order, args.limit) if args.command == "compress"
              else decompress(data))
    with open(args.target, "wb") as handle:
        handle.write(result)
    print(json.dumps({"command": args.command, "in": len(data), "out": len(result)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
