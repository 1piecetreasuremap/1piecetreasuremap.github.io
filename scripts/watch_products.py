#!/usr/bin/env python3
"""Treasure Map's watcher: alerts for new official One Piece TCG products.

  baseline  remember everything listed now, post nothing
  check     alert about new products (preview unless --yes)

Only a product name, date and link are sent, never images or page text. The channel
must be private unless the owner has opened it (public_ok in the state file).
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import bot
import social

PAGE = "https://en.onepiece-cardgame.com/products/?page=%d&view=normal"
LINK = re.compile(r"https://en\.onepiece-cardgame\.com/products/[\w/.-]+(?:\.html|\.php|/)\Z")
STATE = os.path.join(bot.DATA, "products.json")
VIEW = 1 << 10
CHECK_PAGES = 3
MAX_PAGES = 40
MAX_ALERTS = 8  # more than this at once probably means the site changed


def fetch(number):
    request = urllib.request.Request(PAGE % number, headers={
        "User-Agent": "Mozilla/5.0 (compatible; product-watcher/1.0)"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as error:
        raise bot.BotError("Could not read the official site: %s" % error)


def clean(text, limit=110):
    """Page text is untrusted: plain characters only, no markdown or mentions."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"[`*_~|<>@#\\]|https?://\S*", "", text)
    return re.sub(r"\s+", " ", text).strip()[:limit]


def parse(page):
    products = []
    for box in re.findall(r'<li class="linkListColBox".*?</li>', page, re.S):
        link = re.search(r'<a href="([^"]+)"', box)
        title = re.search(r'linkListColTitle">(.*?)</h4>', box, re.S)
        if not link or not title or not LINK.match(link.group(1)):
            continue
        date = re.search(r'<time class="newsDate"[^>]*>(.*?)</time>', box, re.S)
        pic = re.search(r'data-src="([^"]+)"', box)
        products.append({"link": link.group(1), "title": clean(title.group(1)),
                         "date": clean(date.group(1), 40) if date else "",
                         "premium": "PREMIUM BANDAI" in box,
                         "img": urllib.parse.urljoin("https://en.onepiece-cardgame.com/", html.unescape(pic.group(1))) if pic else None})
    return products


def key(product):
    """Several products can share one page, so the title is part of the key."""
    return product["link"] + "|" + product["title"]


def last_page(page):
    return min(max([int(n) for n in re.findall(r"[?&;]page=(\d+)", page)] or [1]), MAX_PAGES)


def collect(everything=False):
    first = fetch(1)
    total = last_page(first)
    if not everything:
        total = min(total, CHECK_PAGES)
    products = []
    for number in range(1, total + 1):
        if number > 1:
            time.sleep(1.5)
        found = parse(first if number == 1 else fetch(number))
        if not found:
            raise bot.BotError("The official page looks different, so nothing was read.")
        products += found
    return products


def load():
    try:
        with open(STATE, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return {}
    except ValueError:
        raise bot.BotError("The watcher's saved list is damaged.")


def save(state):
    with open(STATE + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=1)
    os.replace(STATE + ".tmp", STATE)


def message(product):
    tag = " · Premium Bandai" if product["premium"] else ""
    date = " (release %s)" % product["date"] if product["date"] else ""
    return "🔔 **New on the official site%s:** %s%s\n🔗 <%s>" % (
        tag, product["title"], date, product["link"])


def private_channel(state):
    if not state.get("channel"):
        raise bot.BotError("The alerts channel is not set up yet.")
    channel = bot.find(bot.channels(), state["channel"])
    everyone = next((o for o in channel["permission_overwrites"]
                     if o["id"] == bot.GUILD_ID), None)
    # public_ok is set only when the owner asked to open the channel to members
    if not state.get("public_ok") and (not everyone or not int(everyone["deny"]) & VIEW):
        raise bot.BotError("The alerts channel is not private, so nothing was sent.")
    return channel


def send(channel, text):
    bot.call("POST", "/channels/%s/messages" % channel["id"],
             {"content": text, "allowed_mentions": {"parse": []}})


def baseline():
    state = load()
    state["seen"] = sorted({key(p) for p in collect(everything=True)})
    save(state)
    print("Remembered %d products. Nothing was posted." % len(state["seen"]))


def check(yes):
    state = load()
    if not state.get("seen"):
        raise bot.BotError("Run baseline first.")
    seen, new = set(state["seen"]), []
    for product in collect():
        if key(product) not in seen:
            seen.add(key(product))
            new.append(product)
    if not new:
        print("Nothing new.")
        return
    if not yes:
        for product in new:
            print("PREVIEW, nothing sent:\n" + message(product))
        return
    channel = private_channel(state)
    if len(new) > MAX_ALERTS:
        send(channel, "🔔 %d new products are on the official site. Please look: <%s>"
             % (len(new), "https://en.onepiece-cardgame.com/products/"))
        state["seen"] = sorted(seen)
        save(state)
    else:
        for product in new:
            send(channel, message(product))
            try:
                social.queue_product(product)
            except Exception as error:  # Discord already has it
                print("Social: could not queue: %s" % type(error).__name__)
            # saved after each alert so a failure never repeats one
            state["seen"] = sorted(set(state["seen"]) | {key(product)})
            save(state)
    print("Sent alerts for %d new products." % len(new))


def release_reminders(yes, days=7):
    """Instagram and Facebook posts for products releasing within a week, once each.
    Discord already has every product, so this only feeds the social queue."""
    from datetime import datetime, timezone
    state = load()
    done = set(state.get("reminded", []))
    today = datetime.now(timezone.utc).date()
    for product in collect():
        try:
            day = datetime.strptime(product["date"], "%B %d, %Y").date()
        except ValueError:
            continue
        if not 0 <= (day - today).days <= days or key(product) in done:
            continue
        product["soon"] = "today" if day == today else "week"
        if not yes:
            print("PREVIEW, release reminder: %s (%s)" % (product["title"], product["date"]))
            continue
        social.queue_product(product)
        done.add(key(product))
        state = load()
        state["reminded"] = sorted(done)
        save(state)
        print("Release reminder queued: %s" % product["title"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["baseline", "check"])
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    ok = []  # scanners that worked this run, saved for the watchdog
    try:
        if args.command == "baseline":
            baseline()
        else:
            check(args.yes)
            ok.append("products")
        code = 0
    except bot.BotError as error:
        print("Problem: %s" % error, file=sys.stderr)
        code = 1
    if args.command == "check":
        try:
            release_reminders(args.yes)
        except Exception as error:
            print("Release reminders problem: %s" % error, file=sys.stderr)
    if args.command == "check":  # Yu-Gi-Oh! runs on its own, so one never blocks the other
        import watch_yugioh
        try:
            watch_yugioh.check(args.yes)
            ok.append("yugioh")
        except Exception as error:
            print("Yu-Gi-Oh! problem: %s" % error, file=sys.stderr)
        import watch_spoilers  # newly revealed cards (owner, 2026-12-11)
        try:
            watch_spoilers.check(args.yes)
            ok.append("spoilers")
        except Exception as error:
            print("Spoilers problem: %s" % error, file=sys.stderr)
        if args.yes:
            watch_spoilers.mark_checked(ok)
    return code


if __name__ == "__main__":
    sys.exit(main())
