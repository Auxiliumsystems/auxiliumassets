#!/usr/bin/env python3
"""Auxilium presenter + footage reel builder (approved format, 13 Dec 2026).
Usage: python3 make_video.py spec.json
The presenter video keeps its own clock: frame N of the presenter file is frame N of the edit, and the
final audio is the presenter file's own audio, so voice and lips cannot drift. Everything runs at 25 fps.
spec.json:
{ "out": "reel.mp4", "presenter": "p.mp4", "caption_offset": 0.02,
  "segments": [ {"src":"p","start":0,"end":1.72,"zoom":1.07},
                {"src":"broll-01.mp4","start":1.72,"end":4.6,"in":1.6,"gamma":1.35}, ... ],
  "words": [["Quick",0.21,0.47], ...],          # display text (add punctuation), start, end in seconds
  "emphasis": ["owners.","closed."],            # tokens drawn in teal
  "chips": [{"text":"SUNDAY  21:50","start":1.76,"end":9.76}],
  "label": "Presenter and footage are AI-generated" }   # optional, small, bottom-left: stories only
Rules: segments are contiguous, start at 0, "p" segments show the presenter, the last segment should be "p".
The last segment must end 0.3-0.6 s after the last word. The presenter picture is static (no added camera movement).
Keep every "p" segment to about 3 seconds or less; zoom 1.0-1.12 only (no big punch-in: it makes the mouth the whole screen)."""
import json, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont
S=json.load(open(sys.argv[1])); W,H,FPS=1080,1920,25
fr=lambda t: int(round(t*FPS))
SEG=[dict(s, f0=fr(s['start']), f1=fr(s['end'])) for s in S['segments']]
assert SEG[0]['f0']==0 and all(a['f1']==b['f0'] for a,b in zip(SEG,SEG[1:])), 'segments must be contiguous from 0'
NF=SEG[-1]['f1']; D=NF/FPS; OFF=S.get('caption_offset',0.02)
TEAL=(46,230,197); WHITE=(255,255,255)
B=lambda s: ImageFont.truetype('fonts/Poppins-Bold.ttf',s); M=lambda s: ImageFont.truetype('fonts/Poppins-Medium.ttf',s)
_d=ImageDraw.Draw(Image.new('RGBA',(8,8))); ease=lambda x: 1-(1-max(0,min(1,x)))**3
EMPH={e.lower() for e in S.get('emphasis',[])}
# ---- captions: group words into chunks (new chunk on a pause or after 4 words), wrap to at most 2 lines
words=[(w[0],float(w[1]),float(w[2])) for w in S['words']]; chunks=[]; cur=[]
for i,w in enumerate(words):
    if cur and (w[1]-cur[-1][2]>0.26 or len(cur)>=4 or cur[-1][0][-1:] in '.?!'): chunks.append(cur); cur=[]
    cur.append(w)
if cur: chunks.append(cur)
CH=[]
for i,c in enumerate(chunks):
    end=min(chunks[i+1][0][1]-0.04, c[-1][2]+0.9) if i+1<len(chunks) else D
    size=118
    while True:
        f=B(size); lines=[[]]
        for w in c:
            if lines[-1] and _d.textlength(' '.join(x[0] for x in lines[-1]+[w]),font=f)>900: lines.append([])
            lines[-1].append(w)
        if len(lines)<=2 and max(_d.textlength(' '.join(x[0] for x in l),font=f) for l in lines)<=940: break
        size-=6
    CH.append((c[0][1]-0.06,end,lines,size))
def caption(d,t):
    t-=OFF
    for s,e,lines,size in CH:
        if s<=t<e:
            f=B(size); lh=int(size*1.14); y0=1290-lh*len(lines)//2; k=ease((t-s)/0.12); sp=d.textlength(' ',font=f)
            for i,l in enumerate(lines):
                x=(W-d.textlength(' '.join(w[0] for w in l),font=f))/2; y=y0+i*lh
                for tok,ts,_ in l:
                    if t>=ts-0.03:
                        pop=ease((t-ts+0.03)/0.12); a=int(255*k); col=TEAL if tok.lower() in EMPH else WHITE
                        d.text((x,y-(1-pop)*16),tok,font=f,fill=col+(a,),stroke_width=9,stroke_fill=(6,12,26,int(a*0.9)))
                    x+=d.textlength(tok,font=f)+sp
            return
