# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Build and boot the freestanding v1 witness on an emulated 4 MiB Mega ST.

Uses the unmodified German 192 KiB EmuTOS 1.4 ROM.  Only the verified
ROM and the newly generated, read-only FAT12 image enter the machine.
No cross-build or emulator is run on import.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from tools.qikvrt_watermark import derive_seed

ROOT = Path(__file__).resolve().parents[1]
ROOT_NAME = "Goldkelch/qik-vrt"
ROM_SHA256 = "168e90ddbdfb8312174b72106f6431cfeb0f52c36e8d51d7647515fe3bdad447"
ROM_URL = "https://downloads.sourceforge.net/project/emutos/emutos/1.4/emutos-192k-1.4.zip"
C_SOURCE = "webext/qikvrt_wasm_witness.c"
START = "src/cloud_transputer/megast_start.S"
SCRIPT = "src/cloud_transputer/megast_tos.ld"
PREFIX = "m68k-linux-gnu-"
HATARI = (
    "hatari --machine megast --cpuclock 8 --cpulevel 0 --memsize 4 --monitor mono "
    "--tos etos192de.img --disk-a QIKVRT.ST --drive-b off --protect-floppy on "
    "--natfeats off --bios-intercept off --patch-tos off --fast-boot off --timer-d off "
    "--sound off --fast-forward on --frameskips 0 --statusbar off --drive-led off "
    "--conout 2 --trace gemdos --trace-file gemdos.log --log-level info --parse boot.ini "
    "--confirm-quit off --run-vbls 2150"
).split()
SHOTS = {360: "boot", 1020: "seed", 2100: "desktop"}

# Enforced toolchain pin. A documented pin is not a pin: the build verifies the
# actual compiler version and refuses reproducible qualification on any deviation.
PINNED_CC = PREFIX + "gcc-14"
PINNED_CC_VERSION = "14.2.0"  # exact -dumpfullversion that produces REFERENCE_PRG_SHA256
REFERENCE_PRG_SHA256 = "bf48a520697545d0b4483bea7daf536c5a943481f1e5d04f9466a13aaef1b195"


class QualificationIncomplete(RuntimeError):
    """A required toolchain/resource is absent: INCOMPLETE, never a false PASS or FAIL."""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _gcc_version(name: str) -> str | None:
    """The full version (-dumpfullversion), not just the major: byte identity depends on the
    exact release, so a major-only match (14.x) is not sufficient to identify the toolchain."""
    try:
        result = subprocess.run([name, "-dumpfullversion"], capture_output=True,
                                text=True, timeout=20)
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def select_compiler() -> str:
    """Return the pinned m68k gcc only when its exact -dumpfullversion equals
    PINNED_CC_VERSION. Any other version (a host default gcc 13, or a different 14.x)
    raises QualificationIncomplete, so qualification cannot proceed on a non-reference
    compiler. select_compiler is the single selection path; callers cannot inject a cc."""
    for name in (PINNED_CC, PREFIX + "gcc"):
        if shutil.which(name) and _gcc_version(name) == PINNED_CC_VERSION:
            return name
    raise QualificationIncomplete(
        f"PINNED_COMPILER_UNAVAILABLE: {PINNED_CC} {PINNED_CC_VERSION} required; "
        "reproducible qualification refused on a non-reference compiler")


def _require_resources() -> None:
    needed = [HATARI[0], "mformat", "mmd", "mcopy", "mtype",
              PREFIX + "as", PREFIX + "ld", PREFIX + "objdump", PREFIX + "objcopy"]
    missing = [t for t in needed if not shutil.which(t)]
    if missing:
        raise QualificationIncomplete("MISSING_RESOURCE: " + ", ".join(missing))


