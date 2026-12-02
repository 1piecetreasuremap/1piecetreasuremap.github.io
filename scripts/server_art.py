"""Picture designs for the server itself: channel banners and wanted posters.

Original pirate art only (no cards or characters), in the same sea, sand and gold look as the map site.
"""
import render
from render import esc, FONTS

BANNER = (1600, 560)
POSTER = (900, 1260)

# channel key: (title, line, icon)
BANNERS = {
    "welcome": ("Welcome", "Your home for One Piece TCG news, local stores and simulators.", "anchor"),
    "rules": ("Rules", "Read before you set sail. Keep the crew kind and safe.", "scroll"),
    "general": ("General", "Chat with the crew about anything One Piece.", "wheel"),
    "pulls": ("Pulls & Collection", "Show off your best pulls and your collection.", "chest"),
    "trading": ("Trading", "Find trades with the crew. Trade at your own risk.", "coins"),
    "lobby": ("Player Lobby", "Looking for a match? Find your next opponent here.", "spyglass"),
    "bounty": ("Bounty Board", "Chat with the crew and watch your bounty grow.", "compass"),
}

STYLE = """
@font-face { font-family: Rye; src: url("file://%(f)s/Rye-Regular.ttf"); }
@font-face { font-family: Kreon; src: url("file://%(f)s/Kreon.ttf"); font-weight: 300 700; }
* { box-sizing: border-box; margin: 0; }
html, body { width: %(w)dpx; height: %(h)dpx; overflow: hidden; }
body { position: relative; font-family: Kreon, serif; }
.grain { position: absolute; inset: 0; opacity: .32; mix-blend-mode: overlay;
  background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='300' height='300'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='3'/></filter><rect width='300' height='300' filter='url(%%23n)'/></svg>"); }
.paper { background: #e9d3a4 url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='400' height='400'><filter id='p'><feTurbulence type='fractalNoise' baseFrequency='.035' numOctaves='5'/><feColorMatrix values='0 0 0 0 .45  0 0 0 0 .3  0 0 0 0 .12  0 0 0 .55 0'/></filter><rect width='400' height='400' filter='url(%%23p)'/></svg>"); }
.gold { background: linear-gradient(180deg, #fff3c4 0%%, #f6cf62 38%%, #c58a22 62%%, #f9dc84 100%%);
  -webkit-background-clip: text; color: transparent; filter: drop-shadow(0 5px 0 #3a1f08) drop-shadow(0 14px 22px rgba(0,0,0,.6)); }
"""

# Simple line icons drawn for this project, in gold.
ICONS = {
    "anchor": "<circle cx='100' cy='34' r='16'/><path d='M100 50v128M62 82h76M28 120c8 44 38 62 72 62s64-18 72-62'/><path d='M14 132l14-14 14 14M158 132l14-14 14 14'/>",
    "scroll": "<path d='M46 30h108a18 18 0 0 1 0 36H46'/><path d='M46 30a18 18 0 0 0 0 36v104a18 18 0 0 0 18 18h104'/><path d='M154 66v104a18 18 0 0 1-18 18'/><path d='M74 96h56M74 122h56M74 148h36'/>",
    "wheel": "<circle cx='100' cy='100' r='58'/><circle cx='100' cy='100' r='16'/><path d='M100 10v62M100 128v62M10 100h62M128 100h62M36 36l44 44M120 120l44 44M164 36l-44 44M80 120l-44 44'/>",
    "chest": "<path d='M26 92h148v88H26z'/><path d='M26 92c0-40 24-62 74-62s74 22 74 62'/><path d='M26 120h148M88 112h24v30H88z'/><path d='M60 34v58M140 34v58'/>",
    "coins": "<ellipse cx='78' cy='150' rx='52' ry='18'/><path d='M26 150v-22c0 10 23 18 52 18s52-8 52-18v22'/><path d='M26 128v-22c0 10 23 18 52 18s52-8 52-18v22'/><ellipse cx='78' cy='106' rx='52' ry='18'/><circle cx='138' cy='72' r='40'/><path d='M138 52v40M126 60h18a8 8 0 0 1 0 16h-14a8 8 0 0 0 0 16h18'/>",
    "spyglass": "<path d='M30 150l118-80M44 170l118-80'/><path d='M30 150l14 20M148 70l14 20M94 112l14 20'/><circle cx='168' cy='60' r='12'/>",
    "compass": "<circle cx='100' cy='100' r='72'/><circle cx='100' cy='100' r='60' stroke-dasharray='4 8'/><path d='M100 18l14 82-14 82-14-82zM18 100l82-14 82 14-82 14z'/>",
}


