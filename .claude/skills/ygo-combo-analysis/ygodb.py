#!/usr/bin/env python3
"""
ygodb.py — 查遊戲王官方資料庫 (db.yugioh-card.com)

用法：
    # 單張卡（印到終端）
    python ygodb.py --cid 20732
    python ygodb.py --cid 20732 --locale ja

    # 關鍵字列表（只列出卡名+cid）
    python ygodb.py --search "Magistus"

    # 批次：搜尋 → 抓全部詳細頁 → 存 Markdown（預設）或 JSON
    python ygodb.py --bulk "Magistus" --output magistus.md
    python ygodb.py --bulk "Magistus" --output magistus.json --format json

    # 除錯
    python ygodb.py --dump-html --cid 20732
"""

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

BASE = "https://www.db.yugioh-card.com/yugiohdb/card_search.action"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ygodb-script/1.0)",
    "Accept-Language": "en-US,en;q=0.9",
}
ATTRIBUTES = {"LIGHT", "DARK", "WATER", "FIRE", "EARTH", "WIND", "DIVINE"}


def _get(params: dict) -> BeautifulSoup:
    r = requests.get(BASE, params=params, headers=HEADERS, timeout=15)
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")


def _text_or_none(el) -> str | None:
    return el.get_text(" ", strip=True) if el else None


def _parse_info_box(main_box) -> dict:
    """從 .CardText 抽各種欄位。兼容怪獸 / 魔法 / 陷阱 / Link / Pendulum。"""
    info: dict = {
        "attribute": None, "level": None, "rank": None, "link_rating": None,
        "atk": None, "def": None, "pendulum_scale": None,
        "spell_type": None, "trap_type": None, "link_arrows": [],
    }

    titles = main_box.select(".item_box_title")
    values = main_box.select(".item_box_value")
    for t_el, v_el in zip(titles, values):
        title = t_el.get_text(strip=True)
        value = v_el.get_text(strip=True)
        if not value:
            continue
        tu = title.upper()
        if value in ATTRIBUTES:
            info["attribute"] = value
        elif value.startswith("Level"):
            info["level"] = value.replace("Level", "").strip()
        elif value.startswith("Rank"):
            info["rank"] = value.replace("Rank", "").strip()
        elif value.startswith("Link"):
            info["link_rating"] = value.replace("Link", "").strip(" -")
        elif tu == "ATK":
            info["atk"] = value
        elif tu == "DEF":
            info["def"] = value
        elif tu == "ICON":
            if "Spell" in value:
                info["spell_type"] = value
            elif "Trap" in value:
                info["trap_type"] = value
        elif "Scale" in title or "Scale" in tu:
            info["pendulum_scale"] = value
        elif tu == "PENDULUM SCALE":
            info["pendulum_scale"] = value

    # Link arrow 方向（class="icon_img_set linkN" 或 "linkNMK"，每一位數字 = 一個方向）
    for el in main_box.select(".icon_img_set"):
        for c in el.get("class", []):
            if c.startswith("link") and c[4:].isdigit():
                for ch in c[4:]:
                    info["link_arrows"].append(int(ch))
    info["link_arrows"] = sorted(set(info["link_arrows"]))

    return info


def _parse_printings(soup: BeautifulSoup, limit: int = 20) -> list[dict]:
    """抓卡片的印製紀錄（日期、卡包代碼、卡包名、稀有度）。"""
    out = []
    for row in soup.select(".t_row"):
        text = row.get_text(" ", strip=True)
        if not text:
            continue
        parts = [p for p in text.split(" ") if p]
        if len(parts) >= 3 and parts[0].count("-") == 2 and parts[0][:4].isdigit():
            out.append({"raw": text})
            if len(out) >= limit:
                break
    return out


