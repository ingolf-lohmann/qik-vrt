<!--
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright (c) 2026 Ingolf Lohmann.
-->
# QKC1 auf echter Hardware

Der Übersetzungssatz (`docs/QIKVRT_TRANSLATION_THEOREM_V1.md`) sagt: Code, der seine Spezifikation verlustfrei mit sich trägt, lässt sich für jede Plattform fehlerfrei übersetzen. Hier ist das am QKC-Kern empirisch nachgewiesen, und zwar auf echten Prozessoren, nicht in einer Emulation.

Jede Plattform übersetzt `src/qkc.c` mit ihrem eigenen Compiler, unter `-std=c90 -pedantic-errors -Wall -Wextra -Werror`. Danach muss der Kern zwei Prüfungen bestehen:

1. 20.000 Bytes so codieren, dass exakt die Bytes der Python-Spezifikation entstehen.
2. Die Ausgabe der Spezifikation verlustfrei decodieren.

Die Prüfung macht `tools/qikvrt_qkc_platform_check.py`, aufgerufen vom Workflow `.github/workflows/qikvrt_qkc_platforms.yml`. Der Lauf `51820257473` vom 25.12.2026 ist als Beleg in `evidence/qkc/real_hardware_20261225.json` festgehalten.

| Runner | Prozessor | System | Codeziel des Compilers | Bytes wie Spezifikation | Decodierung |
|---|---|---|---|---|---|
| `macos-15` | Apple Silicon (ARM64) | macOS | `arm64-apple-darwin24.6.0` (Apple clang 17) | ja | verlustfrei |
| `ubuntu-24.04-arm` | ARM64 | Linux | `aarch64-linux-gnu` (GCC 13) | ja | verlustfrei |
| `windows-11-arm` | ARM64 | Windows | `aarch64-pc-windows-msvc` (clang) | ja | verlustfrei |
| `ubuntu-latest` | x86-64 | Linux | `x86_64-linux-gnu` (GCC 15) | ja | verlustfrei |
| `windows-latest` | x86-64 | Windows | `x86_64-w64-mingw32` (MinGW GCC) | ja | verlustfrei |

Alle fünf ergeben dieselbe SHA-256 `2201de0017ab6d3057218e58936da95d4ccea35fa0e0e77e791b1c6f4fbb23e2`. Sie ist identisch mit der Spezifikation.

Unter Emulation (`qemu-user`, `make qkc-targets`) kommen ARM32, RISC-V 64, PowerPC 32, s390x und Motorola 68000 hinzu (`evidence/qkc/target_machine_code_20261225.json`). Hardwarenah bitgleich sind außerdem Verilog und VHDL (`docs/QIKVRT_CODEC_HARDWARE_V1.md`).

## Nicht abgedeckt

- **Grafikprozessoren von Nvidia und AMD:** GitHub bietet dafür keine kostenlosen Runner, und in der Arbeitssitzung gab es weder GPU noch Emulator. Nachweisbar wären sie mit einem eigenen Runner mit GPU.
- **`macos-14`:** Am 25.12.2026 bekam dieser Runner keine Maschine mehr zugeteilt. Apple Silicon ist mit `macos-15` belegt.

## Zwei Plattformbefunde

- Auf `windows-11-arm` erzeugt das vorinstallierte MinGW x86-64-Code, den Windows emuliert. Der Workflow nimmt dort clang und erhält so echten ARM64-Code.
- Die Microsoft-Laufzeitbibliothek kennzeichnet das ANSI-C-Standard-`fopen` als veraltet. Unter Windows setzt die Prüfung deshalb `_CRT_SECURE_NO_WARNINGS`. Der Code bleibt unverändert.
