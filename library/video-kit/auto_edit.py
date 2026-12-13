#!/usr/bin/env python3
"""Auxilium presenter + footage: build the whole edit from a presenter video and its script.
Usage: python3 auto_edit.py job.json        (run in the folder that holds the presenter video and the cutaway clips)
job.json: { "out": "ig-r1-hook.mp4", "presenter": "p.mp4", "script": "the exact words spoken",
            "cutaways": ["broll-02-woman-on-sofa-phone.mp4", ...],      # in the order to use them (3-6 clips)
            "chip": "SATURDAY  23:26",   # optional small time/place label shown over the cutaways
            "label": "Presenter and footage are AI-generated",   # optional, stories only (they have no caption)
            "digits": true }             # show number words as digits in captions (default true)
What it does, so nothing is timed by hand:
1. Listens to the presenter video's own sound (faster-whisper) and gets the real start and end of every word.
2. Lines those timings up with the script, so captions show the script's exact spelling.
3. Builds the cut list: presenter to camera for the opening line and the closing line only; cutaways in between,
   each 1.3-3.4 s, changing between sentences. Cuts sit in the gaps between words.
4. Ends 0.5 s after the last word, then runs make_video.py, which checks sound and picture are the same length.
Set WHISPER_PY to the python that has faster-whisper (default /usr/bin/python3; it is installed there if missing)."""
import json, sys, subprocess, re, difflib, os
HERE = os.path.dirname(os.path.abspath(__file__)); J = json.load(open(sys.argv[1])); FPS = 25
snap = lambda t: round(t * FPS) / FPS
def probe(f): return float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f],capture_output=True,text=True).stdout.strip())
subprocess.run(['ffmpeg','-v','error','-y','-i',J['presenter'],'-vn','-ac','1','-ar','16000','-c:a','pcm_s16le','voice.tmp.wav'],check=True)
PYW = os.environ.get('WHISPER_PY','/usr/bin/python3')
if subprocess.run([PYW,'-c','import faster_whisper'],capture_output=True).returncode: subprocess.run([PYW,'-m','pip','install','-q','faster-whisper'])
subprocess.run([PYW,os.path.join(HERE,'transcribe.py'),'voice.tmp.wav','words.tmp.json',J['script']],check=True)
ww = json.load(open('words.tmp.json')); toks = J['script'].split()
NUM = {'one':'1','two':'2','three':'3','four':'4','five':'5','six':'6','seven':'7','eight':'8','nine':'9','ten':'10','eleven':'11','twelve':'12','thirteen':'13','fourteen':'14','fifteen':'15','sixteen':'16','seventeen':'17','eighteen':'18','nineteen':'19','twenty':'20','thirty':'30','forty':'40','fifty':'50','sixty':'60','seventy':'70','eighty':'80','ninety':'90'}
def num(core):
    c = core.lower()
    if c in NUM: return NUM[c]
    m = re.fullmatch(r'(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)-(one|two|three|four|five|six|seven|eight|nine)', c)
    return str(int(NUM[m.group(1)]) + int(NUM[m.group(2)])) if m else None
core = lambda t: re.sub(r"^[^\w\[]+|[^\w\]]+$", '', t)
def norm(t):
    c = core(t).strip('[]'); return num(c) or re.sub(r'[^a-z0-9]', '', c.lower())
a = [norm(t) for t in toks]; b = [norm(w[0]) for w in ww]
T = [None] * len(toks); hit = 0
ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
for tag, i1, i2, j1, j2 in ops:
    if tag == 'equal':
        for k in range(i2 - i1): T[i1 + k] = [ww[j1 + k][1], ww[j1 + k][2]]; hit += 1
for tag, i1, i2, j1, j2 in ops:                      # words whisper heard differently: share out the time between neighbours
    if tag == 'equal' or i2 == i1: continue
    t0 = ww[j1][1] if j2 > j1 else (T[i1 - 1][1] if i1 else 0.0)
    t1 = ww[j2 - 1][2] if j2 > j1 else (T[i2][0] if i2 < len(toks) and T[i2] else t0 + 0.3 * (i2 - i1))
    L = [max(2, len(toks[i])) for i in range(i1, i2)]; tot = sum(L); acc = 0
    for n, i in enumerate(range(i1, i2)):
        T[i] = [round(t0 + (t1 - t0) * acc / tot, 3), round(t0 + (t1 - t0) * (acc + L[n]) / tot, 3)]; acc += L[n]
