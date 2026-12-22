"""Renders the sample reel of one approved idea on GitHub (dry run of "Weekly reel build", only=idea-<id>; owner, 2026-12-22).
The cloud task writes weekly/ideas/samples/<id>.py; it gets one argument, the mp4 to write. Here the video is made small
enough for Discord, saved in data/idea_samples/ and marked in data/approved_ideas.json. Queues and posts nothing."""
import json
import os
import re
import subprocess
import sys
import time

from common import REPO, api

HERE = os.path.dirname(os.path.abspath(__file__))
REL = "data/approved_ideas.json"


def _put(rel, data, note):
    import base64
    for _ in range(5):
        try:
            sha = api("GET", f"/repos/{REPO}/contents/{rel}?ref=main").get("sha")
        except Exception:
            sha = None
        body = {"message": note, "content": base64.b64encode(data).decode(), "branch": "main",
                "committer": {"name": "Treasure Map", "email": "1piecetreasuremap@users.noreply.github.com"}}
        if sha:
            body["sha"] = sha
        try:
            return api("PUT", f"/repos/{REPO}/contents/{rel}", body)
        except Exception as e:
            err = e
    raise err


def _mark(iid, **new):
    from common import push_files

    def change(old):
        d = json.loads(old) if old else {"open": [], "closed": []}
        x = next((o for o in d["open"] if o["id"] == iid), None)
        if not x:
            return None
        x.update(new)
        return json.dumps(d, indent=1, ensure_ascii=False) + "\n"
    push_files({REL: change}, "Idea sample: " + ("ready" if "sample" in new else "needs a fix"))


def build(iid):
    if not re.fullmatch(r"\d{1,6}", iid):
        return {"ok": False, "why": "bad idea id"}
    out = os.path.join(HERE, "out")
    os.makedirs(out, exist_ok=True)
    big, small = os.path.join(out, f"idea-{iid}.mp4"), os.path.join(out, f"idea-{iid}-small.mp4")
    env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
    r = subprocess.run([sys.executable, os.path.join(HERE, "ideas", "samples", iid + ".py"), big], cwd=HERE, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=3000)
    print(r.stdout[-6000:])
    if r.returncode or not os.path.exists(big):
        why = " ".join(r.stdout.split())[-400:]
        _mark(iid, build="failed: " + why)
        return {"ok": False, "why": "sample script failed"}
    secs = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", big],
                                capture_output=True, text=True, check=True).stdout)
    rate = max(300, min(4000, int(8.5 * 8192 / secs) - 128))  # Discord takes 10 MB
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", big, "-vf", "scale=720:-2", "-c:v", "libx264", "-b:v", f"{rate}k", "-maxrate",
                    f"{rate}k", "-bufsize", f"{rate}k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", small], check=True)
    _put(f"data/idea_samples/{iid}.mp4", open(small, "rb").read(), "Idea sample saved")
    _mark(iid, stage="sample", sample=f"{iid}.mp4", build="done", shown="",
          at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    return {"ok": True, "sample": iid}