def get_card(cid: int, locale: str = "en") -> dict:
    """依 card id 取得單張卡片詳細資料。"""
    soup = _get({"ope": "2", "cid": cid, "request_locale": locale})

    name_el = soup.select_one("#cardname h1") or soup.select_one("h1")
    name = _text_or_none(name_el)

    main_box = soup.select_one(".CardText") or soup

    species_el = main_box.select_one(".species")
    species = _text_or_none(species_el)
    if species:
        species = " ".join(species.split())  # 清掉多餘空白

    effect_el = main_box.select_one(".item_box_text") or soup.select_one(".item_box_text")
    effect_text = _text_or_none(effect_el)
    if effect_text and effect_text.lower().startswith("card text"):
        effect_text = effect_text[len("card text"):].strip()

    data = {
        "cid": cid,
        "locale": locale,
        "name": name,
        "species": species,
        "effect": effect_text,
        "url": f"{BASE}?{urlencode({'ope':'2','cid':cid,'request_locale':locale})}",
        "printings": _parse_printings(soup),
    }
    data.update(_parse_info_box(main_box))
    return data


def _parse_search_results(soup: BeautifulSoup, limit: int) -> list[dict]:
    out: list[dict] = []
    seen: set[int] = set()
    for row in soup.select(".t_row"):
        cid_input = row.select_one("input.cid")
        name_el = row.select_one(".card_name")
        if not cid_input or not name_el:
            continue
        cid_str = (cid_input.get("value") or "").strip()
        if not cid_str.isdigit():
            continue
        cid = int(cid_str)
        if cid in seen:
            continue
        name = name_el.get_text(strip=True)
        if not name:
            continue
        seen.add(cid)
        out.append({"cid": cid, "name": name, "url": f"{BASE}?ope=2&cid={cid}"})
        if len(out) >= limit:
            break
    return out


def search(keyword: str, locale: str = "en", limit: int = 20) -> list[dict]:
    soup = _get({
        "ope": "1", "sess": "1", "rp": str(limit), "mode": "", "sort": "1",
        "keyword": keyword, "request_locale": locale,
    })
    return _parse_search_results(soup, limit)


def bulk_search(keyword: str, locale: str = "en",
                per_page: int = 50, max_pages: int = 20,
                delay: float = 0.5) -> list[dict]:
    seen: set[int] = set()
    results: list[dict] = []
    for page in range(1, max_pages + 1):
        soup = _get({
            "ope": "1", "sess": "1", "rp": str(per_page), "page": str(page),
            "mode": "", "sort": "1", "keyword": keyword, "request_locale": locale,
        })
        before = len(results)
        for hit in _parse_search_results(soup, limit=10**6):
            if hit["cid"] in seen:
                continue
            seen.add(hit["cid"])
            results.append(hit)
        if len(results) == before:
            break
        time.sleep(delay)
    return results


def fetch_all(cids: list[int], locale: str = "en",
              delay: float = 0.5) -> list[dict]:
    out, total = [], len(cids)
    for i, cid in enumerate(cids, 1):
        try:
            out.append(get_card(cid, locale))
            print(f"  [{i}/{total}] cid={cid} ok", file=sys.stderr)
        except Exception as e:
            print(f"  [{i}/{total}] cid={cid} FAILED: {e}", file=sys.stderr)
        time.sleep(delay)
    return out


# ---------- 輸出：Markdown ----------

LINK_ARROW_NAMES = {
    1: "↖", 2: "↑", 3: "↗", 4: "←", 5: "→", 6: "↙", 7: "↓", 8: "↘",
}