def build_reference_prg(root: Path = ROOT, *, control: bool = False) -> bytes:
    """Build QIKVRT.PRG from repository source with the pinned compiler, without a ROM or
    emulator. The compiler is fixed by select_compiler() and cannot be injected. The
    reference build must equal REFERENCE_PRG_SHA256 (checked by the caller)."""
    cc = select_compiler()
    inputs = {path: (root / path).read_bytes() for path in (C_SOURCE, START, SCRIPT)}
    if control:
        if inputs[C_SOURCE].count(ROOT_NAME.encode()) != 1:
            raise ValueError("Cannot isolate the control input")
        inputs[C_SOURCE] = inputs[C_SOURCE].replace(
            ROOT_NAME.encode(), (ROOT_NAME[:-1] + "X").encode())
    with tempfile.TemporaryDirectory(prefix="qikvrt-prg-") as tmp:
        work = Path(tmp)
        env = dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=tmp, LC_ALL="C", TZ="UTC",
                   SOURCE_DATE_EPOCH="1780185600")

        def run(*cmd: str) -> subprocess.CompletedProcess:
            result = subprocess.run(cmd, cwd=work, env=env, capture_output=True, timeout=60)
            if result.returncode:
                raise RuntimeError(f"{cmd[0]} returned {result.returncode}: "
                                   + result.stderr.decode(errors="replace")[-800:])
            return result

        for name, data in inputs.items():
            (work / Path(name).name).write_bytes(data)
        run(cc, "-m68000", "-mpcrel", "-std=c90", "-ffreestanding", "-fno-builtin",
            "-fno-stack-protector", "-fno-pie", "-Os", "-c", Path(C_SOURCE).name,
            "-o", "witness.o")
        run(PREFIX + "as", "-m68000", "-o", "start.o", Path(START).name)
        relocations = run(PREFIX + "objdump", "-r", "start.o", "witness.o").stdout
        if set(re.findall(rb"\bR_68K_\w+", relocations)) != {b"R_68K_PC16"}:
            raise ValueError("TOS payload must use PC-relative references only")
        run(PREFIX + "ld", "-T", Path(SCRIPT).name, "-o", "guest.elf", "start.o", "witness.o")
        run(PREFIX + "objcopy", "-O", "binary", "-j", ".text", "guest.elf", "guest.bin")
        payload = (work / "guest.bin").read_bytes()
        header = struct.pack(">H6IH", 0x601A, len(payload), 0, 8192, 0, 0, 0, 1)
        return header + payload


def validate(console: str, trace: str, expected: int) -> dict:
    """Fail closed on a wrong machine, wrong value, ambiguous output or absent return."""
    lines = [line.strip() for line in console.splitlines() if line.strip()]
    markers = [r"EmuTOS Version:\s+1\.4", r"CPU-Typ:\s+M68000",
               r"Rechner:\s+Atari Mega ST", r"ST-RAM:\s+4 MB",
               r"GEMDOS-Laufwerke:\s+A", r"QIKVRT_SEED=.*"]
    position = -1
    for marker in markers:
        matches = [i for i, line in enumerate(lines) if re.fullmatch(marker, line)]
        if len(matches) != 1 or matches[0] <= position:
            raise ValueError(f"Missing, duplicate or out-of-order console evidence: {marker}")
        position = matches[0]
    value = re.fullmatch(r"QIKVRT_SEED=([0-9]{2}) BITS=6 BINARY=([01]{6})", lines[position])
    if not value or int(value[1]) != expected or int(value[2], 2) != expected:
        raise ValueError(f"Guest / Python mismatch: {lines[position]}, expected {expected}")
    sequence = [r'Gemdos_Boot(GEMDOS_EMU_ON=0)', r'Pexec(0, "\AUTO\QIKVRT.PRG",',
                'Cconws(', 'Pterm0()', r'Fopen("A:\EMUDESK.INF",']
    if trace.count(sequence[1]) != 1:
        raise ValueError("Expected one guest program launch")
    offset = 0
    for token in sequence:
        i = trace.find(token, offset)
        if i < 0:
            raise ValueError(f"Missing or out-of-order GEMDOS event: {token}")
        offset = i + len(token)
    return {"guest_seed": int(value[1]), "bits": 6, "binary": value[2], "python_seed": expected,
            "gemdos_auto_exec": True, "gemdos_return": True, "desktop_config_access": True}