def chips(d,t):
    for c in S.get('chips',[]):
        s,e,text=c['start'],c['end'],c['text']
        if s<=t<e:
            k=ease((t-s)/0.3)*ease((e-t)/0.2); f=M(40); x,y=70,250
            tw=sum(d.textlength(ch,font=f)+6 for ch in text)
            d.rounded_rectangle((x-4,y-4,x+tw+84,y+74),radius=37,fill=(8,16,34,int(175*k)))
            if int(t*2)%2==0: d.ellipse((x+22,y+24,x+44,y+46),fill=(255,70,70,int(255*k)))
            xx=x+64
            for ch in text[:max(1,int(len(text)*ease((t-s)/0.5)))]:
                d.text((xx,y+8),ch,font=f,fill=(255,255,255,int(255*k))); xx+=d.textlength(ch,font=f)+6
def label(d):
    if S.get('label'): d.text((70,1452),S['label'],font=M(24),fill=(255,255,255,150),stroke_width=2,stroke_fill=(6,12,26,110))
def overlay(i):
    t=i/FPS; img=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(img); chips(d,t); label(d); caption(d,t); a=0
    for s in SEG[1:]:
        if 0<=i-s['f0']<3: a=max(a,int(120*(1-(i-s['f0'])/3)))
    if a: img=Image.alpha_composite(img,Image.new('RGBA',(W,H),(255,255,255,a)))
    if t>D-0.45: img=Image.alpha_composite(img,Image.new('RGBA',(W,H),(0,0,0,int(255*(1-(D-t)/0.45)))))
    return img
