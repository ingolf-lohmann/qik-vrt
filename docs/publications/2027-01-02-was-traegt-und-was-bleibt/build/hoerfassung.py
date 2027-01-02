#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Listening version 1.0.0 of "Was trägt und was bleibt": the data of this package for
tools/qikvrt_essay_audio.py. Usage: hoerfassung.py VOICE.onnx WHISPER_DIR [draft] [CACHE_DIR]"""
import importlib.util, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CONFIG = dict(PACKAGE=HERE.parent, TEXT=HERE / "sprechtext.txt", SHELL=HERE / "hoerfassung-kopf.html", TITLE="Was trägt und was bleibt", VERSION="1.0.0", RETAKES=8,
              # spellings the recogniser may choose although it heard the word (meant, heard)
              ACCEPTED_MORE={("zweiter", "zwei"), ("erstens", "eins"), ("neunzehnten", "neunzehn"), ("euklid", "euclid"), ("tracey", "tracy"), ("hundert", "einhundert"), ("hundertsechs", "einhundertsechs"), ("hundertachtzig", "einhundertachtzig"), ("hundertsechsundzwanzigtausend", "einhundertsechsundzwanzigtausend"), ("paragrafen", "paragraphen"), ("philpot", "philpott"), ("eins eins zwei", "einhundertzwölf")})

if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("qikvrt_essay_audio", ROOT / "tools" / "qikvrt_essay_audio.py")
    tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(tool)
    draft = "draft" in sys.argv[3:]
    cache = next((pathlib.Path(a) for a in sys.argv[3:] if a != "draft"), None)
    sys.exit(tool.run(CONFIG, sys.argv[1], sys.argv[2], draft=draft, cache=cache))