def _doc(size, body):
    return ("<!doctype html><html><head><meta charset='utf-8'><style>"
            + STYLE % {"f": FONTS, "w": size[0], "h": size[1]} + "</style></head><body>" + body + "</body></html>")


def banner_html(key):
    title, line, icon = BANNERS[key]
    w, h = BANNER
    body = """
<div style='position:absolute;inset:0;background:radial-gradient(110%% 120%% at 30%% 40%%,#135468 0%%,#0a3343 45%%,#04141c 100%%)'></div>
<div style='position:absolute;inset:0;opacity:.16;background:repeating-linear-gradient(176deg,transparent 0 46px,rgba(220,241,234,.55) 46px 48px,transparent 48px 96px)'></div>
<svg style='position:absolute;inset:0' width='%(w)d' height='%(h)d'>
  <g fill='#f2d9a2' fill-opacity='.08' stroke='#f2d9a2' stroke-opacity='.22' stroke-width='2'>
    <path d='M1010 520c20-60 90-70 130-40s110 10 150-20 110-10 120 60z'/>
    <path d='M760 60c40-30 110-20 130 10s-20 60-70 56-110-36-60-66z'/>
    <path d='M1420 120c30-24 90-10 96 26s-40 50-80 40-46-46-16-66z'/>
  </g>
  <g transform='translate(1040 300) rotate(-12)' stroke='#f2d9a2' stroke-opacity='.10' fill='none' stroke-width='3'>
    <circle r='230'/><circle r='190' stroke-dasharray='3 10'/>
    <path d='M0-250L22 0 0 250-22 0zM-250 0L0-22 250 0 0 22z' fill='#f2d9a2' fill-opacity='.05'/>
  </g>
  <path d='M980 505 C 1060 470, 1100 520, 1170 480' fill='none' stroke='#f2d9a2' stroke-opacity='.45' stroke-width='4' stroke-dasharray='12 12'/>
  <g stroke='#c4231f' stroke-width='9' stroke-linecap='round'><path d='M1172 462l26 26M1198 462l-26 26'/></g>
</svg>
<div style='position:absolute;right:70px;top:50%%;width:420px;height:420px;margin-top:-210px;border-radius:50%%;
  background:radial-gradient(circle,rgba(242,187,69,.22),transparent 65%%)'></div>
<svg style='position:absolute;right:120px;top:50%%;margin-top:-160px;filter:drop-shadow(0 6px 0 #3a1f08) drop-shadow(0 16px 26px rgba(0,0,0,.6))'
  width='320' height='320' viewBox='0 0 200 200' fill='none' stroke='#f2bb45' stroke-width='7' stroke-linecap='round' stroke-linejoin='round'>%(art)s</svg>
<div class='grain'></div>
<div style='position:absolute;inset:16px;border-radius:16px;padding:4px;background:linear-gradient(135deg,#fbe7a0,#c8902e 30%%,#fff1bf 50%%,#b07a22 72%%,#f4d27a);
  -webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;mask-composite:exclude'></div>
<div style='position:absolute;inset:30px;border-radius:10px;border:1.5px solid rgba(244,210,122,.5)'></div>
<div style='position:absolute;left:96px;top:0;bottom:0;right:470px;display:flex;flex-direction:column;justify-content:center'>
  <div style='font:700 26px Kreon;letter-spacing:9px;color:#f2d9a2;opacity:.85'>ONE PIECE STORE MAP</div>
  <div class='gold' style='font:400 %(size)dpx/1.02 Rye;margin-top:14px;white-space:nowrap'>%(title)s</div>
  <div style='font:600 32px/1.3 Kreon;color:#dcf1ea;margin-top:22px;max-width:960px;text-shadow:0 2px 10px rgba(0,0,0,.6)'>%(line)s</div>
</div>
""" % {"w": w, "h": h, "art": ICONS.get(icon, ICONS["compass"]), "title": esc(title), "line": esc(line),
       "size": 150 if len(title) <= 9 else (120 if len(title) <= 13 else 96)}
    return _doc(BANNER, body)


