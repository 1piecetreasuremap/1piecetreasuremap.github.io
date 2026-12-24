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
L=json.load(open('lines.json'));out={}
for reel,ls in L.items():
    out[reel]=[]
    for i,l in enumerate(ls):
        a,sr=speak(l['say'],l['v'],l['s'])
        f=f'vo/{reel}-{i}.wav';y=finish(a,sr);sf.write('public/'+f,y,sr,subtype='PCM_16')
        out[reel].append(dict(file=f,dur=len(y)/sr,show=l['show'],v=l['v'],**({'card':l['card']} if 'card' in l else {})))
    print(reel,round(sum(x['dur'] for x in out[reel]),1),[round(x['dur'],1) for x in out[reel]])
json.dump(out,open('src/vo.json','w'),indent=1)
