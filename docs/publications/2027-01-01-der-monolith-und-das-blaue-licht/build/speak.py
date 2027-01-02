#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
# Werkstattstand vom 01.01.2027: läuft nicht unverändert aus diesem Ordner (siehe README.md).
"""Reads build/tts.json aloud with Piper (voice Thorsten, CC0). Every paragraph is kept in build/cache, so a
changed text only costs the changed paragraphs. Usage: speak.py [first:last]  (a slice fills the cache only)."""
import hashlib, json, pathlib, sys, time, wave, warnings
warnings.simplefilter("ignore")
import numpy as np
from piper import PiperVoice, SynthesisConfig
here = pathlib.Path(__file__).resolve().parent
cache = here / "build/cache"; cache.mkdir(parents=True, exist_ok=True)
texts = json.loads((here / "build/tts.json").read_text(encoding="utf-8"))
span = slice(*(int(x) if x else None for x in sys.argv[1].split(":"))) if len(sys.argv) > 1 else slice(None)
voice = None
LENGTH, SILENCE, RATE = 1.07, 0.34, 22050

def spoken(text):
    global voice
    f = cache / (hashlib.sha256(f"{LENGTH}|{SILENCE}|{text}".encode()).hexdigest()[:24] + ".npy")
    if f.exists():
        return np.load(f), False
    if voice is None:
        voice = PiperVoice.load(str(here / "voice/de_DE-thorsten-high.onnx")); assert voice.config.sample_rate == RATE
    audio = np.concatenate([np.frombuffer(c.audio_int16_bytes, dtype=np.int16)
                            for c in voice.synthesize(text, syn_config=SynthesisConfig(length_scale=LENGTH, sentence_silence=SILENCE))])
    np.save(f, audio)
    return audio, True

quiet = lambda seconds: np.zeros(int(RATE * seconds), dtype=np.int16)
parts, made, started = [quiet(0.4)], 0, time.time()
for text in texts[span]:
    heading = text.startswith("## ")
    audio, new = spoken(text[3:] + "." if heading else text)
    made += new
    parts += ([quiet(0.7)] if heading else []) + [audio, quiet(0.85 if heading else 0.6)]
if len(sys.argv) > 1:
    print(f"slice {sys.argv[1]}: {made} paragraphs synthesised in {time.time() - started:.0f} s"); sys.exit(0)
audio = np.concatenate(parts)
with wave.open(str(here / "build/hoerfassung.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(audio.tobytes())
print(f"{len(audio) / RATE:.1f} s of audio from {len(texts)} paragraphs, {made} synthesised now, in {time.time() - started:.0f} s")
