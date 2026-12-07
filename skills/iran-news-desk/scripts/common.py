"""Shared helpers for the iran-news-desk scripts. Standard library only."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import os
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("NEWS_DESK_HOME", Path.home() / "iran-news-desk-data")).expanduser()
POSTS_DIR = DATA_DIR / "posts"
INBOX = DATA_DIR / "inbox.jsonl"
SEEN = DATA_DIR / "seen.json"

STATUSES = ("draft", "ready", "approved", "rejected", "published")


def ensure_dirs() -> None:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)


def load_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save_json(path: Path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def post_dir(post_id: str) -> Path:
    if not post_id or "/" in post_id or ".." in post_id:
        raise SystemExit(f"bad post id: {post_id!r}")
    return POSTS_DIR / post_id


def load_post(post_id: str) -> dict:
    p = post_dir(post_id) / "post.json"
    post = load_json(p)
    if post is None:
        raise SystemExit(f"no such post: {post_id} ({p})")
    return post


def save_post(post: dict) -> None:
    save_json(post_dir(post["id"]) / "post.json", post)


def slide_files(post_id: str) -> list[Path]:
    return sorted((post_dir(post_id) / "out").glob("slide-*.png"))


def reel_file(post_id: str) -> Path:
    return post_dir(post_id) / "out" / "reel.mp4"


def media_files(post_id: str) -> list[Path]:
    """Everything that would be published: slide images, plus the video for a reel."""
    files = slide_files(post_id)
    if reel_file(post_id).exists():
        files.append(reel_file(post_id))
    return files


def brand() -> dict:
    return load_json(SKILL_DIR / "config" / "brand.json", {}) or {}


RIBBON_TOPICS = re.compile(r"جاویدنام|زندانی(ان)?\s+سیاسی|political\s+prisoner|javidnam", re.I)


def needs_ribbon(post: dict) -> bool:
    """Lion and Sun ribbon («نور پیروز است») on posts about political prisoners and Javidnam.
    Set "ribbon": true / false in post.json to override the automatic choice."""
    if "ribbon" in post:
        return bool(post["ribbon"])
    blob = json.dumps([post.get("slides"), post.get("caption_en"), post.get("caption_fa")], ensure_ascii=False)
    return bool(RIBBON_TOPICS.search(blob))


def source_names(srcs, limit=3):
    """(fa, en) name pairs, each outlet once: several articles from one outlet count as one source."""
    out = []
    for x in srcs:
        pair = (x.get("name", ""), x.get("name_en") or x.get("name", ""))
        if pair[0] and pair not in out:
            out.append(pair)
    return out[:limit]


def compose_caption(post: dict) -> str:
    """Short English caption first, then Persian, then sources, then the fixed hashtags.
    Built from caption_en / caption_fa so the order and hashtags are always the same."""
    b = brand()
    en = (post.get("caption_en") or "").strip()
    fa = (post.get("caption_fa") or "").strip()
    parts = {"en": en, "fa": fa}
    blocks = [parts[k] for k in b.get("caption_order", ["en", "fa"]) if parts.get(k)]
    srcs = post.get("sources") or []
    if srcs:
        uniq = source_names(srcs)
        en_names = ", ".join(en for _, en in uniq)
        fa_names = "، ".join(fa for fa, _ in uniq)
        blocks.append(f"Source: {en_names}\nمنبع: {fa_names}")
    tags = list(b.get("hashtags_fixed", []))
    extra = post.get("hashtag_extra")
    if extra:
        extra = extra if extra.startswith("#") else "#" + extra
        if extra not in tags:
            tags.append(extra)
    if tags:
        blocks.append(" ".join(tags))
    return "\n\n".join(blocks)


def content_hash(post_id: str) -> str:
    """Hash of everything that would be published: the text fields and the rendered media.
    Status, approval and history fields are excluded so that approving does not change the hash."""
    post = load_post(post_id)
    publishable = {k: post.get(k) for k in ("format", "slides", "caption", "alt_text", "sources")}
    h = hashlib.sha256(json.dumps(publishable, ensure_ascii=False, sort_keys=True).encode())
    for f in media_files(post_id):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()


def log_event(post: dict, event: str, **extra) -> None:
    post.setdefault("history", []).append(
        {"at": now_iso(), "event": event, **extra}
    )


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


# ---------- Persian digits and Jalali dates ----------

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa_digits(s) -> str:
    return str(s).translate(_FA_DIGITS)


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100
            + (gy2 + 399) // 400 + gd + g_d_m[gm - 1])
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + days // 31, 1 + days % 31
    else:
        jm, jd = 7 + (days - 186) // 30, 1 + (days - 186) % 30
    return jy, jm, jd


JALALI_MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
                 "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]


def jalali_label(d: _dt.date | None = None, with_gregorian: bool = False) -> str:
    d = d or _dt.date.today()
    jy, jm, jd = gregorian_to_jalali(d.year, d.month, d.day)
    s = f"{fa_digits(jd)} {JALALI_MONTHS[jm - 1]} {fa_digits(jy)}"
    if with_gregorian:
        s += f" ({d.isoformat()})"
    return s


def env(name: str, required: bool = True) -> str | None:
    v = os.environ.get(name)
    if required and not v:
        raise SystemExit(f"environment variable {name} is not set (see README, section «انتشار»)")
    return v
