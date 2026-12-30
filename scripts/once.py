"""Nothing goes out twice (owner, 2026-12-22: "fix it from the root and make sure that doesn't happen again").

The bot's own notes can be old or lost, so before posting it asks the live account itself (live), and when Instagram or
Threads answers a publish with an error it asks whether the post went up anyway (publish) instead of posting it again."""
import re
import time
from datetime import datetime, timezone

DAYS = 3  # a repeat always came within hours; the same words weeks later can be a new post


def core(text):
    """The words of a caption without hashtags (they are added later, and Threads drops the # sign)."""
    import social
    return re.sub(r"\s+", " ", re.sub(r"#\w+", " ", social.no_credit(text) or "")).strip().lower()


def same(ours, theirs):
    a, b = core(ours), core(theirs)
    if not a or not b:
        return False
    if a == b:
        return True
    rest = b[len(a):] if b.startswith(a) else None  # Threads shows its one topic tag as a plain word at the end
    return rest is not None and re.fullmatch(r" \w+", rest) is not None


def find(posts, field, text, video, now=None):
    now = now or datetime.now(timezone.utc)
    for p in posts:
        try:
            when = datetime.strptime(p["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        except (KeyError, ValueError):
            continue
        # a reel and a carousel may share their words (Market Watch), so only the same kind counts
        if (now - when).days < DAYS and (p.get("media_type") == "VIDEO") == video and same(text, p.get(field)):
            return p["id"]
    return None


def doubles(where, user, token, now=None):
    """For the watchdog: posts of the last 24 h whose words and kind are already on the account: [(new id, first words)]."""
    import social
    now = now or datetime.now(timezone.utc)
    field = "caption" if where == "ig" else "text"
    base = {} if where == "ig" else {"base": social.THREADS}
    posts = social._graph("GET", "/%s/%s" % (user, "media" if where == "ig" else "threads"),
                          fields="id,%s,timestamp,media_type" % field, limit=40, access_token=token, **base)["data"]
    def slides(pid):  # 2026-12-30 false alarm: the owner put the same words on a 1-picture reveal and a 5-picture tracker
        try:
            return len(social._graph("GET", "/%s/children" % pid, fields="id", access_token=token, **base)["data"])
        except (RuntimeError, OSError, KeyError, ValueError):
            return None  # can't see the pictures: go by the words, as before
    out = []
    for n, p in enumerate(posts):  # newest first
        when = datetime.strptime(p["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        twin = (now - when).total_seconds() < 86400 and find(posts[n + 1:], field, p.get(field), p.get("media_type") == "VIDEO", when)
        if twin and p.get("media_type") == "CAROUSEL_ALBUM":
            a, b = slides(p["id"]), slides(twin)
            if a is not None and b is not None and a != b:
                continue  # same words, different pictures = not the same post
        if twin:
            out.append((p["id"], (p.get(field) or "").strip().split("\n")[0][:60]))
    return out


def live(where, user, token, text, video=False, retry=False):
    """Id of this post if it is already on the account, else None. where: "ig" or "th".
    Account can't be read: a first try posts as always (never miss a slot); a retry waits, it may already be up."""
    import social
    try:
        if where == "ig":
            got = social._graph("GET", "/%s/media" % user, fields="id,caption,timestamp,media_type", limit=40, access_token=token)
        else:
            got = social._graph("GET", "/%s/threads" % user, base=social.THREADS, fields="id,text,timestamp,media_type", limit=40, access_token=token)
        hit = find(got["data"], "caption" if where == "ig" else "text", text, video)
    except (RuntimeError, OSError, KeyError, ValueError) as error:
        if retry:
            raise RuntimeError("could not check if it is already live, so not posted again yet (%s)" % error)
        print("Once: could not read the account (%s), posting as usual." % error)
        return None
    if hit:
        print("Once: already live on %s, not posted again." % ("Instagram" if where == "ig" else "Threads"))
    return hit


def publish(where, user, token, box):
    """Publishes a finished box. On an error, asks the box itself: PUBLISHED means it went up."""
    import social
    base = {} if where == "ig" else {"base": social.THREADS}
    field = "status_code" if where == "ig" else "status"
    try:
        return social._graph("POST", "/%s/%s" % (user, "media_publish" if where == "ig" else "threads_publish"),
                             creation_id=box, access_token=token, **base)
    except (RuntimeError, OSError, ValueError):
        for _ in range(4):
            time.sleep(5)
            try:
                if social._graph("GET", "/" + box, fields=field, access_token=token, **base).get(field) == "PUBLISHED":
                    print("Once: the answer was an error, but the post is up. Not posted again.")
                    return {}
            except (RuntimeError, OSError, ValueError):
                pass
        raise
