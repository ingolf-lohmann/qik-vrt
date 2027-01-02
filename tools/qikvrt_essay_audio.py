#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Listening version of an essay package, shared by the packages (first written for "Der Geist und die
Lichtgeschwindigkeit", Owner 01.01.2027, 22:45 MEZ: the track could not be understood in places).

Speaks build/sprechtext.txt, encodes the track, and then hears the finished MP3 again, sentence by sentence, with an
offline recogniser. What the recogniser heard differently is written down, not averaged away. A sentence that is
not heard as meant is spoken again, up to RETAKES times, and the best take is kept, as in a studio.

Text markup: {{meant|spoken}}; headings start with "## ". Writes hoerfassung.mp3, hoerfassung.md, hoerfassung.html and
AUDIO_QC.json into the package. Nothing leaves the machine. A package calls run(config, voice, whisper, ...) from its
own build/; the config holds PACKAGE, TEXT, SHELL (the page of the previous version), TITLE, VERSION and ACCEPTED_MORE.

Needs: piper-tts with the voice de_DE-thorsten-high (CC0), sherpa-onnx with a Whisper model (turbo was used; the
folder holds <size>-encoder.int8.onnx, <size>-decoder.int8.onnx, <size>-tokens.txt), numpy, scipy, num2words, ffmpeg.
"""
from __future__ import annotations

import difflib
import hashlib
import html
import json
import os
import pathlib
import re
import subprocess
import tempfile
import wave

import numpy as np

# The check names the recogniser by the SHA-256 of its model files, so these files have to be the ones that hear the
# track. The cloud sandbox this tool was first run in loads rewritten copies of them instead, unless told not to
# (its own notice, read 02.01.2027; on twelve recordings both gave the same text in the same time). Elsewhere the
# variable means nothing.
os.environ["SANDBOX_SHERPA_ONNX_WHISPER_FILES"] = "0"
import sherpa_onnx  # noqa: E402
from num2words import num2words
from piper import PiperVoice, SynthesisConfig
from scipy.signal import resample_poly

PACKAGE = TEXT = SHELL = None      # set by run() from the package's config
TITLE = VERSION = ""
ACCEPTED_MORE: set = set()
RETAKES = 3
VAR = re.compile(r"\{\{(.*?)\|(.*?)\}\}")
meant = lambda s: VAR.sub(r"\1", s)
spoken = lambda s: VAR.sub(r"\2", s)
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ„{])(?![^{]*\}\})")       # never inside {{meant|spoken}}, never after a colon
SENTENCE_PAUSE, PARAGRAPH_PAUSE, BEFORE_HEADING, AFTER_HEADING = 0.42, 0.75, 0.9, 0.9
# What the recogniser writes differently although it heard the right word: spellings, not sounds (meant, heard).
ACCEPTED = {("davis", "davies"), ("hubble", "habel"), ("hubble", "huble"), ("hubble", "hubbel"), ("lineweaver", "leinweaver"), ("penzias", "pensias"),
            ("kilometer", "km"), ("neuneinhalb", "neunkommafünf"), ("grafik", "graphik"), ("grafiken", "graphiken"), ("erster", "eins"), ("ersten", "eins"),
            ("qik vrt", "qikvrt"), ("nachthimmel", "nacht himmel"), ("inferenzhorizont", "inferenz horizont")}


# "vierzehnhundertfünfzig" and "eintausendvierhundertfünfzig" are the same number: both are compared as the cardinal.
YEAR_FORMS = {num2words(n, lang="de", to="year").replace("ß", "ss"): num2words(n, lang="de").replace("ß", "ss") for n in range(1100, 2000)}


def words(text: str) -> list[str]:
    out = []
    text = text.replace("%", " Prozent ")          # the recogniser writes "61 %" where "einundsechzig Prozent" was said
    text = re.sub(r"\b(\d{1,2})[.:](\d{2}) Uhr\b", r"\1 Uhr \2", text)      # and "23.49 Uhr" for "dreiundzwanzig Uhr neunundvierzig"
    for token in re.findall(r"[0-9]+(?:[.,][0-9]+)?|[^\W\d_]+", text):
        if token[0].isdigit():
            parts = token.replace(".", "").split(",")
            try:
                number = int(parts[0])
                word = num2words(number, lang="de", to="year") if len(parts) == 1 and 1100 <= number <= 1999 else num2words(number, lang="de")
                if len(parts) > 1:
                    word += "komma" + "".join(num2words(int(d), lang="de") for d in parts[1])
            except (ValueError, NotImplementedError):
                word = token
            token = word
        token = token.lower().replace("ß", "ss")
        out.append(YEAR_FORMS.get(token, token))
    return out


def differences(meant_text: str, heard_text: str) -> list[tuple[str, str]]:
    a, b = words(meant_text), words(heard_text)
    if "".join(a) == "".join(b):
        return []
    found = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        pair = (" ".join(a[i1:i2]), " ".join(b[j1:j2]))
        if tag != "equal" and "".join(a[i1:i2]) != "".join(b[j1:j2]) and pair not in ACCEPTED:
            found.append(pair)
    return found


def run(config: dict, voice_path: pathlib.Path, whisper: pathlib.Path, length: float = 1.1, noise: float = 0.667, noise_w: float = 0.8,
        draft: bool = False, cache: pathlib.Path | None = None) -> int:
    """draft=True speaks and hears every sentence and reports what is still not heard as meant; it writes nothing
    into the package. With a cache folder the takes of a draft are reused by the final run."""
    globals().update(config)
    ACCEPTED.update(ACCEPTED_MORE)
    voice_path, whisper = pathlib.Path(voice_path), pathlib.Path(whisper)
    voice = PiperVoice.load(str(voice_path))
    rate = voice.config.sample_rate
    config_voice = SynthesisConfig(length_scale=length, noise_scale=noise, noise_w_scale=noise_w)
    quiet = lambda seconds: np.zeros(int(rate * seconds), dtype=np.int16)
    size = next(whisper.glob("*-encoder.int8.onnx")).name.split("-")[0]
    recogniser = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=str(whisper / f"{size}-encoder.int8.onnx"), decoder=str(whisper / f"{size}-decoder.int8.onnx"),
                                                            tokens=str(whisper / f"{size}-tokens.txt"), language="de", task="transcribe", num_threads=2)

    def hear(samples: np.ndarray) -> str:
        piece = resample_poly(samples.astype(np.float32) / 32768, 16000, rate).astype(np.float32)
        piece = np.concatenate([np.zeros(8000, dtype=np.float32), piece, np.zeros(24000, dtype=np.float32)])   # silence around it: a short sentence gets its full token budget
        stream = recogniser.create_stream(); stream.accept_waveform(16000, piece); recogniser.decode_stream(stream)
        return stream.result.text.strip()

    def take(sentence: str) -> tuple[np.ndarray, int, int]:
        """Speak a sentence; if it is not heard as meant, speak it again and keep the best take."""
        kept = None if cache is None else pathlib.Path(cache) / (hashlib.sha256(f"{length}|{noise}|{noise_w}|{sentence}".encode()).hexdigest()[:32] + ".npz")
        if kept is not None and kept.exists():
            saved = np.load(kept)
            return saved["audio"], int(saved["takes"]), int(saved["bad"])
        best, best_bad, takes = None, None, 0
        for _ in range(1 + RETAKES):
            takes += 1
            audio = np.concatenate([np.frombuffer(c.audio_int16_bytes, dtype=np.int16) for c in voice.synthesize(spoken(sentence), syn_config=config_voice)])
            bad = sum(max(1, len(x.split())) for x, _ in differences(meant(sentence), hear(audio)))
            if best is None or bad < best_bad:
                best, best_bad = audio, bad
            if bad == 0:
                break
        if kept is not None:
            kept.parent.mkdir(parents=True, exist_ok=True)
            np.savez(kept, audio=best, takes=takes, bad=best_bad)
        return best, takes, best_bad
    parts, rows, at = [quiet(0.5)], [], 0.5
    blocks = [b.strip() for b in TEXT.read_text(encoding="utf-8").split("\n\n") if b.strip() and not b.startswith("#!")]
    for block in blocks:
        heading = block.startswith("## ")
        if heading:
            block = block[3:].rstrip(".") + "."
            parts.append(quiet(BEFORE_HEADING)); at += BEFORE_HEADING
        for sentence in SENTENCE.split(block):
            audio, takes, still = take(sentence)
            rows.append({"at_seconds": round(at, 2), "seconds": round(len(audio) / rate, 2), "meant": meant(sentence), "spoken": spoken(sentence), "takes": takes})
            if draft and still:
                print(f"DRAFT @{at:7.1f}s takes {takes} still {still}: {spoken(sentence)}", flush=True)
            parts += [audio, quiet(SENTENCE_PAUSE)]; at += len(audio) / rate + SENTENCE_PAUSE
        extra = (AFTER_HEADING if heading else PARAGRAPH_PAUSE) - SENTENCE_PAUSE
        parts.append(quiet(extra)); at += extra
    track = np.concatenate(parts)
    if draft:
        print(f"draft: {len(track) / rate:.1f} s, {len(rows)} sentences, spoken more than once {sum(1 for r in rows if r['takes'] > 1)}")
        return 0
    mp3 = PACKAGE / "hoerfassung.mp3"
    with tempfile.TemporaryDirectory() as folder:
        wav = pathlib.Path(folder) / "track.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(track.tobytes())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", "96k", "-ac", "1", "-map_metadata", "-1",
                        "-fflags", "+bitexact", "-flags:a", "+bitexact", "-id3v2_version", "0", "-write_xing", "0", str(mp3)], check=True)
    # --- hear the finished file again: every sentence, cut at the places where it was put
    decoded = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
                                           capture_output=True, check=True).stdout, dtype=np.int16)
    shift = 1105            # samples the MP3 decoder delays the signal (LAME encoder delay plus decoder delay at this rate); the pauses absorb the rest
    report, differing, total = [], 0, 0
    for row in rows:
        a = max(0, int((row["at_seconds"] - 0.3) * rate) + shift); b = int((row["at_seconds"] + row["seconds"] + 0.3) * rate) + shift
        row["heard"] = hear(decoded[a:b])
        found = differences(row["meant"], row["heard"])
        total += len(words(row["meant"])); differing += sum(max(1, len(x.split())) for x, _ in found)
        if found:
            report.append({"at_seconds": row["at_seconds"], "meant": row["meant"], "heard": row["heard"], "differs": [{"meant": x, "heard": y} for x, y in found]})
    seconds = len(decoded) / rate
    minutes = round(seconds / 60)
    # --- the text as it was put before the voice, and the page to read along
    (PACKAGE / "hoerfassung.md").write_text(
        f"# {TITLE} – Sprechtext der Hörfassung\n\n"
        "Dies ist der Text, wie er der Sprachsynthese vorgelegt wurde: Zahlen sind ausgeschrieben, einige Namen stehen in Lautschrift, damit die Stimme sie richtig spricht. "
        f"Die Lesefassung steht in `index.html` und im PDF. Fassung {VERSION}: neu gesprochen, jeder Satz maschinell zurückgehört (`AUDIO_QC.json`).\n\n"
        + "\n\n".join(spoken(b) for b in blocks) + "\n", encoding="utf-8")
    page = pathlib.Path(SHELL).read_text(encoding="utf-8")
    head, rest = page.split("<main>", 1)
    player = rest[:rest.index("</div>") + 6]
    player = re.sub(r"rund \d+ Minuten", f"rund {minutes} Minuten", player, count=1)
    body = []
    for block in blocks[1:]:                       # the first block is the title, which the page shows as its heading
        body.append(f"<h2>{html.escape(meant(block[3:]), quote=False)}</h2>" if block.startswith("## ") else f"<p>{html.escape(meant(block), quote=False)}</p>")
    (PACKAGE / "hoerfassung.html").write_text(head + "<main>" + player + "\n" + "\n".join(body) + "\n</main>\n</body>\n</html>\n", encoding="utf-8")
    qc = {"schema": "qikvrt_publication_audio_qc_v1", "revision": VERSION,
          "subject": {"mp3_sha256": hashlib.sha256(mp3.read_bytes()).hexdigest(), "spoken_text_sha256": hashlib.sha256((PACKAGE / "hoerfassung.md").read_bytes()).hexdigest(),
                      "seconds": round(seconds, 1)},
          "voice": {"model": voice_path.name, "sha256": hashlib.sha256(voice_path.read_bytes()).hexdigest(), "length_scale": length, "noise_scale": noise, "noise_w_scale": noise_w,
                    "retakes_allowed": RETAKES, "sentences_spoken_more_than_once": sum(1 for r in rows if r["takes"] > 1),
                    "pauses_seconds": {"sentence": SENTENCE_PAUSE, "paragraph": PARAGRAPH_PAUSE, "before_heading": BEFORE_HEADING, "after_heading": AFTER_HEADING}},
          "recogniser": {"model": f"Whisper {size} multilingual, int8, via sherpa-onnx " + sherpa_onnx.__version__,
                         "source": f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-{size}.tar.bz2",
                         "encoder_sha256": hashlib.sha256((whisper / f"{size}-encoder.int8.onnx").read_bytes()).hexdigest(),
                         "decoder_sha256": hashlib.sha256((whisper / f"{size}-decoder.int8.onnx").read_bytes()).hexdigest(),
                         "files_loaded": "die hier genannten Dateien; die Ersatzkopien der Sandbox waren abgeschaltet (SANDBOX_SHERPA_ONNX_WHISPER_FILES=0)",
                         "why_this_one": "Mit dem im Repository festgeschriebenen Whisper small wich an 22 schwierigen Sätzen jedes zehnte Wort ab, bei sechs verschiedenen Stimmen gleich; "
                                         "mit Whisper turbo an denselben Aufnahmen jedes fünfundzwanzigste. Das kleine Modell misst also vor allem sich selbst."},
          "coverage": {"sentences": len(rows), "sentences_heard": sum(1 for r in rows if "heard" in r), "words": total},
          "result": {"sentences_with_a_difference": len(report), "differing_words": differing, "differing_words_percent": round(100 * differing / total, 2), "differences": report},
          "accepted_spellings": sorted(f"{m} = {h}" for m, h in ACCEPTED),
          "not_established": ["Gehört hat eine Maschine, kein Mensch. Eine Abweichung zeigt, wo die Erkennung etwas anderes schrieb; ob ein Mensch die Stelle versteht, entscheidet erst das Ohr.",
                              "Keine Aussage über Betonung, Sprechmelodie oder Hörgenuss."]}
    (PACKAGE / "AUDIO_QC.json").write_text(json.dumps(qc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for entry in report:
        print(f"@{entry['at_seconds']:6.1f}s " + "; ".join(f"[{d['meant']}] -> [{d['heard']}]" for d in entry["differs"]))
    print(f"{seconds:.1f} s, {len(rows)} sentences, {total} words, differing {differing} ({100 * differing / total:.2f} %), minutes {minutes}")
    return 0

