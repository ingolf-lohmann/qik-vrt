# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""TEMDD: the Verilog RTL (rtl/qkc) codes bit-identically to the Python specification."""
import os
import pathlib
import random
import shutil
import subprocess
import tempfile
import unittest

from tools import qikvrt_codec as C

ROOT = pathlib.Path(__file__).resolve().parents[1]
RTL = ROOT / "rtl" / "qkc"
SOURCES = ["qkc_datapath.v", "qkc_encoder.v", "qkc_encoder_tb.v"]


@unittest.skipUnless(shutil.which("iverilog") and shutil.which("vvp"), "no Icarus Verilog")
class VerilogEncoder(unittest.TestCase):
    def simulate(self, data, order):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / "in").write_bytes(data)
            subprocess.run(["iverilog", "-g2005", "-P", f"qkc_encoder_tb.K={order}", "-o", str(d / "sim"),
                            *SOURCES], cwd=RTL, check=True, capture_output=True)
            run = subprocess.run(["vvp", "-n", str(d / "sim"), f"+in={d / 'in'}", f"+out={d / 'out'}"],
                                 cwd=RTL, capture_output=True, text=True, timeout=600)
            self.assertNotIn("OVERFLOW", run.stdout)
            self.assertNotIn("TIMEOUT", run.stdout)
            return bytes(int(line, 16) for line in (d / "out").read_text().split())

    def test_rom_images_are_generated_from_the_exact_tables(self):
        for name, text in C.hex_tables().items():
            self.assertEqual((RTL / name).read_text(), text)

    def test_encoder_is_bit_identical_to_the_specification(self):
        os.environ["QIKVRT_QKC_PURE"] = "1"
        try:
            rng = random.Random(1225)
            text = (ROOT / "AI").read_bytes()[:1500]
            for data, order in ((text, 4), (text[:800], 1), (bytes(rng.randrange(256) for _ in range(500)), 3),
                                (b"ab" * 300, 6), (b"x", 2)):
                with self.subTest(n=len(data), order=order):
                    self.assertEqual(self.simulate(data, order), C._encode(data, order, C.DEFAULT_LIMIT))
        finally:
            del os.environ["QIKVRT_QKC_PURE"]


VHDL = ["vhdl/qkc_pkg.vhd", "vhdl/qkc_datapath.vhd", "vhdl/qkc_encoder.vhd", "vhdl/qkc_encoder_tb.vhd"]


@unittest.skipUnless(shutil.which("ghdl"), "no GHDL")
class VhdlEncoder(unittest.TestCase):
    def simulate(self, data, order):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / "in.hex").write_text("".join("%02x\n" % b for b in data))
            subprocess.run(["ghdl", "-a", "--std=08", f"--workdir={d}", *VHDL], cwd=RTL,
                           check=True, capture_output=True)
            run = subprocess.run(["ghdl", "-r", "--std=08", f"--workdir={d}", "qkc_encoder_tb", f"-gK={order}",
                                  f"-gIN_HEX={d / 'in.hex'}", f"-gOUT_HEX={d / 'out.hex'}"],
                                 cwd=RTL, capture_output=True, text=True, timeout=600)
            self.assertEqual(run.returncode, 0, run.stderr[-500:])
            self.assertNotIn("OVERFLOW", run.stdout + run.stderr)
            return bytes(int(line, 16) for line in (d / "out.hex").read_text().split())

    def test_encoder_is_bit_identical_to_the_specification(self):
        os.environ["QIKVRT_QKC_PURE"] = "1"
        try:
            text = (ROOT / "AI").read_bytes()[:600]
            for data, order in ((text, 4), (b"abcab" * 40, 2), (bytes(range(256)), 1)):
                with self.subTest(n=len(data), order=order):
                    self.assertEqual(self.simulate(data, order), C._encode(data, order, C.DEFAULT_LIMIT))
        finally:
            del os.environ["QIKVRT_QKC_PURE"]


LEAN = os.environ.get("QIKVRT_LEAN") or shutil.which("lean")


