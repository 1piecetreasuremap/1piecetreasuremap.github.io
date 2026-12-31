# lines.py: the spoken lines for any day's cards (src/data.json) -> lines.json. Wording turns with the date, so no two days in a row sound the same.
# Real facts only: names, prices, percent. No calls to action. Hard names: say_extra.json, then ../../weekly/names.json.
import json,os,re
from datetime import datetime
HERE=os.path.dirname(os.path.abspath(__file__));os.chdir(HERE)
D=json.load(open('src/data.json'));up=[c for c in D['cards'] if c['dir']=='up'];dn=[c for c in D['cards'] if c['dir']=='down']
try:DAY=datetime.strptime(D['now']+' 2028','%b %d %Y').timetuple().tm_yday
except ValueError:DAY=sum(map(ord,D['now']))
def pick(k,*a):return a[(DAY+k)%len(a)]                 # next day = the next wording, never the same twice in a row
N=json.load(open('../../weekly/names.json'))['say'];X=json.load(open('say_extra.json'))
one='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split();ten='x x twenty thirty forty fifty sixty seventy eighty ninety'.split()
def w(n):
    if n<20:return one[n]
    if n<100:return ten[n//10]+('-'+one[n%10] if n%10 else '')
    if n<1000:return w(n//100)+' hundred'+(' '+w(n%100) if n%100 else '')
    return w(n//1000)+' thousand'+(' '+w(n%1000) if n%1000 else '')
def usd(v):
    d,c=divmod(round(v*100),100)
    if d>=100:return w(round(v))+' dollars'
    if c==0:return w(d)+(' dollar' if d==1 else ' dollars')
    if d==0:return w(c)+' cents'
    return w(d)+' '+('oh '+one[c] if c<10 else w(c))
def full(v):
    d,q=divmod(round(v*100),100)
    return usd(v) if d>=100 or q==0 or d==0 else f"{w(d)} dollar{'s' if d!=1 else ''} and {w(q)} cent{'s' if q!=1 else ''}"
def say(c):
    n=re.sub(r'\s*\(.*?\)','',c['name']);n=re.sub(r'\s+-\s+.*','',n) if len(n)>26 else n
    n=n.strip()
    if n in X:return X[n]
    keep=[]                                             # a fixed name is parked, so a second fix never changes it again
    for k,v in {**N,**X}.items():
        def park(m,v=v):keep.append(v);return '\x01%d\x02'%(len(keep)-1)
        n=re.sub(r'(?<!\w)'+re.escape(k)+r'(?!\w)',park,n)
    n=re.sub(r'\b([A-Z])\.(?=[A-Z]\.|\s|$)',r'\1 ',n).replace('=','Equals').replace('&','and').replace(' - ',', ').replace('#','Number ').replace('/',' ')
    n=re.sub(r'\bLV(\d+)',r'Level \1',re.sub(r'\s+',' ',n)).strip()
    return re.sub('\x01(\\d+)\x02',lambda m:keep[int(m[1])],n)
p=lambda c:abs(round(c['pct']));u=lambda c:usd(c['now']);b=lambda c:usd(c['before']);cap=lambda s:s[:1].upper()+s[1:]
def grew(c):
    q=p(c);return 'more than tripled' if q>200 else 'tripled' if q==200 else 'more than doubled' if q>105 else 'doubled' if q>=98 else 'almost doubled' if q>=85 else f'up {w(q)} percent'
UP=[lambda c:f"{say(c)} {pick(0,'just woke up','breaks out of the stone','is the first to rise','opens the tomb','comes back to life')}. {cap(b(c))} yesterday. {cap(u(c))} today.",
    lambda c:pick(0,f"Deeper in, {say(c)}. {cap(b(c))}, now {u(c)}.",f"Behind that wall, {say(c)}. From {b(c)}, up to {u(c)}.",f"Next chamber, {say(c)}. {cap(b(c))}, now {u(c)}.",f"{say(c)} was waiting behind that wall. {cap(u(c))}, up from {b(c)}."),
    lambda c:pick(1,f"{say(c)}, {grew(c)}. {cap(full(c['now']))}.",f"Then {say(c)}. {cap(grew(c))}, to {u(c)}.",f"{say(c)} rises too. {cap(b(c))}, to {u(c)}."),
    lambda c:pick(2,f"And {say(c)} climbs to {u(c)}.",f"And {say(c)} wakes up, at {u(c)}.",f"Last one to rise, {say(c)}. {cap(full(c['now']))}.",f"And {say(c)}, up to {u(c)}.")]
DN=[lambda c:pick(0,f"{say(c)}. {cap(b(c))}, down to {u(c)}.",f"{say(c)} falls first. {cap(b(c))}, down to {u(c)}.",f"{say(c)} was {b(c)} yesterday. {cap(u(c))} now."),
    lambda c:f"{say(c)} {pick(1,'crumbles','cracks','breaks apart','falls')}, down to {u(c)}.",
    lambda c:f"{say(c)}, {pick(2,'buried at','down to','now only')} {u(c)}.",
    lambda c:pick(0,f"And {say(c)} goes back to sleep, at {u(c)}.",f"And {say(c)} turns to stone, at {u(c)}.",f"And {say(c)} stays buried, at {u(c)}.")]
rows=[UP[i](c) for i,c in enumerate(up)]+[pick(0,"But not everything down here survives.","But some of them do not survive.","And then the walls turn red.","But the tomb takes some of them back.")]+[DN[i](c) for i,c in enumerate(dn)]
# the Daily Planner's lines for today, blanks filled with the real cards and prices (weekly/reel_plan.py, 2026-12-31); none = the rows above
import sys;sys.path.insert(0,os.path.join(HERE,'..','..','weekly'));import reel_plan
nums=lambda c:(usd(c['now']),usd(c['before']),usd(abs(c['now']-c['before'])),reel_plan.move(c['pct'],w))
PLAN=reel_plan.reel('market-ygo')
if PLAN:
    a,turn,z=reel_plan.market_lines(PLAN,len(up),len(dn));f=lambda t,c:reel_plan.fill(t,say(c),*nums(c))
    rows=[f(t,c) for t,c in zip(a,up)]+[turn]+[f(t,c) for t,c in zip(z,dn)]
else:                                                   # mark where the name and the new price are said, so the card turns over right there
    def mark(r,c):
        for m,t in(('{p}',usd(c['now'])),('{p}',full(c['now'])),('{w}',say(c))):
            k=r.lower().rfind(t.lower())
            if k>=0 and m not in r:r=r[:k]+m+r[k:]
        return r
    rows=[mark(r,c) for r,c in zip(rows,up)]+[rows[len(up)]]+[mark(r,c) for r,c in zip(rows[len(up)+1:],dn)]
open('lines_from.txt','w').write('plan' if PLAN else 'own')
json.dump({'tomb':[dict(v='am_michael',s=1.05,say=r,show=re.sub(r'\{[wp]\}','',reel_plan.bare(r))) for r in rows]},open('lines.json','w'),indent=1,ensure_ascii=False)
print('\n'.join(rows))
