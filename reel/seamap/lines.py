# lines.py: the spoken lines for any day's One Piece cards (src/data.json) -> lines.json. Wording turns with the date, so no two days in a row sound the same.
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
    if d>=1000:return w(round(v))+' dollars'
    if c==0:return w(d)+(' dollar' if d==1 else ' dollars')
    if d==0:return w(c)+' cents'
    return w(d)+' '+('oh '+one[c] if c<10 else w(c))
def full(v):
    d,q=divmod(round(v*100),100)
    return usd(v) if d>=100 or q==0 or d==0 else f"{w(d)} dollar{'s' if d!=1 else ''} and {w(q)} cent{'s' if q!=1 else ''}"
def base(c):
    n=c['name']
    if n in X:return X[n]
    keep=[]                                             # a fixed name is parked, so a second fix never changes it again
    for k,v in sorted({**N,**X}.items(),key=lambda q:-len(q[0])):
        def park(m,v=v):keep.append(v);return '\x01%d\x02'%(len(keep)-1)
        n=re.sub(r'(?<!\w)'+re.escape(k)+r'(?!\w)',park,n)
    n=re.sub(r'\bMr\.\s*(\d+)',lambda m:'Mister '+w(int(m[1])),n);n=re.sub(r'\bMs\.\s*','Miss ',n);n=re.sub(r'\bVol\.\s*','Volume ',n)
    n=re.sub(r'\b(OP|ST|EB|PRB|P)-?(\d+)\b',lambda m:' '.join(m[1])+' '+w(int(m[2])),n)
    n=n.replace('.',' ').replace('!!','').replace('&',' and ').replace('"',' ').replace(' - ',', ').replace('#','Number ').replace('/',' ').replace('[',' ').replace(']',' ')
    n=re.sub(r'\s+',' ',n).strip()
    return re.sub('\x01(\\d+)\x02',lambda m:keep[int(m[1])],n)
ALL=up+dn
def say(c):                                             # two cards with the same name in one reel: the second one is "the other ..."
    n=base(c);before=[base(x) for x in ALL[:ALL.index(c)]]
    return ('the other ' if n in before else '')+n
p=lambda c:abs(round(c['pct']));u=lambda c:usd(c['now']);b=lambda c:usd(c['before'])
cap=lambda s:s if s[:1]=='[' else s[:1].upper()+s[1:]
UP=[lambda c:pick(0,f"Land ahead! {cap(say(c))}, up {w(p(c))} percent in one day. {cap(b(c))}, now {u(c)}.",f"First island, {say(c)}. Up {w(p(c))} percent, from {b(c)} to {u(c)}.",f"{cap(say(c))} is the biggest find today. {cap(b(c))} yesterday, {u(c)} now."),
    lambda c:pick(0,f"Next island, {say(c)}. {cap(b(c))} yesterday, {u(c)} today.",f"Past the volcano, {say(c)}. From {b(c)}, up to {u(c)}.",f"It gets hot here. {cap(say(c))}, {b(c)}, now {u(c)}."),
    lambda c:pick(0,f"Follow the light. It's {say(c)}, up to {u(c)}.",f"The lighthouse shows {say(c)}, now {u(c)}.",f"There's a light ahead. {cap(say(c))}, up to {u(c)}."),
    lambda c:pick(0,f"The big fort belongs to {say(c)}. {cap(u(c))}, up from {b(c)}.",f"Behind these walls, {say(c)}. {cap(b(c))}, now {u(c)}.",f"And {say(c)} holds the fort. {cap(u(c))}, up from {b(c)}.")]
MID=pick(0,"Careful now. A storm is coming.","But the weather is turning. Storm ahead.","And then the sky turns red.")
DN=[lambda c:pick(0,f"{cap(say(c))} goes under. {cap(b(c))}, down to {u(c)}.",f"{cap(say(c))} sinks first. {cap(b(c))}, down to {u(c)}.",f"{cap(say(c))} was {b(c)} yesterday. {cap(u(c))} now."),
    lambda c:pick(0,f"{cap(say(c))} hits the rocks, at {u(c)}.",f"{cap(say(c))} breaks on the rocks, down to {u(c)}.",f"The rocks got {say(c)}. Down to {u(c)}."),
    lambda c:pick(0,f"Down with the ship goes {say(c)}, at {u(c)}.",f"{cap(say(c))} sinks with the ship, down to {u(c)}.",f"This wreck took {say(c)} with it. Now {u(c)}.")]
LASTL=lambda c:pick(0,f"And {say(c)} meets the whirlpool. {cap(b(c))}, down to {u(c)}.",f"And the whirlpool takes {say(c)}. {cap(b(c))}, now {u(c)}.",f"Last one, {say(c)}, right in the whirlpool. {cap(b(c))}, down to {u(c)}.")
rows=[UP[i](c) for i,c in enumerate(up)]+[MID]+[DN[i](c) for i,c in enumerate(dn[:-1])]+[LASTL(dn[-1])]
# the Daily Planner's lines for today, blanks filled with the real cards and prices (weekly/reel_plan.py, 2026-12-31); none = the rows above
import sys;sys.path.insert(0,os.path.join(HERE,'..','..','weekly'));import reel_plan
nums=lambda c:(usd(c['now']),usd(c['before']),usd(abs(c['now']-c['before'])),reel_plan.move(c['pct'],w))
PLAN=reel_plan.reel('market-op')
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
json.dump({'map':[dict(v='am_puck',s=1.07,say=r,show=re.sub(r'\{[wp]\}','',reel_plan.bare(r))) for r in rows]},open('lines.json','w'),indent=1,ensure_ascii=False)
print('\n'.join(rows))
