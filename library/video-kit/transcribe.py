#!/usr/bin/env python3
"""Word timings from a wav with faster-whisper. Usage: transcribe.py in.wav out.json ["script text as a spelling hint"]"""
import sys, json
from faster_whisper import WhisperModel
m = WhisperModel("small.en", device="cpu", compute_type="int8", cpu_threads=2)
segs, _ = m.transcribe(sys.argv[1], word_timestamps=True, language="en", beam_size=5,
                       initial_prompt=(sys.argv[3] if len(sys.argv) > 3 else None), condition_on_previous_text=False)
json.dump([[w.word.strip(), round(w.start, 3), round(w.end, 3)] for s in segs for w in s.words], open(sys.argv[2], "w"))
