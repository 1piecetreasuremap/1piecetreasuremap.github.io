#!/usr/bin/env python3
"""Treasure Map's watcher for new official Yu-Gi-Oh! products, TCG and OCG (Japan).

  baseline  remember everything listed now, post nothing
  check     alert about new products (preview unless --yes)

Sources: Konami's North American TCG product pages and Konami's Asia site, whose
Japanese-language (OCG) list has English names. Posts go to #ygo-product-line and,
through the social queue, to Instagram and Facebook.
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

import bot
import social

SITE = "https://www.yugioh-card.com"
TCG_PAGES = ["booster-pack", "structure-deck", "tins", "starter-deck", "others",
             "speed-duel", "tournament-packs", "accessories"]
OCG_PAGE = SITE + "/asia/products/filter/language/jp/%s"
STATE = os.path.join(bot.DATA, "yugioh.json")
CHANNEL = "1577815594995023932"  # ygo-product-line
CHECK_OCG_PAGES = 2
MAX_OCG_PAGES = 40
MAX_ALERTS = 8  # more than this at once probably means a site changed


def fetch(url):
    request = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; product-watcher/1.0)"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            time.sleep(1.5)
            return response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return ""
        raise bot.BotError("Could not read the Yu-Gi-Oh! site: %s" % error)
    except (urllib.error.URLError, OSError) as error:
        raise bot.BotError("Could not read the Yu-Gi-Oh! site: %s" % error)


def clean(text, limit=110):
    """Page text is untrusted: plain characters only, no markdown or mentions."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"[`*_~|<>@#\\]|https?://\S*", "", text)
    return re.sub(r"\s+", " ", text).strip()[:limit]


def absolute(path):
    path = html.unescape(path)
    return path if path.startswith("http") else SITE + path


def nice_date(text):
    try:
        return datetime.strptime(text.strip(), "%m/%d/%Y").strftime("%b %-d, %Y")
    except ValueError:
        return clean(text, 40)


def parse_tcg(page, category):
    block = re.search(r'<ul class="collection clear">(.*?)</ul>\s*</section>', page, re.S)
    if not block:
        return []
    found = []
    for box in re.split(r"<li>", block.group(1))[1:]:
        title = re.search(r"<h3>.*?>(.*?)</a>", box, re.S)
        if not title:
            continue
        link = re.search(r'class="btn" href="([^"]+)"', box)
        img = re.search(r'<img src="([^"]+)"', box)
        date = re.search(r"Release Date:\s*([^<]+)", box)
        found.append({"game": "ygo", "region": "TCG", "title": clean(title.group(1)),
                      "link": absolute(link.group(1)) if link else SITE + "/en/products/%s/" % category,
                      "img": absolute(img.group(1)) if img else None,
                      "date": nice_date(date.group(1)) if date else ""})
    return found


def parse_ocg(page):
    found = []
    for box in re.findall(r'<li class="wp-block-post .*?</li>', page, re.S):
        if "product_language-jp" not in box:
            continue
        link = re.search(r'href="((?:https://www\.yugioh-card\.com)?/asia/product/[^"]+)"', box)
        title = re.search(r'product-tile__heading[^>]*>(.*?)</h2>', box, re.S)
        img = re.search(r'<img[^>]+src="([^"]+)"', box)
        if link and title:
            found.append({"game": "ygo", "region": "OCG", "title": clean(title.group(1)),
                          "link": absolute(link.group(1)), "img": absolute(img.group(1)) if img else None,
                          "date": ""})
    return found


def ocg_date(product):
    text = clean(fetch(product["link"]), 100000)
    date = re.search(r"(?:Release Date|Shipping Start)[\s\u200b]*:\s*((?:\d{1,2} |Early |Mid |Late )?[A-Z][a-z]+ \d{4})", text)
    return date.group(1) if date else ""


def key(product):
    return product["region"] + "|" + product["link"] + "|" + product["title"]


def collect(everything=False):
    products = []
    for category in TCG_PAGES:
        found = parse_tcg(fetch(SITE + "/en/products/%s/" % category), category)
        if not found and category == "booster-pack":
            raise bot.BotError("The TCG page looks different, so nothing was read.")
        products += found
    for number in range(1, (MAX_OCG_PAGES if everything else CHECK_OCG_PAGES) + 1):
        found = parse_ocg(fetch(OCG_PAGE % ("" if number == 1 else "page/%d/" % number)))
        if not found:
            if number == 1:
                raise bot.BotError("The OCG page looks different, so nothing was read.")
            break
        products += found
    return products


def load():
    try:
        with open(STATE, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return {}
    except ValueError:
        raise bot.BotError("The Yu-Gi-Oh! watcher's saved list is damaged.")


def save(state):
    with open(STATE + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=1)
    os.replace(STATE + ".tmp", STATE)


def message(product):
    where = "🇺🇸 TCG" if product["region"] == "TCG" else "🇯🇵 OCG (Japan)"
    date = " (release %s)" % product["date"] if product["date"] else ""
    return "🔔 **New Yu-Gi-Oh! product · %s:** %s%s\n🔗 <%s>" % (where, product["title"], date, product["link"])


def send(text):
    bot.call("POST", "/channels/%s/messages" % CHANNEL, {"content": text, "allowed_mentions": {"parse": []}})


def baseline():
    state = load()
    state["seen"] = sorted({key(p) for p in collect(everything=True)})
    save(state)
    print("Remembered %d Yu-Gi-Oh! products. Nothing was posted." % len(state["seen"]))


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
        print("Yu-Gi-Oh!: nothing new.")
        return
    if len(new) > MAX_ALERTS:
        if yes:
            send("🔔 %d new Yu-Gi-Oh! products are listed. Please look: <%s/en/products/>" % (len(new), SITE))
            state["seen"] = sorted(seen)
            save(state)
        print("Yu-Gi-Oh!: %d new at once, sent one summary." % len(new))
        return
    for product in new:
        if product["region"] == "OCG":
            product["date"] = ocg_date(product)
        if not yes:
            print("PREVIEW, nothing sent:\n" + message(product))
            continue
        send(message(product))
        try:
            social.queue_product(product)
        except Exception as error:  # Discord already has it
            print("Social: could not queue: %s" % type(error).__name__)
        # saved after each alert so a failure never repeats one
        state["seen"] = sorted(set(state["seen"]) | {key(product)})
        save(state)
    print("Yu-Gi-Oh!: %d new products." % len(new))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["baseline", "check"])
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "baseline":
            baseline()
        else:
            check(args.yes)
        return 0
    except bot.BotError as error:
        print("Problem: %s" % error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
