#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Listening version 1.1.0 of "Der Monolith und das blaue Licht": the data of this package for
tools/qikvrt_essay_audio.py. Usage: hoerfassung.py VOICE.onnx WHISPER_DIR [draft] [CACHE_DIR]"""
import importlib.util, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CONFIG = dict(PACKAGE=HERE.parent, TEXT=HERE / "sprechtext.txt", SHELL=HERE / "hoerfassung-1.0.0.html", TITLE="Der Monolith und das blaue Licht", VERSION="1.1.0",
              # spellings of names the recogniser may choose although it heard the name (meant, heard)
              ACCEPTED_MORE={("clerk", "clark"), ("icecube", "ice cube"), ("tscherenkow", "tscherenkov"), ("tscherenkows", "tscherenkovs"), ("grafik", "graphik"), ("ilja", "ilya"),
                             ("clarkes", "clarks"), ("école", "ecole"), ("halzen", "halsen"), ("tycho", "tyco"), ("gammastrahlen", "gamastralen"),
                             ("eins vier neun", "einhundertneunundvierzig"), ("pawel", "pavel"), ("odyssee", "odisse"), ("tscherenkow", "scherenkow"), ("tscherenkow", "scherenkof"),
                             ("tamm", "tam"), ("vorigen", "vorrigen"), ("blaues licht", "blauslicht"), ("gammablitze", "gam ablitze"), ("planck", "plank"), ("hundert", "einhundert"), ("kubikkilometer", "kubikilometer"),
                             # a date as the recogniser writes it: "30. Dezember"
                             ("dreissigsten", "dreissig"), ("sechsten", "sechs"), ("zweiundzwanzigsten", "zweiundzwanzig"),
                             ("clarke", "clark"), ("monolithen", "monoliten"), ("kabelsträngen", "kabelstrengen"), ("hunderttausendfache", "einhunderttausend fache"),
                             ("raumzeit", "raumseit"), ("beweisprüfer", "beweishprüfer")})

if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("qikvrt_essay_audio", ROOT / "tools" / "qikvrt_essay_audio.py")
    tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(tool)
    draft = "draft" in sys.argv[3:]
    cache = next((pathlib.Path(a) for a in sys.argv[3:] if a != "draft"), None)
    sys.exit(tool.run(CONFIG, sys.argv[1], sys.argv[2], draft=draft, cache=cache))