def boot(rom: Path, destination: Path, *, root: Path = ROOT,
         control: bool = False) -> dict:
    """The optional counterexample uses an isolated one-byte change in a test copy."""
    rom_data = rom.read_bytes()
    if sha(rom_data) != ROM_SHA256:
        raise ValueError("Expected etos192de.img from EmuTOS 1.4 (192 KiB, DE)")
    if destination.exists():
        raise FileExistsError(f"Choose an unused output path: {destination}")
    _require_resources()
    inputs = {path: (root / path).read_bytes() for path in (C_SOURCE, START, SCRIPT)}
    lineage = ROOT_NAME
    if control:
        lineage = ROOT_NAME[:-1] + "X"
        if inputs[C_SOURCE].count(ROOT_NAME.encode()) != 1:
            raise ValueError("Cannot isolate the control input")
        inputs[C_SOURCE] = inputs[C_SOURCE].replace(ROOT_NAME.encode(), lineage.encode())
    expected = derive_seed(lineage)
    if control and expected == derive_seed(ROOT_NAME):
        raise ValueError("Control must differ from the reference")
    cc = select_compiler()
    with tempfile.TemporaryDirectory(prefix="qikvrt-st-") as tmp:
        work = Path(tmp)
        # Isolate all emulator and FAT settings from the user's default profile.
        env = dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=tmp, SDL_VIDEODRIVER="dummy",
                   SDL_AUDIODRIVER="dummy", LC_ALL="C", TZ="UTC", SOURCE_DATE_EPOCH="1780185600")
        commands = []

        def run(*cmd: str) -> subprocess.CompletedProcess:
            commands.append(list(cmd))
            result = subprocess.run(cmd, cwd=work, env=env, capture_output=True, timeout=60)
            if result.returncode:
                raise RuntimeError(f"{cmd[0]} returned {result.returncode}: "
                                   + result.stderr.decode(errors="replace")[-1200:])
            return result

        for name, data in inputs.items():
            (work / Path(name).name).write_bytes(data)
        (work / "etos192de.img").write_bytes(rom_data)
        version = run(cc, "--version").stdout.decode().splitlines()[0]
        run(cc, "-m68000", "-mpcrel", "-std=c90", "-ffreestanding", "-fno-builtin",
            "-fno-stack-protector", "-fno-pie", "-Os", "-c", Path(C_SOURCE).name,
            "-o", "witness.o")
        run(PREFIX + "as", "-m68000", "-o", "start.o", Path(START).name)
        relocations = run(PREFIX + "objdump", "-r", "start.o", "witness.o").stdout
        if set(re.findall(rb"\bR_68K_\w+", relocations)) != {b"R_68K_PC16"}:
            raise ValueError("TOS payload must use PC-relative references only")
        (work / "relocations.txt").write_bytes(relocations)
        run(PREFIX + "ld", "-T", Path(SCRIPT).name, "-o", "guest.elf", "start.o", "witness.o")
        run(PREFIX + "objcopy", "-O", "binary", "-j", ".text", "guest.elf", "guest.bin")
        payload = (work / "guest.bin").read_bytes()
        # TOS absolute format, no symbol table or loader fixups. Stack size enforced by ld.
        header = struct.pack(">H6IH", 0x601A, len(payload), 0, 8192, 0, 0, 0, 1)
        prg = work / "QIKVRT.PRG"
        prg.write_bytes(header + payload)
        if not control and sha(header + payload) != REFERENCE_PRG_SHA256:
            raise ValueError("PRG_REFERENCE_HASH_MISMATCH: built program does not match "
                             "the pinned reference; qualification refused")
        os.utime(prg, (1780185600, 1780185600))
        run("mformat", "-f", "720", "-N", "0x51494B56", "-C", "-i", "QIKVRT.ST", "::")
        run("mmd", "-i", "QIKVRT.ST", "::AUTO")
        run("mcopy", "-i", "QIKVRT.ST", "QIKVRT.PRG", "::AUTO/QIKVRT.PRG")
        if run("mtype", "-i", "QIKVRT.ST", "::AUTO/QIKVRT.PRG").stdout != prg.read_bytes():
            raise ValueError("PRG readback differs")
        disk_hash = sha((work / "QIKVRT.ST").read_bytes())
        commands_ini = []
        for vbl, name in SHOTS.items():
            commands_ini.append(f"b VBL = {vbl} :trace :once :file {name}-shot.ini\n")
            (work / f"{name}-shot.ini").write_text(f"screenshot {name}.png\ninfo osheader\n")
        (work / "boot.ini").write_text("".join(commands_ini))
        result = run(*HATARI)
        if disk_hash != sha((work / "QIKVRT.ST").read_bytes()):
            raise ValueError("Guest disk changed")
        (work / "console.txt").write_bytes(result.stdout)
        (work / "hatari.log").write_bytes(result.stderr)
        observed = validate(result.stdout.decode("latin-1"), (work / "gemdos.log").read_text(),
                            expected)
        for name in SHOTS.values():
            if not (work / f"{name}.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError(f"Missing capture: {name}")
        files = ["QIKVRT.ST", "QIKVRT.PRG", "console.txt", "hatari.log", "gemdos.log",
                 "relocations.txt", "boot.ini", Path(C_SOURCE).name]
        files += [f"{name}{suffix}" for name in SHOTS.values() for suffix in ("-shot.ini", ".png")]
        info = dict(observed, case="changed-input" if control else "reference",
                    lineage=lineage, matches_reference=observed["guest_seed"] == derive_seed(ROOT_NAME),
                    compiler=version, hatari=result.stderr.decode(errors="replace").splitlines()[0],
                    rom_sha256=ROM_SHA256, source_sha256={k: sha(v) for k, v in inputs.items()},
                    files_sha256={name: sha((work / name).read_bytes()) for name in files},
                    commands=commands)
        destination.mkdir(parents=True)
        for name in files:
            shutil.copyfile(work / name, destination / name)
        (destination / "result.json").write_text(json.dumps(info, indent=2) + "\n")
        return info
