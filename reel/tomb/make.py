"""Yu-Gi-Oh! Market Watch reel, TOMB look (owner, 2026-12-24: "just use this template from now on for the reels for the Yu-Gi-Oh!").
   python3 make.py <today.json> <raw.mp4>     started by ../render.mjs; any error here = render.mjs makes the old look instead and the watchdog tells.
Each step: card pictures (exact ones, upscaled) -> carved stones -> spoken lines -> voice -> video. Sound level and size are finished by ../finalize.mjs."""
import glob,io,json,os,re,shutil,subprocess,sys,time,urllib.request
HERE=os.path.dirname(os.path.abspath(__file__));src,out=map(os.path.abspath,sys.argv[1:3]);os.chdir(HERE)
T0=time.time();log=lambda *a:print('[tomb %3d s]'%(time.time()-T0),*a,flush=True)
run=lambda *a,**k:subprocess.run(list(a),check=True,**k)
LINUX=sys.platform=='linux'
SPOKEN_MAX=28.5   # seconds of speech, all lines together
try:import numpy,scipy  # noqa
except ImportError:run(sys.executable,'-m','pip','install','--quiet','numpy','scipy','pillow')
from PIL import Image
d=json.load(open(src));PER=4;up=sorted(d.get('up') or [],key=lambda c:-c['percent'])[:PER];dn=sorted(d.get('down') or [],key=lambda c:c['percent'])[:PER]
if not up or not dn:sys.exit('needs at least one riser and one drop')
for f in('public/cards','public/vo'):shutil.rmtree(f,ignore_errors=True);os.makedirs(f)
for f in glob.glob('public/stone/[0-9]*'):os.remove(f)
npm=None if os.path.isdir('node_modules') else subprocess.Popen(['npm','ci','--no-audit','--no-fund','--silent'])
RAR={'UTR':'Ultimate Rare','UR':'Ultra Rare','SR':'Super Rare','CR':"Collector's Rare",'QCR':'Quarter Century Secret Rare','PSR':'Prismatic Secret Rare'}
def get(u):return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read()
cards=[]
for way,rows in(('up',up),('down',dn)):
    for c in rows:
        best=None
        for u in([c['image']] if c.get('image') else [])+[f"https://tcgplayer-cdn.tcgplayer.com/product/{c['pid']}{s}" for s in('_in_1000x1000.jpg','_1000w.jpg')]:
            try:im=Image.open(io.BytesIO(get(u))).convert('RGB')
            except Exception:continue
            if not best or im.width>best.width:best=im
            if best.width>=600:break
        if not best:sys.exit('no picture for '+c['name'])
        r=best.width/best.height
        if not .62<r<.80:                               # a box or pack: whole picture on a dark card-shaped plate, never stretched
            h=round(best.width/.686) if r>.686 else best.height;w=round(h*.686);p=Image.new('RGB',(w,h),'#17100a');p.paste(best,((w-best.width)//2,(h-best.height)//2));best=p
        f=f"cards/{c['pid']}.jpg";best.save('public/'+f,quality=96)
        nm,_,ed=c['name'].partition(' · ')
        cards.append(dict(dir=way,name=re.sub(r'\s*\([^)]*\)?','',nm).strip(),rar=' · '.join(RAR.get(x,x) for x in re.findall(r'\(([^)]*)\)',nm)),ed=ed,number=c.get('number') or '',before=c['before'],now=c['now'],pct=c['percent'],pid=c['pid'],img=f))
sys.path.insert(0,os.path.join(HERE,'..','..','weekly'));import reel_plan
cards=reel_plan.moves(cards,reel_plan.ny_today(),'ygo',('stand','rise','left','right','drop','spin'),range(5))   # order, way in and reveal: new every day
json.dump(dict(cards=cards,then=d['then'],now=d['now']),open('src/data.json','w'),indent=1,ensure_ascii=False)
log(len(cards),'card pictures')
import card3d
done,failed=card3d.upscale_files(os.path.join(HERE,'public'),[c['img'] for c in cards],timeout=300);log('upscaled',done,failed)
small=[c['name'] for c in cards if Image.open('public/'+c['img']).width<600]
if small:log('small pictures:',small)
run(sys.executable,'carve.py');log('stones carved')
run(sys.executable,'lines.py');run(sys.executable,'say.py')
spoken=lambda:sum(x['dur'] for x in json.load(open('src/vo.json'))['tomb'])
if open('lines_from.txt').read()=='plan' and spoken()>SPOKEN_MAX:                 # longer = drawn longer, and GitHub stops the job at 60 min
    log('planned lines long:',round(spoken(),1),'s, said a little tighter');run(sys.executable,'say.py',env=dict(os.environ,TIGHT='1'))
    if spoken()>SPOKEN_MAX:
        log('still too long:',round(spoken(),1),'s, own wording instead')
        for f in('lines.py','say.py'):run(sys.executable,f,env=dict(os.environ,REEL_PLAN='0'))
log('voice made,',open('lines_from.txt').read(),'lines,',round(spoken(),1),'s')
if os.environ.get('VOICE_ONLY')=='1':sys.exit(0)
if npm and npm.wait():sys.exit('video tools did not install')
cpu=os.cpu_count() or 2
run('npx','remotion','render','src/index.ts','tomb',out,'--gl='+('swangle' if LINUX or os.environ.get('SOFT') else 'angle'),'--crf=14','--audio-bitrate=320k','--concurrency=%d'%(cpu if LINUX else 8),'--log=error','--timeout=120000')
log('video made')
