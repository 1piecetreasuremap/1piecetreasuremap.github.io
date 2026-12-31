import json,os,sys
HERE=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(HERE,'..'))
import soundfile as sf
from kokoro_onnx import Kokoro
from vo_chain import finish
D=os.environ.get('VOICES') or os.path.join(HERE,'..','voices')+'/'  # render.mjs keeps the voice files there
k=Kokoro(D+'kokoro-v1.0.onnx',D+'voices-v1.0.bin')
import re
def ph(t):                                            # [Word](/sounds/) = say exactly these sounds; the rest is read normally
    o=[]
    for i,x in enumerate(re.split(r'\[[^\]]*\]\(/([^)]*)/\)',t)):
        if i%2:
            for a,b in dict(A='eɪ',I='aɪ',O='oʊ',W='aʊ',Y='ɔɪ').items():x=x.replace(a,b)
            o.append(x)
        elif x.strip():
            p=k.tokenizer.phonemize(x,'en-us').strip();o.append(p)
            m=re.search(r'([,.!?])\s*$',x)
            if m and not p.endswith(m[1]):o[-1]+=m[1]
    return re.sub(r'\s+([,.!?])',r'\1',' '.join(o))
def speak(t,v,s):
    return k.create(ph(t),voice=v,speed=s,lang='en-us',is_phonemes=True) if '](/' in t else k.create(t,voice=v,speed=s,lang='en-us')
import numpy as np
def trim(a,k=.012):                                   # no silence around a piece of a line
    x=np.where(np.abs(a)>k*np.max(np.abs(a)))[0];return a[max(0,x[0]-480):x[-1]+1200]
TIGHT=os.environ.get('TIGHT')=='1'                      # make.py: the lines came out too long
def line(l):                                          # |0.3| = pause, <0.95> = speed from here on, {w} / {p} = the name / the new price starts here
    out=[];marks={};T=0;base=l['s']*(1.05 if TIGHT else 1);sp=base;sr=24000
    for tok in re.split(r'(\|[\d.]+\||<[\d.]+>)',l['say']):
        if not tok.strip():continue
        if re.fullmatch(r'\|[\d.]+\|',tok):q=float(tok[1:-1])*(.6 if TIGHT else 1);out.append(np.zeros(int(q*sr)));T+=q;continue
        if re.fullmatch(r'<[\d.]+>',tok):sp=base*float(tok[1:-1]);continue
        clean=re.sub(r'\{[wp]\}','',tok).strip();here=[(m[1],len(re.sub(r'\{[wp]\}','',tok[:m.start()]))) for m in re.finditer(r'\{([wp])\}',tok)]
        if not re.search(r'[A-Za-z]',clean):
            for m,_ in here:marks[m]=T
            continue
        a,sr=speak(clean,l['v'],sp);a=trim(a);d=len(a)/sr
        for m,k in here:marks[m]=T+d*k/len(clean)
        out.append(a);T+=d
    return np.concatenate(out),sr,marks
L=json.load(open('lines.json'));out={}
for reel,ls in L.items():
    out[reel]=[]
    for i,l in enumerate(ls):
        a,sr,m=line(l)
        f=f'vo/{reel}-{i}.wav';y=finish(a,sr);sf.write('public/'+f,y,sr,subtype='PCM_16')
        out[reel].append(dict(file=f,dur=len(y)/sr,show=l['show'],v=l['v'],wake=m.get('w',0),price=m.get('p',len(y)/sr*.45),**({'card':l['card']} if 'card' in l else {})))
    print(reel,round(sum(x['dur'] for x in out[reel]),1),[round(x['dur'],1) for x in out[reel]])
json.dump(out,open('src/vo.json','w'),indent=1)
