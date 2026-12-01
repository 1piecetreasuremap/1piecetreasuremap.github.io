"""Gives each store on the map its own read-only channel under its state, with a small card.

A store is handled once: data/channels.json remembers it, so a channel the owner deletes
or renames is never made again. Nothing is ever deleted.
"""
import json
import os
import re
import urllib.parse

import bot

STATE = os.path.join(bot.DATA, "channels.json")
MAX_PER_RUN = 5
CATEGORY, TEXT = 4, 0


def load():
    try:
        with open(STATE, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return {}


def save(state):
    with open(STATE, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=1)


def plain(text):
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def category_for(area, items):
    want = plain("stores" + area["name"])
    for c in items:
        if c["type"] == CATEGORY and plain(c["name"]) == want:
            return c
    made = bot.call("POST", "/guilds/%s/channels" % bot.GUILD_ID,
                    {"name": ("🏪 STORES | " + area["name"].upper())[:100], "type": CATEGORY})
    items.append(made)
    return made


def card(store):
    where = urllib.parse.quote(store["name"] + ", " + store["addr"], safe="")
    page = "https://1piecetreasuremap.github.io/#" + store["id"]
    return {"embeds": [{"title": "🏪 " + store["name"], "color": 0xF2BB45,
                        "description": "📍 %s\n\n🧭 [Get directions](https://www.google.com/maps/dir/?api=1&destination=%s)\n🗺️ [See it on the map](%s)"
                        % (store["addr"], where, page)}], "allowed_mentions": {"parse": []}}


def run(seas):
    state, made, cards = load(), 0, 0
    todo = [(a, s) for v in seas for a in v["areas"] for s in a["stores"]
            if s["id"] not in state or not state[s["id"]].get("card")][:MAX_PER_RUN]
    if not todo:
        return
    items = bot.channels()
    for area, store in todo:
        entry = state.get(store["id"])
        if not entry:
            same = next((c for c in items if c["type"] == TEXT and plain(c["name"]) in (plain(store["id"]), plain(store["name"]))), None)
            if same:  # the owner already has this one, so leave it alone
                state[store["id"]] = {"id": same["id"], "card": True}
                save(state)
                continue
            home = category_for(area, items)
            channel = bot.call("POST", "/guilds/%s/channels" % bot.GUILD_ID, {
                "name": re.sub(r"[^a-z0-9]+", "-", store["name"].lower()).strip("-")[:90] or store["id"], "type": TEXT,
                "parent_id": home["id"], "topic": "News and updates from %s." % store["name"]})
            items.append(channel)
            entry = state[store["id"]] = {"id": channel["id"], "card": False}
            made += 1
            save(state)
        if not any(c["id"] == entry["id"] for c in items):
            entry["card"] = True  # the owner deleted it
        else:
            try:
                bot.call("POST", "/channels/%s/messages" % entry["id"], card(store))
                entry["card"] = True
                cards += 1
            except bot.BotError:
                print("A store card is waiting for permission.")
        save(state)
    print("Store channels made: %d, cards: %d." % (made, cards))
