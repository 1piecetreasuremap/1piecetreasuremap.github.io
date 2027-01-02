"""The Results Analyst's lesson book (owner, 2026-12-31: "I want the analysis to be daily and i want to see improvement build up
after taking lessons from our daily efforts and build expierence ... write me proposals"). The cloud task uses it, every Sunday night since 2027-01-02 (the numbers still come in every night).

The book, our view numbers and the owner's words are private: they live on our Cloudflare helper (team-boss), never in this public repo.
  python3 scripts/study_book.py start             once, first: proves it is ours by saving a fingerprint in this repo
  python3 scripts/study_book.py read              numbers, typical numbers per day, lessons, proposals, what the owner wrote
  python3 scripts/study_book.py save <file.json>  tonight's report, lessons, proposal, checks (the file stays outside this repo)
  python3 scripts/study_book.py note "<text>" <teams>   one line for other teams (main, battle, duel, workshop or all)
Only the short number-free lessons go in data/lessons.json, for every helper to read.
"""
import json
import os
import sys
from datetime import datetime, timedelta

import bug_list

bug_list.CLAIM = os.path.join(bug_list.HERE, "..", "data", "study_claim.json")
bug_list.WORD = os.path.join(os.path.expanduser("~"), ".study_book_word")  # outside the repo on purpose


def start():
    return bug_list.claim("study book claim", "data/study_claim.json", lambda word: "ready, %d lessons in the book" % len(bug_list._call(word, op="study")["lessons"]))


def main(a):
    if a[:1] == ["start"]:
        return start()
    if not a or a[0] not in ("read", "save", "note") or not os.path.exists(bug_list.WORD):
        raise SystemExit(__doc__)
    word = open(bug_list.WORD).read().strip()
    if a[0] == "read":
        d = bug_list._call(word, 30, op="study")
        full = os.path.join(os.path.expanduser("~"), ".study_numbers.json")  # all posts of 45 days, for python; too long to print
        with open(full, "w", encoding="utf-8") as h:
            json.dump(d, h, ensure_ascii=False)
        n = d["numbers"] or {"posts": []}
        n["posts"] = [p for p in n["posts"] if p["at"][:10] >= (datetime.now() - timedelta(days=9)).strftime("%Y-%m-%d")]
        days = sorted(d["days"].items())
        d["days"] = dict(days[:1] + days[1:][-8:])  # the start, and the last eight nights
        print(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
        print("\nAll posts and all days: " + full)
    elif a[0] == "note" and len(a) == 3:
        bug_list._call(word, op="note", **{"from": "Results Analyst", "to": a[2], "text": a[1]})
        print("told")
    elif a[0] == "save" and len(a) == 2:
        path = os.path.realpath(a[1])
        if path.startswith(os.path.realpath(os.path.join(bug_list.HERE, "..")) + os.sep):
            raise SystemExit("keep that file outside the repo: it is private")
        with open(path, encoding="utf-8") as h:
            d = json.load(h)
        print(bug_list._call(word, 60, op="study-save", **{k: d[k] for k in ("report", "lessons", "proposals", "checked", "again") if k in d}))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except RuntimeError as error:
        raise SystemExit("not saved: %s" % error)
