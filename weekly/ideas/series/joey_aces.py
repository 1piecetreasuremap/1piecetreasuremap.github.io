#!/usr/bin/env python3
"""One-off reel "Joey's anime aces under $5" (idea 912242, the owner tapped Use it on 2026-12-25): the approved sample, made again
with the prices of its own day. Same cards, lines and look: everything lives in samples/912242.py.

    python3 series/joey_aces.py --slot 2027-01-05 --game ygo      (run from weekly/ideas/ by weekly/run.py)"""
import argparse
import importlib.util
import json
import os
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--slot", required=True)
ap.add_argument("--game", default="ygo")
ap.add_argument("--hook")   # given to every series; this reel has one opening
a = ap.parse_args()
IDEAS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(IDEAS))
_spec = importlib.util.spec_from_file_location("joey_sample", os.path.join(IDEAS, "samples", "912242.py"))
joey = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(joey)
import datetime as dt  # noqa: E402
from common import NY, get  # noqa: E402  (weekly/common.py)

# the date on screen is the day the prices are really from (made early in the morning with the current ones, 2027-01-02)
stamp = dt.datetime.strptime(get("https://tcgcsv.com/last-updated.txt", raw=True).decode().strip(), "%Y-%m-%dT%H:%M:%S%z").astimezone(NY).date()

got = joey.picks()
ep, txt = joey.episode(got, stamp)
joey.save(ep, txt)
json.dump({"stem": ep["export"]["stem"], "title": ep["export"]["title"], "used": [c["name"] for _, c, _ in got]},
          open(os.path.join(IDEAS, "out", "info.json"), "w"), ensure_ascii=False)