def card_to_markdown(c: dict) -> str:
    lines: list[str] = []
    lines.append(f"## [{c['cid']}] {c['name']}")
    lines.append("")

    meta: list[tuple[str, str]] = []
    if c.get("attribute"):    meta.append(("Attribute", c["attribute"]))
    if c.get("level"):        meta.append(("Level", c["level"]))
    if c.get("rank"):         meta.append(("Rank", c["rank"]))
    if c.get("link_rating"):  meta.append(("Link Rating", c["link_rating"]))
    if c.get("link_arrows"):
        arrows = " ".join(LINK_ARROW_NAMES.get(a, f"[{a}]") for a in c["link_arrows"])
        meta.append(("Link Arrows", f"{arrows}  (positions: {c['link_arrows']})"))
    if c.get("pendulum_scale"): meta.append(("Pendulum Scale", c["pendulum_scale"]))
    if c.get("species"):      meta.append(("Type", c["species"]))
    if c.get("atk") or c.get("def"):
        meta.append(("ATK / DEF", f"{c.get('atk') or '-'} / {c.get('def') or '-'}"))
    if c.get("spell_type"):   meta.append(("Spell Type", c["spell_type"]))
    if c.get("trap_type"):    meta.append(("Trap Type", c["trap_type"]))
    meta.append(("URL", c["url"]))

    for k, v in meta:
        lines.append(f"- **{k}**: {v}")
    lines.append("")

    if c.get("effect"):
        lines.append("**Effect / Text**")
        lines.append("")
        lines.append("> " + c["effect"].replace("\n", "\n> "))
        lines.append("")

    if c.get("printings"):
        lines.append("**Printings**")
        lines.append("")
        for p in c["printings"][:10]:
            lines.append(f"- {p['raw']}")
        lines.append("")

    lines.append("---")
    lines.append("")
    return "\n".join(lines)


def cards_to_markdown(cards: list[dict], title: str = "Cards") -> str:
    head = [f"# {title}", "",
            f"共 {len(cards)} 張卡片，來源：db.yugioh-card.com", ""]
    body = [card_to_markdown(c) for c in cards]
    return "\n".join(head) + "\n" + "".join(body)


# ---------- 除錯工具 ----------

def dump_html(params: dict, path: str = "/tmp/ygodb_dump.html") -> None:
    r = requests.get(BASE, params=params, headers=HEADERS, timeout=15)
    Path(path).write_text(r.text, encoding="utf-8")
    print(f"dumped -> {path}  (status={r.status_code}, {len(r.text)} bytes)",
          file=sys.stderr)


def _print_card(data: dict) -> None:
    print(card_to_markdown(data).rstrip())


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--cid", type=int, help="取單張卡詳細資料")
    mode.add_argument("--search", metavar="KEYWORD", help="關鍵字搜尋（只列卡名）")
    mode.add_argument("--bulk", metavar="KEYWORD",
                      help="搜尋 + 抓全部詳細頁 + 存檔")

    p.add_argument("--locale", default="en", help="en / ja / ko (default: en)")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--output", default="cards.md",
                   help="--bulk 輸出檔名 (default: cards.md)")
    p.add_argument("--format", choices=["md", "json"], default="md",
                   help="--bulk 輸出格式 (default: md)")
    p.add_argument("--delay", type=float, default=0.5)
    p.add_argument("--dump-html", action="store_true")
    args = p.parse_args()

    if args.dump_html:
        if args.cid:
            dump_html({"ope": "2", "cid": args.cid, "request_locale": args.locale})
        else:
            keyword = args.search or args.bulk
            dump_html({"ope": "1", "sess": "1", "rp": "50", "page": "1",
                       "keyword": keyword, "request_locale": args.locale})
        return 0

    if args.cid:
        _print_card(get_card(args.cid, args.locale))
        return 0

    if args.search:
        for r in search(args.search, args.locale, args.limit):
            print(f"  [{r['cid']}] {r['name']}")
        return 0

    if args.bulk:
        hits = bulk_search(args.bulk, args.locale, delay=args.delay)
        print(f"found {len(hits)} cards matching '{args.bulk}'", file=sys.stderr)
        if not hits:
            return 1
        full = fetch_all([h["cid"] for h in hits], args.locale, delay=args.delay)
        if args.format == "json":
            Path(args.output).write_text(
                json.dumps(full, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            Path(args.output).write_text(
                cards_to_markdown(full, title=f"{args.bulk} cards"),
                encoding="utf-8")
        print(f"saved {len(full)} cards -> {args.output}", file=sys.stderr)
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
