# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""TEMDD: universal lossless codec — lossless, bounded, deterministic, universal."""
import os
import random
import unittest
import zlib

from tools import qikvrt_codec as C


def markov(n, seed=7):
    """Order-1 source over 8 symbols with sticky transitions."""
    rng, out, s = random.Random(seed), bytearray(), 0
    for _ in range(n):
        s = s if rng.random() < 0.8 else rng.randrange(8)
        out.append(65 + s)
    return bytes(out)


TEXT = (b"QIK-VRT keeps what it learned in the repository, not in a session. "
        b"Every effect is bound to an exact head and read back. ") * 40


class Lossless(unittest.TestCase):
    def test_round_trip_edge_cases(self):
        rng = random.Random(3)
        for data in (b"", b"\x00", b"\xff", bytes(range(256)), b"a" * 3000, TEXT,
                     markov(4000), bytes(rng.randrange(256) for _ in range(2000))):
            with self.subTest(n=len(data)):
                self.assertEqual(C.decompress(C.compress(data)), data)

    def test_every_order_round_trips(self):
        for order in (0, 1, 2, 5):
            self.assertEqual(C.decompress(C.compress(TEXT[:1500], order=order)), TEXT[:1500])

    def test_a_flipped_byte_is_detected(self):
        blob = bytearray(C.compress(TEXT))
        blob[len(blob) // 2] ^= 0x10
        with self.assertRaises(ValueError):
            C.decompress(bytes(blob))


class Bounded(unittest.TestCase):
    def test_incompressible_input_grows_only_by_the_header(self):
        data = os.urandom(3000)
        blob = C.compress(data)
        self.assertLessEqual(len(blob), len(data) + C.HEADER_MAX)
        self.assertEqual(blob[4], C.STORED)

    def test_deterministic(self):
        self.assertEqual(C.compress(markov(3000)), C.compress(markov(3000)))


class Universal(unittest.TestCase):
    def test_structure_is_used(self):
        # Long-range repetition: the dictionary coder wins, and the container keeps it.
        self.assertLessEqual(len(C.compress(TEXT)), len(zlib.compress(TEXT, 9)) + C.HEADER_MAX)
        # Short-range structure: context-tree weighting beats the dictionary coders.
        data = markov(6000)
        self.assertEqual(C.compress(data)[4], C.MODELLED)
        self.assertLess(len(C.compress(data)), len(zlib.compress(data, 9)))
        data = markov(6000)   # entropy of this source: about 1.3 bits/byte
        self.assertLess(8 * len(C.compress(data)) / len(data), 1.6)

    def test_slice_measurement_follows_the_learning_law(self):
        report = C.measure(markov(8000), [256, 1024, 4096])
        excess = [r["excess_bits_per_byte"] for r in report["slices"]]
        self.assertEqual(excess, sorted(excess, reverse=True))   # longer slice, less relearning
        self.assertFalse(report["learning_cost_still_growing"])  # finite source: C settles
        n = C.predicted_sufficient_slice(report, 0.05)
        c = report["learning_cost_C_bits"]
        import math
        self.assertLessEqual(c * math.log2(n) / n, 0.05)
        self.assertGreater(c * math.log2(n - 1) / (n - 1), 0.05)


if __name__ == "__main__":
    unittest.main()
