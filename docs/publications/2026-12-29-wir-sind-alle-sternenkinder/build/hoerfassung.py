#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Listening version 1.2.0 (1.1.0 with more retakes and a few respellings for the voice) of "Wir sind alle Sternenkinder": the data of this package for
tools/qikvrt_essay_audio.py. Usage: hoerfassung.py VOICE.onnx WHISPER_DIR [draft] [CACHE_DIR]"""
import importlib.util, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CONFIG = dict(PACKAGE=HERE.parent, TEXT=HERE / "sprechtext.txt", SHELL=HERE / "hoerfassung-1.0.0.html", TITLE="Wir sind alle Sternenkinder", VERSION="1.2.0", RETAKES=5,
              # spellings the recogniser may choose although it heard the word (meant, heard)
              ACCEPTED_MORE={("komik", "comic"), ("kilogramm", "kg"), ("clarke", "clark"), ("turing", "thuring"), ("turings", "thurings"), ("calcium", "kalzium"), ("scotts", "scots"),
                             ("kubricks", "kubriks"), ("kubricks", "kubrieks"), ("kubrick", "kubrik"), ("hal", "hall"), ("philip", "philipp"), ("turings", "tourings"),
                             ("nukleosynthese", "nucleosynthese"), ("causal", "kausal"), ("clair", "claire"), ("hoyle", "hoyl"), ("rafael", "raphael"), ("odyssee", "odise"),
                             # said as "Odyssee im Weltraum", which the voice can pronounce; the page keeps the author's word
                             ("weltraumodyssee", "odyssee im weltraum"), ("claude", "cloud"), ("alien", "eylien"), ("fiction", "fiktion"), ("mathematiker", "matematiker"), ("effect", "effekt"), ("causal set", "kausal sät"),
                             # a name that is not a word: the recogniser has no spelling for it
                             ("effect ack", "effekt ack"), ("effect ack", "effekt arc"), ("effect ack", "effekt ag"),
                             ("voight kampff test", "voidkampftest"), ("voight kampff test", "void kampftest"), ("voight kampff", "voidkampf"), ("voight kampff test", "voit kampf test")})

if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("qikvrt_essay_audio", ROOT / "tools" / "qikvrt_essay_audio.py")
    tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(tool)
    draft = "draft" in sys.argv[3:]
    cache = next((pathlib.Path(a) for a in sys.argv[3:] if a != "draft"), None)
    sys.exit(tool.run(CONFIG, sys.argv[1], sys.argv[2], draft=draft, cache=cache))
