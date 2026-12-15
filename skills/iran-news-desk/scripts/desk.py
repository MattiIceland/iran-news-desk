#!/usr/bin/env python3
"""The review queue. Every post passes through here, and only a human can approve one.

    python3 desk.py new [--from-lead <inbox-id>] [--format carousel|single|story]
    python3 desk.py clone <id> --format reel   # same story as a reel
    python3 desk.py check <id>        # editorial lint; exit 1 on blocking errors
    python3 desk.py list [--status ready]
    python3 desk.py show <id>         # what will go out: caption fold, slides, sources
    python3 desk.py approve <id>      # HUMAN ONLY: asks you to type the id on the terminal
    python3 desk.py reject <id> --note "..."

Status: draft -> ready (rendered) -> approved (human) -> published.
Approval is bound to a hash of the caption, slides and rendered images. Any change
after approval (re-render, edited caption) voids it, and publish_instagram.py refuses."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (DATA_DIR, INBOX, POSTS_DIR, SKILL_DIR, brand, needs_ribbon, load_json, compose_caption, content_hash, ensure_dirs,  # noqa: E402
                    load_post, log_event, media_files, now_iso, post_dir, save_post, slide_files)

HASHTAG = re.compile(r"(?<!\w)#[\w؀-ۿ_]+")
URL = re.compile(r"https?://\S+")
# every Persian text field on a slide needs its English twin <field>_en
BILINGUAL = {"cover": ["kicker", "title", "subtitle"], "body": ["title", "text"], "quote": ["text"],
             "memorial": ["name", "city", "charge", "text"], "stat": ["label"], "recap": ["title", "items"],
             "cta": ["text"], "portraits": ["title", "subtitle", "place", "footer"], "photo": ["title", "caption"], "video": []}
EN_UNCONFIRMED = ("unconfirmed", "not been verified", "not been independently verified", "not independently verified", "could not be verified")
# the page never labels people by ethnicity: everyone is Iranian (see config/voice.md)
ETHNIC = re.compile(r"(شهروند|زندانی|فعال|جوان|زن|مرد|کولبر|سوخت‌بر|معترض|هموطن)(ان|ی)?\s+(بلوچ|کرد|ترک|عرب|لر|ترکمن|آذری)"
                    r"|\b(Baluch|Baloch|Kurdish|Kurd|Arab|Azeri|Azerbaijani|Turkmen|Lor|Lur)\b", re.I)
# The events of Dey 1404 / January 2026 are the Lion and Sun Revolution, never "protests" or an "uprising".
DEY_PROTEST = re.compile(
    r"(اعتراضات|اعتراض|خیزش|شورش|ناآرامی|معترض|معترضان)[^.،؛\n]{0,12}دی(‌|\s)?(ماه)?(\s*۱۴۰۴)?"
    r"|January(\s+2026)?\s+(protests?|protesters?|uprising|unrest|riots?)"
    r"|(protests?|protesters?|uprising|unrest|riots?)\s+(of|in)\s+January(\s+2026)?"
    r"|January\s+2026\s+protester",
    re.I)

ANTIWAR = re.compile(r"نه\s*(به\s*)?جنگ|جنگ\s*‌?\s*افروز|ضد\s*جنگ|صلح\s*طلب|\bno\s+(to\s+)?war\b|\banti-?war\b|warmonger|\bstop\s+the\s+war\b|\bagainst\s+(the\s+)?war\b|علیه\s+جنگ|توقف\s+جنگ", re.I)
NUMBER_WORDS = re.compile(r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|dozens?)\b", re.I)
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
HUMAN_RIGHTS = ("IHR", "هرانا", "HRANA", "هەنگاو", "Hengaw", "عفو بین‌الملل", "Amnesty", "حقوق بشر")


# ---------------- new ----------------

def cmd_new(a) -> int:
    ensure_dirs()
    today = dt.date.today().isoformat()
    n = len(list(POSTS_DIR.glob(f"{today}-*"))) + 1
    pid = f"{today}-{n:02d}"
    lead = None
    if a.from_lead:
        for line in INBOX.read_text(encoding="utf-8").splitlines():
            i = json.loads(line)
            if i["id"] == a.from_lead:
                lead = i
        if not lead:
            raise SystemExit(f"lead {a.from_lead} not in inbox")
    post = {
        "id": pid, "status": "draft", "format": a.format,
        "category": (lead and lead["topics"][0]) or "news",
        "lead": lead,
        "slides": [{"type": "cover", "kicker": "", "kicker_en": "", "title": "", "title_en": "",
                    "subtitle": "", "subtitle_en": ""}],
        "caption_en": "", "caption_fa": "", "hashtag_extra": "", "caption": "", "alt_text": "",
        "sources": ([{"name": lead["source"], "url": lead["link"], "tier": lead["tier"]}] if lead else []),
        "verification": {"status": "unconfirmed", "notes": ""},
        "created": now_iso(),
    }
    log_event(post, "created")
    post_dir(pid).mkdir(parents=True, exist_ok=True)
    save_post(post)
    print(post_dir(pid) / "post.json")
    return 0


def cmd_clone(a) -> int:
    """Same story in another format, e.g. a reel version of a carousel."""
    src = load_post(a.id)
    ensure_dirs()
    today = dt.date.today().isoformat()
    n = len(list(POSTS_DIR.glob(f"{today}-*"))) + 1
    pid = f"{today}-{n:02d}"
    keep = ("category", "lead", "slides", "caption_en", "caption_fa", "hashtag_extra", "alt_text", "sources", "verification")
    post = {"id": pid, "status": "draft", "format": a.format, **{k: src.get(k) for k in keep},
            "cloned_from": src["id"], "created": now_iso()}
    log_event(post, "created", from_post=src["id"])
    post_dir(pid).mkdir(parents=True, exist_ok=True)
    save_post(post)
    print(post_dir(pid) / "post.json")
    return 0


# ---------------- check ----------------

def lint(post) -> tuple[list[str], list[str]]:
    err, warn = [], []
    post["caption"] = compose_caption(post)  # always rebuilt: EN, FA, sources, fixed hashtags
    slides, cap = post.get("slides") or [], post["caption"]
    sources = post.get("sources") or []
    ver = (post.get("verification") or {}).get("status")
    cat = post.get("category", "")

    if not slides or slides[0].get("type") != "cover":
        err.append("first slide must be type=cover")
    if not sources:
        err.append("no sources: every post needs at least one")
    for s in sources:
        if not s.get("url"):
            err.append(f"source «{s.get('name')}» has no url")
    if ver not in ("confirmed", "single-source", "unconfirmed"):
        err.append("verification.status must be confirmed | single-source | unconfirmed")
    blocked = [b.lower() for b in (load_json(SKILL_DIR / "config" / "sources.json", {}) or {}).get("blocked_sources", {}).get("patterns", [])]
    for s in sources:
        hay = (s.get("name", "") + " " + s.get("name_en", "") + " " + s.get("url", "")).lower()
        hit = next((b for b in blocked if b in hay), None)
        if hit:
            err.append(f"source «{s.get('name')}» is MEK-affiliated («{hit}»): never use it, find an independent source")
    tiers = [s.get("tier", "C") for s in sources]
    if ver == "confirmed" and not (len(sources) >= 2 or "A" in tiers):
        err.append("«confirmed» needs two independent sources or one tier-A source")
    if tiers and all(t == "C" for t in tiers) and ver != "unconfirmed":
        err.append("only tier-C sources (social / aggregator): status must be «unconfirmed»")

    if cat == "execution":
        hr = any(any(k.lower() in (s.get("name", "") + s.get("url", "")).lower() for k in HUMAN_RIGHTS) for s in sources)
        if not hr and len(sources) < 2:
            err.append("execution story: needs a human-rights organisation source or two independent sources")
        for s in slides:
            if s.get("type") == "memorial" and not s.get("name"):
                err.append("memorial slide without a name")
    for i, s in enumerate(slides, 1):
        if s.get("type") == "portraits":
            people = s.get("people") or []
            if not 1 <= len(people) <= 6:
                err.append(f"slide {i}: portraits needs 1 to 6 people")
            if s.get("status", "at_risk") not in ("executed", "at_risk"):
                err.append(f"slide {i}: portraits status must be «executed» or «at_risk»")
            for p in people:
                if not p.get("name") or not p.get("name_en"):
                    err.append(f"slide {i}: every person needs «name» and «name_en»")
                if p.get("photo"):
                    if not (post_dir(post["id"]) / p["photo"]).exists():
                        err.append(f"slide {i}: photo {p['photo']} not found in the post folder")
                    if not p.get("photo_source"):
                        err.append(f"slide {i}: {p.get('name_en')}: a photo needs «photo_source» (the page it was published on)")
        if s.get("type") == "video":
            if post.get("format") != "reel":
                err.append(f"slide {i}: video slides only work in a reel")
            if not s.get("video") or not (post_dir(post["id"]) / s["video"]).exists():
                err.append(f"slide {i}: video slide needs «video», a file in the post folder")
            if not s.get("credit") or not s.get("source_url"):
                err.append(f"slide {i}: video slide needs «credit» (who filmed / published it) and «source_url»")
            if any(s.get(k) for k in ("caption", "caption_en", "warning", "warning_en")):
                err.append(f"slide {i}: nothing is written over footage; put the warning, caption and credit on a text slide next to it")
        if s.get("type") == "photo":
            if not s.get("photo") or not (post_dir(post["id"]) / s["photo"]).exists():
                err.append(f"slide {i}: photo slide needs «photo», a file in the post folder")
            if not s.get("photo_source") or not s.get("photo_credit"):
                err.append(f"slide {i}: photo slide needs «photo_source» (page URL) and «photo_credit»")
        if s.get("type") == "quote":
            if not s.get("who") or not s.get("where"):
                err.append(f"slide {i}: quote needs «who» and «where» (channel + date)")
            if not s.get("source_url"):
                err.append(f"slide {i}: quote needs «source_url» pointing to the original statement")
        for f in BILINGUAL.get(s.get("type", "body"), ["title", "text"]):
            if s.get(f) and not s.get(f + "_en"):
                err.append(f"slide {i} ({s.get('type')}): «{f}» has no English translation «{f}_en»")
            if f == "items" and s.get("items") and len(s.get("items_en") or []) != len(s["items"]):
                err.append(f"slide {i}: items_en must have one English line per item")
        words = len(re.findall(r"\S+", " ".join(str(v) for k, v in s.items() if k in ("title", "text", "subtitle"))))
        limit = 12 if s.get("type") == "cover" else 45
        if words > limit:
            warn.append(f"slide {i} ({s.get('type')}): {words} words, aim for ≤{limit}")
        if s.get("type") == "cover" and len(re.findall(r"\S+", s.get("title", ""))) > 8:
            warn.append("cover title over 8 words: it will not read at thumbnail size")

    en, fa = (post.get("caption_en") or "").strip(), (post.get("caption_fa") or "").strip()
    if not en:
        err.append("caption_en is empty: the caption starts with a short English version")
    if not fa:
        err.append("caption_fa is empty")
    cap_max = brand().get("caption_max_chars", 2200)
    fill = brand().get("caption_min_fill", 0.85)
    if len(cap) < cap_max * fill:
        warn.append(f"caption is {len(cap)} chars: there is room up to {cap_max} if the story needs it")
    if en and fa and not (0.6 <= len(en) / max(len(fa), 1) <= 1.6):
        warn.append(f"English {len(en)} vs Persian {len(fa)} chars: keep the two roughly balanced")
    if re.search(r"[\u0600-\u06FF]", en):
        warn.append("caption_en contains Persian letters")
    if HASHTAG.search(en + " " + fa):
        err.append("put no hashtags in caption_en / caption_fa: fixed tags are added automatically, one extra goes in «hashtag_extra»")
    if len(cap) > cap_max:
        err.append(f"caption is {len(cap)} chars, Instagram limit is {cap_max}")
    tags = HASHTAG.findall(cap)
    if len(tags) > brand().get("max_hashtags", 5):
        err.append(f"{len(tags)} hashtags: Instagram allows 5")
    for t in brand().get("hashtags_fixed", []):
        if t not in tags:
            err.append(f"fixed hashtag {t} missing")
    if re.match(r"^(hi|hello|hey)\b", en, re.I) or re.match(r"^(سلام|درود)", fa):
        warn.append("caption opens with a greeting; the first 125 chars should be the news")
    if ver == "unconfirmed":
        if "تأیید" not in fa:
            err.append("unconfirmed story: caption_fa must say so («این خبر هنوز تأیید نشده است»)")
        if not any(k in en.lower() for k in EN_UNCONFIRMED):
            err.append("unconfirmed story: caption_en must say so («This report has not been independently verified.»)")
    if post.get("format") == "reel" and not post.get("reel", {}).get("music") and post.get("reel", {}).get("music") is not False:
        mdir = DATA_DIR / "music"
        if not (mdir.is_dir() and (list(mdir.glob("reel.*")) or (needs_ribbon(post) and list(mdir.glob("javidnam.*"))))):
            warn.append(f"reel: the page's track is missing; put it at {DATA_DIR / 'music' / 'reel.mp3'} "
                        "(it plays under the text cards only)")
    alltext = cap + " " + json.dumps(slides, ensure_ascii=False)
    m = ETHNIC.search(alltext)
    if m:
        err.append(f"ethnic label «{m.group(0)}»: the page does not label people by ethnicity; write «شهروند» / “Iranian citizen” and the city")
    en_text = " ".join([post.get("caption_en") or ""] + [str(v) for sl in slides for k, v in sl.items() if k.endswith("_en")])
    m = NUMBER_WORDS.search(en_text)
    if m:
        err.append(f"English number written as a word «{m.group(0)}»: write numbers as digits in English (5 prisoners, 14 executions)")
    m = ANTIWAR.search(alltext)
    if m and not post.get("antiwar_critique_ok"):
        err.append(f"anti-war slogan «{m.group(0)}»: «no to war» framing never appears on this page (voice.md). "
                   "Only exception: a post that criticises those making that call, and only when the user asked for it "
                   "(then set «antiwar_critique_ok»: true)")
    m = DEY_PROTEST.search(alltext)
    if m:
        err.append(f"«{m.group(0)}»: the events of Dey 1404 / January 2026 are «انقلاب شیر و خورشید در دی ۱۴۰۴» / "
                   "“the Lion and Sun Revolution in January 2026”, never protests, an uprising or unrest (voice.md)")
    if re.search(r"نرگس\s*محمدی|Narges\s+Mohammadi", alltext, re.I):
        err.append("Narges Mohammadi: the page never quotes or cites her (voice.md)")
    if re.search(r"(?<!Persian )\bGulf\b", alltext):
        err.append("'Gulf' alone: always 'the Persian Gulf' / 'Persian Gulf Cooperation Council' (voice.md)")
    if re.search(r"سپاه(?![\u200c ]*تروریستی)(?!ی)", alltext):
        err.append("«سپاه» بدون «تروریستی»: همیشه «سپاه تروریستی پاسداران» (voice.md)")
    if re.search(r"محسن رضایی|Mohsen Rezaei|Mohsen Rezaee", alltext) and not re.search(r"سردار سپاه تروریستی|commander of the terrorist IRGC", alltext):
        err.append("Mohsen Rezaei: describe him as a commander of the terrorist IRGC (voice.md)")
    if re.search(r"(?<!terrorist )\bIRGC\b", alltext):
        err.append("'IRGC' without 'terrorist': write 'the terrorist IRGC' (voice.md)")
    if re.search(r"Mohseni-?Ejei|محسنی[‌ ]?اژه", alltext) and not re.search(r"blood of many Iranians|به خون بسیاری از ایرانیان", alltext):
        err.append("Mohseni-Ejei: describe him as the regime's judiciary head whose hands are stained with Iranians' blood (voice.md)")
    if re.search(r"بسیج|Basij", alltext, re.I) and not re.search(r"سپاه تروریستی|terrorist IRGC", alltext, re.I):
        err.append("Basij: only as «نیروی بسیج، زیرمجموعهٔ سپاه تروریستی پاسداران…» / 'a branch of the terrorist IRGC' (voice.md)")
    ctas = [sl for sl in slides if sl.get("type") == "cta"]
    if ctas and not any("این پست را برای دیگران بفرستید" in (sl.get("text") or "") for sl in ctas):
        warn.append("the last slide (cta) should say «این پست را برای دیگران بفرستید.» / \"Send this post to others.\" (voice.md)")
    if EMOJI.search(alltext):
        err.append("emoji found: this page never uses emoji")
    if cap.count("!") > 2:
        warn.append("several «!» marks: reads as sensational")
    if not post.get("alt_text"):
        warn.append("no alt_text")
    return err, warn


def cmd_check(a) -> int:
    post = load_post(a.id)
    old = post.get("caption")
    err, warn = lint(post)
    if post["caption"] != old:
        save_post(post)
    for m in err:
        print(f"  ✗ {m}")
    for m in warn:
        print(f"  ! {m}")
    print("OK" if not err else f"{len(err)} blocking error(s)")
    return 1 if err else 0


# ---------------- list / show ----------------

def cmd_list(a) -> int:
    ensure_dirs()
    for d in sorted(POSTS_DIR.iterdir()):
        p = d / "post.json"
        if not p.exists():
            continue
        post = json.loads(p.read_text(encoding="utf-8"))
        if a.status and post.get("status") != a.status:
            continue
        title = (post.get("slides") or [{}])[0].get("title", "")
        st = post.get("status", "?")
        if st == "approved" and content_hash(post["id"]) != post.get("approval", {}).get("hash"):
            st = "stale"  # edited after approval: needs a new review
        print(f"{post['id']}  {st:<9} {post.get('category', ''):<12} {title[:70]}")
    return 0


def cmd_show(a) -> int:
    post = load_post(a.id)
    cap = post.get("caption", "")
    print(f"== {post['id']} · {post.get('status')} · {post.get('format')} · {post.get('category')}")
    print(f"verification: {post.get('verification')}")
    print("\n-- feed shows (first 125 chars) --")
    print(cap[:125] + (" ... بیشتر" if len(cap) > 125 else ""))
    print("\n-- slides --")
    for i, s in enumerate(post.get("slides", []), 1):
        body = " | ".join(str(v) for k, v in s.items() if k not in ("type", "photo", "source_url"))
        print(f"{i:>2}. [{s.get('type')}] {body}")
    print("\n-- sources --")
    for s in post.get("sources", []):
        print(f"  [{s.get('tier', '?')}] {s.get('name')}  {s.get('url')}")
    files = slide_files(a.id)
    print(f"\n-- rendered: {len(files)} file(s) in {post_dir(a.id) / 'out'}")
    print("\n-- full caption --\n" + cap)
    return 0


# ---------------- approve / reject ----------------

def approve(post_id: str, by: str, expected_hash: str | None = None) -> str:
    """Shared by the terminal flow and the Telegram bot. Returns the approved hash."""
    post = load_post(post_id)
    if post.get("status") == "published":
        raise SystemExit("already published")
    old = post.get("caption")
    err, _ = lint(post)
    if post["caption"] != old:  # caption out of date: save it so the hash covers what will be posted
        save_post(post)
    if err:
        raise SystemExit("cannot approve, blocking errors:\n  " + "\n  ".join(err))
    if not slide_files(post_id):
        raise SystemExit("not rendered yet: run render.py first, then look at the images")
    if post.get("format") == "reel" and not any(f.suffix == ".mp4" for f in media_files(post_id)):
        raise SystemExit("reel has no video yet: run make_reel.py first, then watch it")
    h = content_hash(post_id)
    if expected_hash and not h.startswith(expected_hash):
        raise SystemExit("post changed since the preview was sent; review the new version")
    post["status"] = "approved"
    post["approval"] = {"by": by, "at": now_iso(), "hash": h}
    log_event(post, "approved", by=by, hash=h[:16])
    save_post(post)
    return h


def cmd_approve(a) -> int:
    # Read from the controlling terminal, not stdin, so that an agent or a pipe cannot approve.
    try:
        tty = open("/dev/tty", "r+", encoding="utf-8")
    except OSError:
        raise SystemExit("approve needs a real terminal (or use the Telegram approval bot). "
                         "Agents must not approve posts.")
    post = load_post(a.id)
    tty.write(f"\nApproving {a.id}: «{(post.get('slides') or [{}])[0].get('title', '')}»\n"
              f"Did you look at every image in {post_dir(a.id) / 'out'} and the full caption? "
              f"Type the post id to approve: ")
    tty.flush()
    if tty.readline().strip() != a.id:
        raise SystemExit("not approved")
    h = approve(a.id, by=a.by or "terminal")
    print(f"approved {a.id}  hash {h[:16]}")
    return 0


def cmd_reject(a) -> int:
    post = load_post(a.id)
    post["status"] = "rejected"
    post.pop("approval", None)
    log_event(post, "rejected", note=a.note or "")
    save_post(post)
    print(f"rejected {a.id}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new"); p.add_argument("--from-lead"); p.add_argument("--format", default="carousel", choices=["carousel", "single", "story", "reel"]); p.set_defaults(f=cmd_new)
    p = sub.add_parser("clone"); p.add_argument("id"); p.add_argument("--format", required=True, choices=["carousel", "single", "story", "reel"]); p.set_defaults(f=cmd_clone)
    p = sub.add_parser("check"); p.add_argument("id"); p.set_defaults(f=cmd_check)
    p = sub.add_parser("list"); p.add_argument("--status"); p.set_defaults(f=cmd_list)
    p = sub.add_parser("show"); p.add_argument("id"); p.set_defaults(f=cmd_show)
    p = sub.add_parser("approve"); p.add_argument("id"); p.add_argument("--by"); p.set_defaults(f=cmd_approve)
    p = sub.add_parser("reject"); p.add_argument("id"); p.add_argument("--note"); p.set_defaults(f=cmd_reject)
    a = ap.parse_args()
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