def money(n):
    return "{:,}".format(int(n))


def poster_html(name, avatar, bounty, stamp, top="DEAD OR ALIVE"):
    """A WANTED poster for a member. avatar is a picture URL or None."""
    pic = ("<img src='%s' style='width:100%%;height:100%%;object-fit:cover;filter:sepia(.35) contrast(1.08) saturate(.9)'>" % esc(avatar)
           if avatar else "<div style='width:100%;height:100%;background:#cdb07a'></div>")
    body = """
<div class='paper' style='position:absolute;inset:0'></div>
<div style='position:absolute;inset:0;box-shadow:inset 0 0 160px rgba(70,35,5,.8)'></div>
<div style='position:absolute;inset:34px;border:5px solid #3b2410;outline:2px solid #3b2410;outline-offset:-14px'></div>
<div style='position:absolute;top:66px;left:0;right:0;text-align:center;color:#3b2410'>
  <div style='font:400 150px/1 Rye;letter-spacing:12px'>WANTED</div>
</div>
<div style='position:absolute;top:240px;left:110px;right:110px;height:560px;border:7px solid #3b2410;box-shadow:0 0 0 3px #e9d3a4,0 0 0 6px #3b2410;overflow:hidden'>%(pic)s
  <div style='position:absolute;inset:0;box-shadow:inset 0 0 60px rgba(60,30,5,.55)'></div></div>
<div style='position:absolute;top:832px;left:0;right:0;text-align:center;color:#3b2410'>
  <div style='font:700 30px Kreon;letter-spacing:14px'>%(top)s</div>
  <div style='font:400 %(nsize)dpx/1.05 Rye;margin-top:12px;padding:0 70px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis'>%(name)s</div>
  <div style='font:400 86px/1 Rye;margin-top:22px;letter-spacing:2px'>฿ %(bounty)s<span style='font-size:58px'>-</span></div>
</div>
<div style='position:absolute;bottom:94px;left:0;right:0;display:flex;justify-content:center'>
  <div style='font:400 34px Rye;color:#e9d3a4;background:#a3221c;padding:8px 34px 6px;border:4px solid #3b2410;transform:rotate(-2deg);box-shadow:0 6px 0 #3b2410'>%(stamp)s</div>
</div>
<div style='position:absolute;bottom:52px;left:0;right:0;text-align:center;font:700 18px Kreon;letter-spacing:6px;color:#5a3a18'>ONE PIECE STORE MAP · BOUNTY BOARD</div>
""" % {"pic": pic, "name": esc(name), "bounty": money(bounty), "stamp": esc(stamp).upper(), "top": esc(top),
       "nsize": 76 if len(name) <= 12 else (60 if len(name) <= 18 else 46)}
    return _doc(POSTER, body)


def render_banners(keys, paths):
    return render.render([banner_html(k) for k in keys], paths, BANNER)


def render_poster(name, avatar, bounty, stamp, path, top="DEAD OR ALIVE"):
    return render.render([poster_html(name, avatar, bounty, stamp, top)], [path], POSTER)
