#!/usr/bin/env python3
"""Weekly reel: Price jump first (idea 912313), with the prices of its own day. Everything lives in samples/912313.py.

    python3 series/idea_912313.py --slot 2027-01-08 --game ygo      (run from weekly/ideas/ by weekly/run.py)"""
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
_spec = importlib.util.spec_from_file_location("idea_sample_912313", os.path.join(IDEAS, "samples", "912313.py"))
idea = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(idea)
from common import now_ny  # noqa: E402  (weekly/common.py)

_, (ep, txt) = idea.make()
idea.series.save(ep, txt)
json.dump({"stem": ep["export"]["stem"], "title": ep["export"]["title"]},
          open(os.path.join(IDEAS, "out", "info.json"), "w"), ensure_ascii=False)