# ---- music bed generated from the cut list
def music():
    sr=48000; n=int(sr*D); t=np.arange(n)/sr; rng=np.random.default_rng(3); x=np.zeros(n)
    env=lambda a,b: np.clip((t-a)/0.6,0,1)*np.clip((b-t)/0.8,0,1)
    for i,f in enumerate([73.42,110.0,146.83,174.61]):
        for h,g in ((1,1.0),(2,0.35),(3,0.15)): x+=0.125*g*np.sin(2*np.pi*f*h*t*(1+0.0015*np.sin(2*np.pi*0.21*t+i))+i*1.3)*env(0,D)
    def add(sig,at):
        i=int(at*sr); m=min(len(sig),n-i)
        if i>=0 and m>0: x[i:i+m]+=sig[:m]
    tt=np.arange(int(0.45*sr))/sr; kick=np.sin(2*np.pi*(48+60*np.exp(-tt*28))*tt)*np.exp(-tt*9)
    noise=np.convolve(rng.standard_normal(n),np.ones(64)/64,'same')*6
    for s in SEG:
        a,b=s['f0']/FPS,s['f1']/FPS
        if s['src']!='p':
            for bt in np.arange(a+0.1,b-0.4,1.0): add(kick*0.5,bt); add(kick*0.28,bt+0.22)
        if a>0: x+=noise*np.where(t<a,np.clip((t-(a-0.5))/0.5,0,1)**2.5,np.clip(1-(t-a)/0.22,0,1)**2)*(0.5 if s['src']=='p' else 0.3)
    t2=np.arange(int(2.0*sr))/sr; hit=np.sin(2*np.pi*(36+30*np.exp(-t2*10))*t2)*np.exp(-t2*1.9)
    ps=[s for s in SEG[1:] if s['src']=='p']
    if ps: add(hit*0.8,ps[0]['f0']/FPS)
    add(hit*0.9,words[-1][1])
    x*=np.clip((D-t)/1.0,0,1); x/=np.max(np.abs(x))*1.15
    w=wave.open('music.tmp.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((x*32767).astype('<i2').tobytes()); w.close()
# ---- picture
np_=sum(1 for s in SEG if s['src']=='p'); ins=['-i',S['presenter']]
fc=[f"[0:v]fps={FPS}:start_time=0,scale={W}:{H}:flags=lanczos,tpad=stop_mode=clone:stop_duration=3,split={np_}"+''.join(f'[p{i}]' for i in range(np_))]; pi=0; bi=1; lab=[]
for j,s in enumerate(SEG):
    if s['src']=='p':
        z=s.get('zoom',1.07); cw,ch=int(1080/z)//2*2,int(1920/z)//2*2
        fc.append(f"[p{pi}]trim=start_frame={s['f0']}:end_frame={s['f1']},setpts=PTS-STARTPTS,crop={cw}:{ch}:{(1080-cw)//2}:{int((1920-ch)*0.28)},scale={W}:{H}:flags=lanczos,setsar=1[v{j}]"); pi+=1
    else:
        ins+=['-ss',f"{s.get('in',0):.3f}",'-i',s['src']]; g=f"eq=gamma={s['gamma']}," if s.get('gamma') else ''
        fc.append(f"[{bi}:v]fps={FPS},{g}scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},tpad=stop_mode=clone:stop_duration=3,trim=end_frame={s['f1']-s['f0']},setpts=PTS-STARTPTS,setsar=1[v{j}]"); bi+=1
    lab.append(f'[v{j}]')
fc.append(''.join(lab)+f"concat=n={len(SEG)}:v=1:a=0,eq=contrast=1.06:saturation=1.06,vignette=PI/7,format=yuv420p[v]")
subprocess.run(['ffmpeg','-v','error','-y',*ins,'-filter_complex',';'.join(fc),'-map','[v]','-an','-r',str(FPS),'-c:v','libx264','-crf','16','-preset','veryfast','picture.tmp.mp4'],check=True)
ff=subprocess.Popen(['ffmpeg','-v','error','-y','-i','picture.tmp.mp4','-f','rawvideo','-pix_fmt','rgba','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-filter_complex','[0:v][1:v]overlay=shortest=1:format=auto,format=yuv420p[v]','-map','[v]','-c:v','libx264','-crf','20','-maxrate','7M','-bufsize','14M','-preset','medium','graded.tmp.mp4'],stdin=subprocess.PIPE)
for i in range(NF): ff.stdin.write(overlay(i).tobytes())
ff.stdin.close(); assert ff.wait()==0
music()
subprocess.run(['ffmpeg','-v','error','-y','-i','graded.tmp.mp4','-i',S['presenter'],'-i','music.tmp.wav','-filter_complex',
 "[1:a]aresample=48000,aformat=channel_layouts=stereo,apad,asplit=2[voice][key];[2:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.4,apad[bed];[bed][key]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=300[duck];[voice][duck]amix=inputs=2:duration=shortest:normalize=0,apad=pad_dur=5,loudnorm=I=-16:TP=-1.5:LRA=11[mix]",
 '-map','0:v:0','-map','[mix]','-c:v','copy','-c:a','aac','-b:a','192k','-ar','48000','-t',f'{D:.3f}','-movflags','+faststart','out.tmp.mp4'],check=True)
pr=lambda st: float(subprocess.run(['ffprobe','-v','error','-select_streams',st,'-show_entries','stream=duration','-of','csv=p=0','out.tmp.mp4'],capture_output=True,text=True).stdout.strip())
assert abs(pr('a:0')-D)<0.06 and abs(pr('v:0')-D)<0.06, f'audio {pr("a:0")} / video {pr("v:0")} do not match {D}: the end of the voice would be cut'
assert D>=words[-1][2]+0.25, 'the last segment must end at least 0.25 s after the last word ends'
subprocess.run(['mv','out.tmp.mp4',S['out']],check=True); print('built',S['out'],'frames',NF,'seconds',D)
