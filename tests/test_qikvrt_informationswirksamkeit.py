# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
"""Make Informationswirksamkeit effective repository-wide, grounded at the first
signature of the QIK-VRT data streams (the codec container). Information is
effective only when a receiver distinct from the sender verifies it at a
boundary -- never from a local assertion. These checks enforce that, so the
principle is a running invariant, not prose."""
import importlib.util
import json
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PRINCIPLE = ROOT / "policy/QIKVRT_INFORMATIONSWIRKSAMKEIT_PRINCIPLE_V1.json"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


CODEC = _load("qikvrt_codec", "tools/qikvrt_codec.py")


class StreamSignatureEffectiveness(unittest.TestCase):
    """From the first signature of every QIK-VRT stream."""

    def test_every_stream_begins_with_the_defining_signature(self):
        self.assertEqual(CODEC.compress(b"")[:4], CODEC.MAGIC)
        self.assertEqual(CODEC.compress(open(ROOT / "AI", "rb").read()[:8000])[:4], CODEC.MAGIC)

    def test_information_round_trips_losslessly(self):
        x = open(ROOT / "AI", "rb").read()[:16000]
        self.assertEqual(CODEC.decompress(CODEC.compress(x)), x)

    def test_receiver_rejects_tampering_at_the_boundary(self):
        # The effectiveness is the receiver's verification, not the sender's claim:
        # a single flipped byte must be refused on readback (CRC in the container).
        z = bytearray(CODEC.compress(b"QIK-VRT effectiveness" * 32))
        z[-1] ^= 0x01
        with self.assertRaises(Exception):
            CODEC.decompress(bytes(z))

    def test_bounded_and_unbounded_streams_alike(self):
        # "mit oder ohne Ende": growing slices each verify on readback.
        unit = bytes(range(256))
        for k in (0, 1, 4, 16, 64):
            payload = os.urandom(0) + unit * k
            self.assertEqual(CODEC.decompress(CODEC.compress(payload)), payload)


class PrincipleIsBoundRepositoryWide(unittest.TestCase):
    def test_principle_is_present_and_grounded_at_the_codec_signature(self):
        p = json.loads(PRINCIPLE.read_text(encoding="utf-8"))
        self.assertEqual(p["schema"], "qikvrt_informationswirksamkeit_principle_v1")
        self.assertIn("QKC1", p["grounded_from"]["stream_signature"])
        self.assertEqual(p["grounded_from"]["executable_spec"], "tools/qikvrt_codec.py")

    def test_landed_bindings_exist_and_pending_ones_are_declared_honestly(self):
        p = json.loads(PRINCIPLE.read_text(encoding="utf-8"))
        bindings = p["repository_wide_bindings"]
        self.assertTrue(bindings)
        for b in bindings:
            self.assertIn(b["status"], ("landed", "pending"))
            self.assertTrue(b["mechanism_files"])
            if b["status"] == "landed":
                # An effect claimed as already in force must be backed by a file on main.
                for rel in b["mechanism_files"]:
                    self.assertTrue((ROOT / rel).is_file(), f"landed mechanism missing: {rel}")
            else:
                # A pending binding must name the PR that will make it effective -- no silent gap.
                self.assertIsInstance(b.get("in_pr"), int)

    def test_the_serialization_boundary_is_landed(self):
        # The grounding boundary (the codec signature) must itself be in force now.
        p = json.loads(PRINCIPLE.read_text(encoding="utf-8"))
        codec = [b for b in p["repository_wide_bindings"] if "tools/qikvrt_codec.py" in b["mechanism_files"]]
        self.assertEqual(len(codec), 1)
        self.assertEqual(codec[0]["status"], "landed")


if __name__ == "__main__":
    unittest.main()
