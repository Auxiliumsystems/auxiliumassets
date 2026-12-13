#!/usr/bin/env python3
"""Word timings from a 16 kHz mono 16-bit wav with faster-whisper. Usage: transcribe.py in.wav out.json ["script text as a spelling hint"]"""
import sys, json, wave
import numpy as np
from faster_whisper import WhisperModel
w = wave.open(sys.argv[1]); assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2, 'need 16 kHz mono 16-bit wav'
audio = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').astype(np.float32) / 32768.0
m = WhisperModel("small.en", device="cpu", compute_type="int8", cpu_threads=2)
segs, _ = m.transcribe(audio, word_timestamps=True, language="en", beam_size=5,
                       initial_prompt=(sys.argv[3] if len(sys.argv) > 3 else None), condition_on_previous_text=False)
json.dump([[x.word.strip(), round(x.start, 3), round(x.end, 3)] for s in segs for x in s.words], open(sys.argv[2], "w"))
