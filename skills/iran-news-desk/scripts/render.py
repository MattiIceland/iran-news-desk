#!/usr/bin/env python3
"""Render a post's slides to PNG with headless Chrome. No pip packages needed.

    python3 render.py <post-id>          # -> posts/<id>/out/slide-01.png ...
    python3 render.py <post-id> --html   # also keep the HTML for inspection

Chrome is found via $CHROME_PATH, then the usual install locations."""
from __future__ import annotations

import argparse
import urllib.parse
import datetime as dt
import glob
import html
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, SKILL_DIR, brand, compose_caption, fa_digits, jalali_label, load_json, load_post, log_event, post_dir, save_post, source_names, needs_ribbon  # noqa: E402

SIZES = {"carousel": (1080, 1350), "single": (1080, 1350), "story": (1080, 1920), "reel": (1080, 1920)}
KICKERS_CALM = {"یادبود", "به یاد", "در سوگ"}


def find_chrome() -> str:
    cands = [os.environ.get("CHROME_PATH"), shutil.which("google-chrome"), shutil.which("chromium"),
             shutil.which("chromium-browser"), shutil.which("chrome"),
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             *sorted(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome"))]
    for c in cands:
        if c and Path(c).exists():
            return c
    raise SystemExit("Chrome/Chromium not found. Install it or set CHROME_PATH.")


def e(s, digits: bool = True) -> str:
    s = "" if s is None else str(s)
    return html.escape(fa_digits(s) if digits else s)


def page_handle() -> tuple[str, str]:
    cfg = load_json(DATA_DIR / "page.json", {}) or {}
    handle = os.environ.get("NEWS_DESK_HANDLE") or cfg.get("handle") or brand().get("handle") or "@your_page"
    # the crowned Lion and Sun is on every slide; your own file overrides the bundled one
    for p in (DATA_DIR / "emblem.png", SKILL_DIR / brand().get("emblem_file", "assets/lion-sun-crown.png")):
        if p.exists():
            return handle, p.as_uri()
    raise SystemExit("crowned Lion and Sun emblem missing: put a transparent PNG at "
                     f"{DATA_DIR / 'emblem.png'} (see references/design.md)")


def ribbon(post, cls: str) -> str:
    """The Lion and Sun ribbon of the «نور پیروز است» campaign, for political prisoners and Javidnam."""
    if not needs_ribbon(post):
        return ""
    for p in (DATA_DIR / "ribbon.png", SKILL_DIR / "assets" / "ribbon.png"):
        if p.exists():
            return f'<img class="{cls}" src="{p.as_uri()}" alt="">'
    return ""


def flag_emblem(fallback: str) -> str:
    """Emblem on the flag: DATA_DIR/flag-emblem.png if you want a different one, else the page emblem."""
    for p in (DATA_DIR / "flag-emblem.png", SKILL_DIR / "assets" / "flag-emblem.png"):
        if p.exists():
            return p.as_uri()
    return fallback


def flag_image() -> str | None:
    """The whole crowned Lion and Sun flag as one image: DATA_DIR/flag.png overrides assets/flag.png."""
    for p in (DATA_DIR / "flag.png", SKILL_DIR / "assets" / "flag.png"):
        if p.exists():
            return p.as_uri()
    return None


def flag(emblem: str, cls: str = "flagmark") -> str:
    full = flag_image()
    if full:
        return f'<div class="{cls}" role="img" aria-label="Lion and Sun flag"><img class="full" src="{full}" alt=""></div>'
    return (f'<div class="{cls}" role="img" aria-label="Lion and Sun flag"><i></i><i></i><i></i>'
            f'<img src="{flag_emblem(emblem)}" alt=""></div>')


def latin_digits(s) -> str:
    """The big stat number is read with the English line, so it uses English digits."""
    return str(s).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٬", "0123456789,"))


def en(s, tag: str = "div", cls: str = "en") -> str:
    return f'<{tag} class="{cls}" dir="ltr">{e(s, digits=False)}</{tag}>' if s else ""


def stamp_font_css() -> str:
    """Anton (condensed, OFL) for the rubber stamp on portrait cards."""
    f = SKILL_DIR / "assets" / "fonts" / "Anton-Regular-latin.woff2"
    return f'@font-face{{font-family:"Anton";src:url("{f.as_uri()}") format("woff2");}}' if f.exists() else ""


def font_css() -> str:
    local = sorted((SKILL_DIR / "assets" / "fonts").glob("Vazirmatn*.woff2"))
    if local:
        return f'@font-face{{font-family:"Vazirmatn";src:url("{local[0].as_uri()}") format("woff2");font-weight:100 900;}}'
    return '@import url("https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;700;900&display=block");'


def source_line(post) -> tuple[str, str]:
    srcs = source_names(post.get("sources", []))
    if not srcs:
        return "", ""
    return ("منبع: " + "، ".join(fa for fa, _ in srcs),
            "Source: " + ", ".join(en for _, en in srcs))


# generic head-and-shoulders outline for people with no published photo: never a made-up face
SILHOUETTE = ("data:image/svg+xml;utf8," + urllib.parse.quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 360">'
    '<defs><radialGradient id="g" cx="50%" cy="38%" r="70%"><stop offset="0" stop-color="#8a8a8a"/>'
    '<stop offset=".7" stop-color="#3c3c3c"/><stop offset="1" stop-color="#1e1e1e"/></radialGradient></defs>'
    '<rect width="300" height="360" fill="url(#g)"/>'
    '<ellipse cx="150" cy="132" rx="58" ry="68" fill="#0b0b0b"/>'
    '<path d="M126 190h48l6 30c52 10 90 44 96 140H24c6-96 44-130 96-140z" fill="#0b0b0b"/></svg>'))

PORTRAIT_DEFAULTS = {
    "executed": dict(stamp="اعدام به دست جمهوری اسلامی", stamp_en="EXECUTED",
                     footer="نامشان را فراموش نمی‌کنیم",
                     footer_en="We will not forget their names"),
    "at_risk": dict(stamp="در خطر اعدام", stamp_en="AT RISK OF\nEXECUTION", stamp_top="SENTENCED TO DEATH",
                    footer="صدایشان باشید",
                    footer_en="Be their voice"),
}


def portraits_html(post, s, base: Path) -> str:
    """Memorial / warning cards: a photo (or a plain silhouette) per person, a stamp across each."""
    status = s.get("status", "at_risk")
    d = {**PORTRAIT_DEFAULTS.get(status, PORTRAIT_DEFAULTS["at_risk"]), **{k: v for k, v in s.items() if v}}
    people = s.get("people") or []
    top = d.get("stamp_top") or (d.get("date_en", "").upper() if status == "executed" else "")
    stamp_inner = ((f'<small>{e(top, digits=False)}</small>' if top else "")
                   + f'<b>{e(d.get("stamp_en"), digits=False).replace(chr(10), "<br>")}</b>'
                   + f'<span>{e(d.get("stamp"))}</span>')
    cards = ""
    for p in people:
        ph = p.get("photo")
        src = (base / ph).resolve().as_uri() if ph else SILHOUETTE
        pos = p.get("photo_position", "50% 30%")
        cards += (f'<figure class="pcard{"" if ph else " nophoto"}"><div class="pwrap"><div class="pimg">'
                  f'<img src="{src}" alt="" style="object-position:{e(pos, digits=False)}"></div>'
                  f'<div class="stamp st-{status}">{stamp_inner}</div></div>'
                  f'<figcaption><div class="pnameen" dir="ltr">{e(p.get("name_en"), digits=False)}</div>'
                  f'<div class="pname">{e(p.get("name"))}</div>'
                  + (f'<div class="pnote">{e(p["note"])}</div>' if p.get("note") else "")
                  + "</figcaption></figure>")
    n = len(people)
    cols = 1 if n == 1 else 2 if n in (2, 4) else 3
    out = en(d.get("title_en"), "div", "en h2en") + f'<h2>{e(d.get("title"))}</h2>'
    if d.get("subtitle_en"):
        out += f'<div class="psub en2" dir="ltr">{e(d["subtitle_en"], digits=False)}</div>'
    if d.get("subtitle"):
        out += f'<div class="psub fa2">{e(d["subtitle"])}</div>'
    out += f'<div class="pgrid c{cols} n{n}">{cards}</div>'
    where = " · ".join(x for x in [e(d.get("date")), e(d.get("place"))] if x)
    where_en = " · ".join(x for x in [d.get("date_en", ""), d.get("place_en", "")] if x)
    if where or where_en:
        out += (f'<div class="pwhere"><span>{where}</span>'
                + (f'<span class="dot">·</span><span dir="ltr">{e(where_en, digits=False)}</span>' if where_en else "") + "</div>")
    out += (f'<div class="pfoot"><span dir="ltr">{e(d.get("footer_en"), digits=False)}</span>'
            f'<span>{e(d.get("footer"))}</span></div>')
    if d.get("photo_credit"):
        out += f'<div class="pcredit">{e(d["photo_credit"], digits=False)}</div>'
    return out


def slide_html(post, s, idx, total, handle, emblem, base: Path) -> str:
    t = s.get("type", "body")
    src_fa, src_en = source_line(post)
    num = f"{fa_digits(idx)}/{fa_digits(total)}" if total > 1 else ""
    unconfirmed = post.get("verification", {}).get("status") == "unconfirmed"
    inner = ""
    if t == "cover":
        inner += flag(emblem, "flagmark big") + ribbon(post, "ribbon big")
        k, k_en = s.get("kicker", ""), s.get("kicker_en", "")
        if unconfirmed:
            inner += '<span class="badge-unconfirmed">تأییدنشده · <span dir="ltr">UNCONFIRMED</span></span>'
        if k:
            inner += (f'<span class="kicker{" calm" if k in KICKERS_CALM else ""}">'
                      + (f'<span dir="ltr">{e(k_en, digits=False)}</span> <span class="sep">|</span> ' if k_en else "")
                      + f'{e(k)}</span>')
        inner += en(s.get("title_en"), "div", "en h1en") + f'<h1>{e(s.get("title"))}</h1>'
        if s.get("subtitle"):
            inner += en(s.get("subtitle_en"), "div", "en suben") + f'<div class="sub">{e(s["subtitle"])}</div>'
        d = dt.date.today()
        inner += (f'<div class="date"><span dir="ltr">{e(s.get("date_en") or d.strftime("%-d %B %Y"), digits=False)}</span>'
                  f' · {e(s.get("date") or jalali_label())}</div>')
        src_fa = src_en = ""
    elif t == "quote":
        inner += '<div class="mark">«</div>' + en(s.get("text_en"), "blockquote", "en qen")
        inner += f'<blockquote>{e(s.get("text"))}</blockquote>'
        inner += ('<div class="who">' + (f'<span dir="ltr">{e(s.get("who_en"), digits=False)}</span><br>' if s.get("who_en") else "")
                  + f'<span class="whofa">{e(s.get("who"))}</span></div>')
        inner += ('<div class="where">' + (f'<span dir="ltr">{e(s["where_en"], digits=False)}</span> · ' if s.get("where_en") else "")
                  + f'{e(s.get("where"))}</div>')
        src_fa = src_en = ""
    elif t == "memorial":
        photo = s.get("photo")
        inner += (f'<img class="photo" src="{(base / photo).resolve().as_uri()}">' if photo
                  else f'<div class="noPhoto"><img src="{emblem}" alt=""></div>')
        inner += en(s.get("name_en"), "div", "en nameen") + f'<div class="name">{e(s.get("name"))}</div>'
        meta = " · ".join(x for x in [f"{e(s['age'])} ساله" if s.get("age") else "", e(s.get("city")), e(s.get("date"))] if x)
        meta_en = " · ".join(x for x in [f"Age {s['age']}" if s.get("age") else "", s.get("city_en", ""), s.get("date_en", "")] if x)
        inner += en(" · ".join(x for x in [meta_en, f"Charge: {s['charge_en']}" if s.get("charge_en") else ""] if x), "div", "en metaen")
        inner += f'<div class="meta">{meta}' + (f'<br>اتهام: {e(s["charge"])}' if s.get("charge") else "") + "</div>"
        if s.get("text"):
            inner += en(s.get("text_en"), "p", "en texten") + f'<p class="text">{e(s["text"])}</p>'
    elif t == "portraits":
        inner += portraits_html(post, s, base)
        src_fa = src_en = ""
    elif t == "video":
        # transparent overlay: make_reel.py lays the clip underneath. Nothing is written over
        # footage: warning, caption and credit belong on the text slides around it.
        src_fa = src_en = ""
        corner = flag(emblem) + ribbon(post, "ribbon")
        return f'<section class="slide video"><div class="flag"><i></i><i></i><i></i></div>{corner}</section>'
    elif t == "photo":
        if s.get("title"):
            inner += en(s.get("title_en"), "div", "en h2en") + f'<h2>{e(s["title"])}</h2>'
        pos = s.get("photo_position", "50% 50%")
        inner += (f'<figure class="pphoto"><img src="{(base / s["photo"]).resolve().as_uri()}" alt="" '
                  f'style="object-position:{e(pos, digits=False)}"></figure>')
        if s.get("caption"):
            inner += en(s.get("caption_en"), "div", "en pcapen") + f'<div class="pcap">{e(s["caption"])}</div>'
        if s.get("photo_credit"):
            inner += f'<div class="pcredit">{e(s["photo_credit"], digits=False)}</div>'
        src_fa = src_en = ""
    elif t == "stat":
        inner += f'<div class="number">{e(latin_digits(s.get("number_en") or s.get("number", "")), digits=False)}</div>' + en(s.get("label_en"), "div", "en labelen")
        inner += f'<div class="label">{e(s.get("label"))}</div>'
        if s.get("source"):
            src_fa, src_en = "منبع: " + s["source"], ("Source: " + s["source_en"]) if s.get("source_en") else ""
    elif t == "recap":
        items, items_en = s.get("items", []), s.get("items_en") or []
        inner += en(s.get("title_en"), "div", "en h2en") + f'<h2>{e(s.get("title"))}</h2>' + "<ol>"
        inner += "".join(f'<li><div>{en(items_en[j] if j < len(items_en) else "", "div", "en lien")}<div class="lifa">{e(x)}</div></div></li>'
                         for j, x in enumerate(items)) + "</ol>"
    elif t == "cta":
        inner += en(s.get("text_en"), "p", "en ctaen") + f'<p class="text">{e(s.get("text"))}</p>'
        src_fa = src_en = ""
    else:
        if s.get("title"):
            inner += en(s.get("title_en"), "div", "en h2en") + f'<h2>{e(s["title"])}</h2>'
        inner += en(s.get("text_en"), "p", "en texten") + f'<p class="text">{e(s.get("text"))}</p>'
    if s.get("source") and t not in ("stat", "cover", "quote", "cta", "video"):
        # a slide can name its own source (e.g. one fact from a different outlet than the rest)
        src_fa, src_en = "منبع: " + s["source"], ("Source: " + s["source_en"]) if s.get("source_en") else ""
    if src_fa:
        inner += ('<div class="src">' + (f'<span dir="ltr">{e(src_en, digits=False)}</span><br>' if src_en else "")
                  + f'{e(src_fa)}</div>')
    corner = (flag(emblem) + ribbon(post, "ribbon")) if t != "cover" else ""
    foot = f'<div class="foot"><span class="handle">{e(handle, digits=False)}</span><span>{num}</span></div>'
    return f'<section class="slide {t}"><div class="flag"><i></i><i></i><i></i></div>{corner}{inner}{foot}</section>'


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("post_id")
    ap.add_argument("--html", action="store_true")
    a = ap.parse_args()

    post = load_post(a.post_id)
    if post.get("status") == "published":
        raise SystemExit("already published; make a new post (e.g. a correction) instead")
    fmt = post.get("format", "carousel")
    w, h = SIZES[fmt]
    slides = post.get("slides") or []
    if not slides:
        raise SystemExit("post has no slides")
    handle, emblem = page_handle()
    base = post_dir(a.post_id)
    out = base / "out"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    css = (SKILL_DIR / "templates" / "theme.css").read_text(encoding="utf-8")
    chrome = find_chrome()

    for i, s in enumerate(slides, 1):
        doc = (f'<!DOCTYPE html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><style>{font_css()}\n{stamp_font_css()}\n'
               f':root{{--w:{w}px;--h:{h}px}}{css}</style></head>'
               f'<body class="{fmt}{" story" if fmt == "reel" else ""}{" vbody" if s.get("type") == "video" else ""}">'
               f'{slide_html(post, s, i, len(slides), handle, emblem, base)}</body></html>')
        if s.get("type") == "video" and fmt != "reel":
            raise SystemExit(f"slide {i}: video slides only work in a reel (format \"reel\")")
        hp = out / f"slide-{i:02d}.html"
        hp.write_text(doc, encoding="utf-8")
        png = out / f"slide-{i:02d}.png"
        cmd = [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
               "--force-device-scale-factor=1", f"--window-size={w},{h}",
               "--virtual-time-budget=8000", "--allow-file-access-from-files",
               *(["--default-background-color=00000000"] if s.get("type") == "video" else []),
               f"--screenshot={png}", hp.as_uri()]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if not png.exists():
            raise SystemExit(f"render failed for slide {i}:\n{r.stderr[-2000:]}")
        if not a.html:
            hp.unlink()
        print(png)

    # any re-render voids an earlier approval: the human approves what they saw, nothing else
    post["caption"] = compose_caption(post)
    post["status"] = "ready"
    post.pop("approval", None)
    log_event(post, "rendered", slides=len(slides))
    save_post(post)
    return 0


if __name__ == "__main__":
    sys.exit(main())