assert hit >= 0.75 * len(toks), f'only {hit} of {len(toks)} script words were heard in the presenter audio: wrong script or wrong video?'
for i in range(1, len(T)): T[i][0] = max(T[i][0], T[i - 1][0] + 0.02)
def disp(t):
    if J.get('digits', True) and core(t).lower() not in ('one', 'two'):
        n = num(core(t))
        if n: return t.replace(core(t), n)
    return t
shown = [disp(t) for t in toks]
sents = []; cur = []
for i, t in enumerate(toks):
    cur.append(i)
    if re.search(r'[.?!:]["\'’”\]]*$', t): sents.append(cur); cur = []
if cur: sents.append(cur)
S0 = lambda s: T[s[0]][0]; E = lambda s: T[s[-1]][1]
cut = lambda x: snap((E(sents[x]) + S0(sents[x + 1])) / 2)        # the cut between sentence x and x+1
pdur = probe(J['presenter']); D = snap(T[-1][1] + 0.5)
n = len(sents); assert n >= 3, 'the script needs at least three sentences'
k = 0                                                              # opening: sentences 0..k to camera
while k < n - 3 and E(sents[k]) < 1.5 and E(sents[k + 1]) <= 3.3: k += 1
c = n - 1                                                          # closing: sentences c..end to camera
while c - 1 > k + 1 and (T[-1][1] - S0(sents[c])) < 1.4 and (T[-1][1] - S0(sents[c - 1])) <= 4.2: c -= 1
bounds = [cut(x) for x in range(k, c)]                             # candidate cut times through the middle
slots = [[bounds[i], bounds[i + 1]] for i in range(len(bounds) - 1)]
i = 0
while i < len(slots) - 1:                                          # merge short slots forward
    if slots[i][1] - slots[i][0] < 1.3: slots[i][1] = slots[i + 1][1]; del slots[i + 1]
    else: i += 1
if len(slots) > 1 and slots[-1][1] - slots[-1][0] < 1.3: slots[-2][1] = slots[-1][1]; slots.pop()
out = []
for s0, s1 in slots:                                               # split long slots at the biggest pause near the middle
    piece = [(s0, s1)]
    while piece and piece[-1][1] - piece[-1][0] > 3.4:
        p0, p1 = piece.pop(); best = None
        for i in range(len(T) - 1):
            g = (T[i][1] + T[i + 1][0]) / 2
            if p0 + 1.3 <= g <= p1 - 1.3:
                score = (T[i + 1][0] - T[i][1]) - 0.15 * abs(g - (p0 + min(2.6, (p1 - p0) / 2)))
                if best is None or score > best[0]: best = (score, snap(g))
        if not best: piece.append((p0, p1)); break
        piece += [(p0, best[1]), (best[1], p1)]
    out += piece
GAM = {'01': 1.35, '02': 1.1, '04': 1.15, '08': 1.25}; GAM.update(J.get('gamma', {}))
segs = [{'src': 'p', 'start': 0, 'end': bounds[0], 'zoom': 1.0}]; used = {}
for n_, (s0, s1) in enumerate(out):
    f = J['cutaways'][n_ % len(J['cutaways'])]; L = s1 - s0; cd = probe(f); u = used.get(f, 0); used[f] = u + 1
    inp = max(0.0, min(0.3 + 1.1 * u, cd - L - 0.08)); m = re.search(r'broll-(\d+)', f)
    sg = {'src': f, 'start': s0, 'end': s1, 'in': round(inp, 2)}
    if m and m.group(1) in GAM: sg['gamma'] = GAM[m.group(1)]
    segs.append(sg)
segs.append({'src': 'p', 'start': bounds[-1], 'end': D, 'zoom': 1.06})
emph = sorted({shown[s[-1]] for s in sents} | {w for w in shown if re.search(r'\d', w)} | set(J.get('emphasis', [])))
spec = {'out': J['out'], 'presenter': J['presenter'], 'caption_offset': 0, 'segments': segs,
        'words': [[shown[i], T[i][0], T[i][1]] for i in range(len(toks))], 'emphasis': emph}
if J.get('chip'): spec['chips'] = [{'text': J['chip'], 'start': bounds[0] + 0.04, 'end': bounds[-1] - 0.04}]
if J.get('label'): spec['label'] = J['label']
json.dump(spec, open('spec.json', 'w'), ensure_ascii=False, indent=1)
print(f"{J['out']}: {hit}/{len(toks)} words matched | presenter {pdur:.2f}s, edit {D:.2f}s | to camera 0-{bounds[0]:.2f} and {bounds[-1]:.2f}-{D:.2f} | cutaways " + ' '.join(f"{s['end']-s['start']:.1f}" for s in segs[1:-1]))
subprocess.run([sys.executable, os.path.join(HERE, 'make_video.py'), 'spec.json'], check=True)
