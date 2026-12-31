"""Crew bounty board (Discord). Was bounty.py until the Market Watch picture look took that name on 2026-12-24 and
silently stopped it; brought back under its own name 2026-12-31. Wanted posters for new members and for bounty rank-ups.

Runs from the hourly bot. Each counted message adds 1,000,000 berries; only one message a
minute per member counts. Ranks are poster words only, never server roles.
"""
import hashlib
import hmac
import json
import os
import tempfile
from datetime import datetime, timezone

import bot

STATE = os.path.join(bot.DATA, "bounty.json")
BOARD = "1577823128577376266"    # bounty-board
WELCOME = "1575586578179301518"  # welcome
SKIP = {BOARD}
PER_MESSAGE = 1000000
COOLDOWN = 60  # seconds
RANKS = [(10, "Rookie"), (50, "Notorious"), (150, "Supernova"), (400, "Warlord"), (1000, "Emperor"), (3000, "Legend")]
MAX_PAGES = 20  # per channel per run


def key(user_id):
    """A scrambled code per member, so the public data file never holds who anyone is."""
    secret = os.environ.get("DISCORD_TOKEN", "").encode()
    return hmac.new(secret, str(user_id).encode(), hashlib.sha256).hexdigest()[:20]


def snowflake_time(sid):
    return ((int(sid) >> 22) + 1420070400000) / 1000.0


def now_snowflake():
    return str(int((datetime.now(timezone.utc).timestamp() * 1000 - 1420070400000)) << 22)


def rank_of(count):
    name = None
    for need, title in RANKS:
        if count >= need:
            name = title
    return name


def load():
    try:
        with open(STATE, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return {}


def save(state):
    with open(STATE + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=1)
    os.replace(STATE + ".tmp", STATE)


def avatar(user):
    if user.get("avatar"):
        return "https://cdn.discordapp.com/avatars/%s/%s.png?size=512" % (user["id"], user["avatar"])
    return "https://cdn.discordapp.com/embed/avatars/%d.png" % ((int(user["id"]) >> 22) % 6)


def display(user, nick=None):
    return (nick or user.get("global_name") or user.get("username") or "Pirate")[:32]


def poster(channel, user, nick, bounty, stamp, top, text):
    import server_art
    path = os.path.join(tempfile.gettempdir(), "poster-%s.jpg" % user["id"])
    if not server_art.render_poster(display(user, nick), avatar(user), bounty, stamp, path, top=top):
        raise bot.BotError("The picture tool is missing.")
    try:
        bot.send_file(channel, path, text)
    finally:
        os.remove(path)


def text_channels():
    return [c for c in bot.channels() if c["type"] in (0, 5) and c["id"] not in SKIP]


def count_messages(state, seen):
    """Reads new messages in every channel the bot can see and adds up bounties.
    seen collects this run's authors (kept in memory only) so posters can show them."""
    people, last, ranked = state.setdefault("people", {}), state.setdefault("last", {}), []
    for channel in text_channels():
        after = last.get(channel["id"]) or state["since"]
        for _ in range(MAX_PAGES):
            try:
                batch = bot.call("GET", "/channels/%s/messages?after=%s&limit=100" % (channel["id"], after))
            except bot.BotError:
                break  # a channel the bot cannot read
            if not batch:
                break
            for m in sorted(batch, key=lambda m: int(m["id"])):
                after = m["id"]
                user = m["author"]
                if user.get("bot") or m.get("webhook_id") or m.get("type") not in (0, 19):
                    continue
                k = key(user["id"])
                seen[k] = user
                p = people.setdefault(k, {"count": 0, "last": 0, "rank": None})
                when = snowflake_time(m["id"])
                if when - p["last"] < COOLDOWN:
                    continue
                p["last"] = when
                p["count"] += 1
                new = rank_of(p["count"])
                if new and new != p["rank"]:
                    p["rank"] = new
                    ranked.append(k)
            if len(batch) < 100:
                break
        last[channel["id"]] = after
    return ranked


def joins(state):
    """New members since last time. Needs the Server Members Intent switched on."""
    try:
        members = bot.call("GET", "/guilds/%s/members?limit=1000" % bot.GUILD_ID)
    except bot.BotError as error:
        print("Bounty: cannot see members yet (%s). Turn on Server Members Intent." % error)
        return []
    humans = [m for m in members if not m["user"].get("bot")]
    if "members" not in state:  # first time: everyone already here counts as known
        state["members"] = sorted(key(m["user"]["id"]) for m in humans)
        return []
    known = set(state["members"])
    new = [m for m in humans if key(m["user"]["id"]) not in known]
    return new


def run():
    state = load()
    if "since" not in state:
        state["since"] = now_snowflake()  # counting starts now, nothing from before
        save(state)
    for member in joins(state):
        user = member["user"]
        try:
            poster(WELCOME, user, member.get("nick"), 0, "Just joined the crew!", "NEW CREW MEMBER",
                   "🏴‍☠️ A new pirate has joined the crew! Welcome aboard, **%s**." % display(user, member.get("nick")).replace("*", ""))
        except bot.BotError as error:
            print("Bounty: welcome poster failed: %s" % error)
            break
        state["members"] = sorted(set(state["members"]) | {key(user["id"])})
        save(state)
    pending = state.setdefault("pending", [])
    seen = {}
    pending += [u for u in count_messages(state, seen) if u not in pending]
    save(state)
    done = 0
    for uid in list(pending):
        p = state["people"][uid]
        if uid not in seen:
            continue  # posted when they next chat
        try:
            poster(BOARD, seen[uid], None, p["count"] * PER_MESSAGE, p["rank"], "DEAD OR ALIVE",
                   "📜 **%s** is now a **%s**! New bounty: ฿%s" % (display(seen[uid]).replace("*", ""), p["rank"], "{:,}".format(p["count"] * PER_MESSAGE)))
        except bot.BotError as error:
            print("Bounty: rank poster failed, will retry: %s" % error)
            break
        pending.remove(uid)
        done += 1
        save(state)
    print("Bounty: %d rank-up posters." % done)


if __name__ == "__main__":
    run()
