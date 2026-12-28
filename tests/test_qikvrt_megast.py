# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Offline tests of the evidence consumer. Fixtures never count as a guest boot."""
from pathlib import Path
import tempfile
import unittest

from tools.qikvrt_megast import boot, validate
from tools.qikvrt_watermark import derive_seed

CONSOLE = """EmuTOS Version: 1.4
CPU-Typ: M68000
Rechner: Atari Mega ST
ST-RAM: 4 MB
GEMDOS-Laufwerke: A
QIKVRT_SEED=18 BITS=6 BINARY=010010
"""
TRACE = r'''Gemdos_Boot(GEMDOS_EMU_ON=0)
Pexec(0, "\AUTO\QIKVRT.PRG", [0]"", 0x0)
Cconws(0xE65E)
Pterm0()
Fopen("A:\EMUDESK.INF", read-only)
'''


class MegaST(unittest.TestCase):
    def test_exact_value(self):
        target = derive_seed("Goldkelch/qik-vrt")
        self.assertEqual(validate(CONSOLE, TRACE, target)["guest_seed"], 18)

    def test_control_is_rejected_as_reference(self):
        changed = CONSOLE.replace("18", "22").replace("010010", "010110")
        other = derive_seed("Goldkelch/qik-vrX")
        self.assertEqual(validate(changed, TRACE, other)["guest_seed"], 22)
        with self.assertRaises(ValueError):
            validate(changed, TRACE, 18)

    def test_console_requires_exact_machine_and_value(self):
        for old, new in [("M68000", "M68020"), ("ST\n", "STE\n"), ("4 MB", "2 MB"),
                         ("EmuTOS", "other"), ("A\n", "A C\n"), ("BITS=6", "BITS=5"),
                         ("010010", "010011"), ("18", "19"), ("18", "018")]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                validate(CONSOLE.replace(old, new), TRACE, 18)

    def test_no_missing_or_duplicated_run(self):
        for text in ["", CONSOLE * 2, CONSOLE + CONSOLE.splitlines()[-1], "QIKVRT_SEED=18"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                validate(text, TRACE, 18)

    def test_missing_trace_event_fails(self):
        for line in TRACE.splitlines():
            with self.subTest(missing=line), self.assertRaises(ValueError):
                validate(CONSOLE, TRACE.replace(line, ""), 18)

    def test_trace_order_and_execution_source(self):
        for text in [TRACE * 2, TRACE.replace("ON=0", "ON=1"), TRACE.replace("AUTO", "OTHER"),
                     TRACE.replace("Pterm0()", "") + "Pterm0()"]:
            with self.subTest(trace=text), self.assertRaises(ValueError):
                validate(CONSOLE, text, 18)

    def test_invalid_rom_never_boots(self):
        with tempfile.TemporaryDirectory() as tmp:
            image, result = Path(tmp) / "rom", Path(tmp) / "result"
            image.write_bytes(bytes(196608))
            with self.assertRaises(ValueError):
                boot(image, result)
            self.assertFalse(result.exists())


import os
import pathlib
import shutil
import tempfile as _tempfile
from unittest import mock

from tools import qikvrt_megast as M
from tools.qikvrt_megast import (
    PINNED_CC, PINNED_CC_MAJOR, PREFIX, REFERENCE_PRG_SHA256, QualificationIncomplete,
    build_reference_prg, select_compiler, sha)

_HAVE_PINNED = bool(shutil.which(PINNED_CC)) and M._gcc_major(PINNED_CC) == str(PINNED_CC_MAJOR)
_BINUTILS = all(shutil.which(PREFIX + b) for b in ("as", "ld", "objdump", "objcopy"))
_TOS = os.environ.get("QIKVRT_TOS")
_HAVE_BOOT = (_HAVE_PINNED and _BINUTILS and bool(_TOS)
             and all(shutil.which(t) for t in ("hatari", "mformat", "mmd", "mcopy", "mtype")))


class EnforcedToolchainPin(unittest.TestCase):
    """Binding re-qualification of the enforced (not merely documented) compiler pin."""

    @unittest.skipUnless(_HAVE_PINNED, "pinned m68k gcc 14 absent")
    def test_row1_gcc13_and_gcc14_present_selects_gcc14(self):
        self.assertEqual(select_compiler(), PINNED_CC)

    def test_row2_only_gcc13_is_incomplete_exit2(self):
        def only_gcc13(name):
            return "/usr/bin/" + name if name == PREFIX + "gcc" else None
        with mock.patch.object(M.shutil, "which", side_effect=only_gcc13), \
             mock.patch.object(M, "_gcc_major", lambda name: "13"):
            with self.assertRaises(QualificationIncomplete):
                select_compiler()

    @unittest.skipUnless(_HAVE_PINNED and _BINUTILS, "pinned toolchain absent")
    def test_row3_pinned_compiler_confirms_reference_hash(self):
        self.assertEqual(sha(build_reference_prg()), REFERENCE_PRG_SHA256)

    @unittest.skipUnless(_HAVE_PINNED and _BINUTILS, "pinned toolchain absent")
    def test_row4_two_independent_builds_are_byte_identical(self):
        self.assertEqual(build_reference_prg(), build_reference_prg())

    @unittest.skipUnless(_HAVE_BOOT, "ROM/hatari/mtools absent (set QIKVRT_TOS)")
    def test_row5_fullsystem_boot_seed_18(self):
        with _tempfile.TemporaryDirectory() as d:
            info = M.boot(pathlib.Path(_TOS), pathlib.Path(d) / "run")
            self.assertEqual(info["guest_seed"], 18)
            self.assertTrue(info["matches_reference"])

    @unittest.skipUnless(_HAVE_BOOT, "ROM/hatari/mtools absent (set QIKVRT_TOS)")
    def test_row6_manipulated_control_seed_22_rejected(self):
        with _tempfile.TemporaryDirectory() as d:
            info = M.boot(pathlib.Path(_TOS), pathlib.Path(d) / "run", control=True)
            self.assertEqual(info["guest_seed"], 22)
            self.assertFalse(info["matches_reference"])


if __name__ == "__main__":
    unittest.main()