@unittest.skipUnless(LEAN, "no Lean 4 (set QIKVRT_LEAN)")
class LeanCoderProofs(unittest.TestCase):
    def test_coder_theorems_check_and_use_only_standard_axioms(self):
        formal = ROOT / "formalization" / "qkc"
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([LEAN, "-o", f"{d}/QKCCoder.olean", "QKCCoder.lean"], cwd=formal,
                           check=True, capture_output=True, text=True)
            lib = pathlib.Path(LEAN).resolve().parents[1] / "lib" / "lean"
            audit = subprocess.run([LEAN, "QKCCoderAxiomAudit.lean"], cwd=formal, check=True,
                                   capture_output=True, text=True, env=dict(os.environ, LEAN_PATH=f"{d}:{lib}"))
        lines = [l for l in audit.stdout.splitlines() if "depends on axioms" in l]
        self.assertEqual(len(lines), 7)
        for line in lines:
            used = set(line.split("[", 1)[1].rstrip("]").replace(" ", "").split(","))
            self.assertLessEqual(used, {"propext", "Quot.sound", "Classical.choice"}, line)
        self.assertNotIn("sorry", (formal / "QKCCoder.lean").read_text())


    def test_translation_theorems_check_and_the_construction_needs_no_choice(self):
        formal = ROOT / "formalization" / "qkc"
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([LEAN, "-o", f"{d}/QKCTranslation.olean", "QKCTranslation.lean"], cwd=formal,
                           check=True, capture_output=True, text=True)
            lib = pathlib.Path(LEAN).resolve().parents[1] / "lib" / "lean"
            audit = subprocess.run([LEAN, "QKCTranslationAxiomAudit.lean"], cwd=formal, check=True,
                                   capture_output=True, text=True, env=dict(os.environ, LEAN_PATH=f"{d}:{lib}"))
        axioms = {}
        for line in audit.stdout.splitlines():
            name = line.split("'")[1].rsplit(".", 1)[1]
            axioms[name] = set() if "does not depend" in line else set(
                line.split("[", 1)[1].rstrip("]").replace(" ", "").split(","))
        self.assertEqual(len(axioms), 7)
        for name in ("necessary", "impossible_when_information_is_lost", "carried_determines",
                     "roundtrip_lossless"):
            self.assertEqual(axioms[name], set(), name)
        # the explicit QIK-VRT translator is constructive: no choice axiom
        self.assertNotIn("Classical.choice", axioms["translate_correct"])
        self.assertNotIn("sorry", (formal / "QKCTranslation.lean").read_text())


M68K_CC = shutil.which("m68k-linux-gnu-gcc")
QEMU = shutil.which("qemu-m68k")


@unittest.skipUnless(M68K_CC and QEMU, "no m68k cross compiler or qemu-m68k")
class Mc68000(unittest.TestCase):
    def test_68000_build_is_bit_identical_and_cross_decodes(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            subprocess.run([M68K_CC, "-m68000", "-static", "-std=c90", "-pedantic-errors", "-Wall", "-Wextra",
                            "-Werror", "-O2", "-Iinclude", "src/qkc.c", "src/qkc_cli.c", "-o", str(d / "qkc")],
                           cwd=ROOT, check=True, capture_output=True)
            data = (ROOT / "AI").read_bytes()[:3000]
            (d / "in").write_bytes(data)
            subprocess.run([QEMU, str(d / "qkc"), "compress", str(d / "in"), str(d / "c"), "4"], check=True)
            blob = (d / "c").read_bytes()
            self.assertEqual(C.decompress(blob), data)                 # big-endian 68000 -> Python
            os.environ["QIKVRT_QKC_PURE"] = "1"
            try:
                (d / "p").write_bytes(C.compress(data))
            finally:
                del os.environ["QIKVRT_QKC_PURE"]
            subprocess.run([QEMU, str(d / "qkc"), "decompress", str(d / "p"), str(d / "o")], check=True)
            self.assertEqual((d / "o").read_bytes(), data)             # Python -> 68000


if __name__ == "__main__":
    unittest.main()
