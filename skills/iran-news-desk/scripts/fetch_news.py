#!/usr/bin/env python3
"""Collect candidate stories from the RSS feeds in config/sources.json.

    python3 fetch_news.py                    # last 24h, all topics -> inbox.jsonl
    python3 fetch_news.py --hours 6 --topic execution
    python3 fetch_news.py --list             # print the current inbox

Nothing here is a verified story. Every item is a lead that Claude must trace to
its original source before drafting (see references/editorial.md)."""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import hashlib
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from common import DATA_DIR, INBOX, SEEN, SKILL_DIR, load_json, save_json  # noqa: E402

UA = "Mozilla/5.0 (compatible; news-desk-reader/1.0)"
ATOM = "{http://www.w3.org/2005/Atom}"


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def text(el, tag):
    x = el.find(tag)
    return (x.text or "").strip() if x is not None and x.text else ""


def clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", html.unescape(s or ""))
    return re.sub(r"\s+", " ", s).strip()


def parse_date(s: str):
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d


def parse_feed(raw: bytes):
    root = ET.fromstring(raw)
    items = root.findall(".//item")
    if items:
        for it in items:
            yield {
                "title": clean(text(it, "title")),
                "link": text(it, "link"),
                "summary": clean(text(it, "description"))[:600],
                "published": parse_date(text(it, "pubDate")),
            }
        return
    for e in root.findall(f".//{ATOM}entry"):
        link = e.find(f"{ATOM}link")
        yield {
            "title": clean(text(e, f"{ATOM}title")),
            "link": link.get("href", "") if link is not None else "",
            "summary": clean(text(e, f"{ATOM}summary") or text(e, f"{ATOM}content"))[:600],
            "published": parse_date(text(e, f"{ATOM}updated") or text(e, f"{ATOM}published")),
        }


def normalise(s: str) -> str:
    # unify Arabic/Persian letter forms and drop ZWNJ so keyword matching is robust
    return s.replace("ي", "ی").replace("ك", "ک").replace("‌", " ").lower()


def match_topics(item, topics) -> list[str]:
    hay = normalise(item["title"] + " " + item["summary"])
    return [k for k, t in topics.items()
            if any(normalise(w) in hay for w in t["keywords"])]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--topic", action="append", help="limit to topic key(s) from sources.json")
    ap.add_argument("--list", action="store_true", help="print inbox and exit")
    ap.add_argument("--json", action="store_true", help="print new items as JSON lines")
    a = ap.parse_args()

    if a.list:
        if INBOX.exists():
            for line in INBOX.read_text(encoding="utf-8").splitlines():
                i = json.loads(line)
                print(f"{i['id']}  [{i['tier']}] {','.join(i['topics']):<22} {i['source']}: {i['title'][:90]}")
        return 0

    cfg = load_json(SKILL_DIR / "config" / "sources.json")
    topics = {k: v for k, v in cfg["topics"].items() if not a.topic or k in a.topic}
    seen = set(load_json(SEEN, []))
    blocked = cfg.get("blocked_sources", {}).get("patterns", [])
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=a.hours)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    new, failures = [], []
    for f in cfg["feeds"]:
        try:
            entries = list(parse_feed(fetch(f["url"])))
        except Exception as e:  # one dead feed must not stop the run
            failures.append(f"{f['name']}: {e.__class__.__name__}: {e}")
            continue
        for it in entries:
            if not it["link"] or (it["published"] and it["published"] < cutoff):
                continue
            if any(b.lower() in (it["link"] + " " + it["title"]).lower() for b in blocked):
                continue  # MEK-affiliated outlet (e.g. via Google News): never a lead
            key = hashlib.sha1(it["link"].encode()).hexdigest()[:12]
            if key in seen:
                continue
            tps = match_topics(it, topics)
            if not tps:
                continue
            seen.add(key)
            new.append({
                "id": key, "topics": tps, "title": it["title"], "link": it["link"],
                "summary": it["summary"],
                "published": it["published"].isoformat() if it["published"] else None,
                "source": f["name"], "tier": f["tier"], "kind": f["kind"],
            })

    # tier A first, newest first within a tier
    new.sort(key=lambda i: i["published"] or "", reverse=True)
    new.sort(key=lambda i: {"A": 0, "B": 1, "C": 2}[i["tier"]])
    with INBOX.open("a", encoding="utf-8") as fh:
        for i in new:
            fh.write(json.dumps(i, ensure_ascii=False) + "\n")
    save_json(SEEN, sorted(seen)[-20000:])

    if a.json:
        for i in new:
            print(json.dumps(i, ensure_ascii=False))
    else:
        print(f"{len(new)} new leads -> {INBOX}")
        for i in new:
            print(f"  {i['id']}  [{i['tier']}] {','.join(i['topics']):<22} {i['source']}: {i['title'][:90]}")
    for msg in failures:
        print(f"  ! feed failed: {msg}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
