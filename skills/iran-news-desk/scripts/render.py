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


# where the flag and ribbon sit on a video slide (1080x1920 boxes), in order of preference
CORNERS = {"tl": (90, 190, 400, 350), "tr": (680, 190, 990, 350), "bl": (90, 1770, 400, 1910), "br": (680, 1770, 990, 1910)}


def auto_corner(video: Path, slide: dict) -> str:
    """Pick the corner where the flag and ribbon cover no face in the clip.

    Samples about one frame a second, finds faces (OpenCV, frontal and profile), maps them onto the
    1080x1920 reel frame the way make_reel.py lays the clip out, and returns the corner that a face
    touches in the fewest frames (ties: tl, tr, bl, br). Without OpenCV it returns "tl"."""
    try:
        import cv2
    except ImportError:
        print("  ! opencv not installed: flag stays top-left on the video slide; check it is not on a face")
        return "tl"
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w, h = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    if not (n and w and h):
        return "tl"
    if w / h < 0.7:   # 9:16 clip: fills the frame (cover)
        sc = max(1080 / w, 1920 / h); ox, oy = (1080 - w * sc) / 2, (1920 - h * sc) / 2
    else:             # landscape clip: fitted to the width, centred
        sc = min(1080 / w, 1920 / h); ox, oy = (1080 - w * sc) / 2, (1920 - h * sc) / 2
    cas = [cv2.CascadeClassifier(cv2.data.haarcascades + f) for f in
           ("haarcascade_frontalface_default.xml", "haarcascade_profileface.xml")]
    hits = {k: 0 for k in CORNERS}
    step = max(1, int(fps))
    for i in range(0, n, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, fr = cap.read()
        if not ok:
            continue
        g = cv2.equalizeHist(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY))
        faces = []
        for c in cas:
            for img, flip in ((g, False), (cv2.flip(g, 1), True)):
                for (x, y, fw, fh) in c.detectMultiScale(img, 1.1, 5, minSize=(int(w * .08), int(w * .08))):
                    if flip:
                        x = w - x - fw
                    m = .25 * fw  # forehead, hair and chin around the detected box
                    faces.append((ox + (x - m) * sc, oy + (y - m * 1.6) * sc, ox + (x + fw + m) * sc, oy + (y + fh + m) * sc))
        for k, (a, b, c2, d) in CORNERS.items():
            if any(fx0 < c2 and fx1 > a and fy0 < d and fy1 > b for fx0, fy0, fx1, fy1 in faces):
                hits[k] += 1
    cap.release()
    best = min(CORNERS, key=lambda k: hits[k])
    print(f"  video slide: flag corner {best} (frames with a face under each corner: {hits})")
    return best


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
    """Anton (main word) and Oswald (date, small lines) for the rubber stamp on portrait slides."""
    f = SKILL_DIR / "assets" / "fonts" / "Anton-Regular-latin.woff2"
    local = f'@font-face{{font-family:"Anton";src:url("{f.as_uri()}") format("woff2");}}' if f.exists() else ""
    return '@import url("https://fonts.googleapis.com/css2?family=Anton&family=Oswald:wght@600&display=block");\n' + local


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
    "executed": dict(footer="نامشان را فراموش نمی‌کنیم", footer_en="We will not forget their names"),
    "at_risk": dict(footer="صدایشان باشید", footer_en="Be their voice"),
}

# "Mehr e Pahlavi" stamp: wording per variant (see references/design.md, "Stamp")
STAMP_TEXT = {
    ("executed", "en", 1): ("EXECUTED", ["MURDERED BY THE TERRORIST REGIME", "OF THE ISLAMIC REPUBLIC"]),
    ("executed", "en", 2): ("EXECUTED", ["MURDERED BY THE TERRORIST REGIME", "OF THE ISLAMIC REPUBLIC"]),
    ("executed", "fa", 1): ("اعدام شد", ["به دست رژیم تروریستی", "جمهوری اسلامی به قتل رسید"]),
    ("executed", "fa", 2): ("اعدام شدند", ["به دست رژیم تروریستی", "جمهوری اسلامی به قتل رسیدند"]),
    ("at_risk", "en", 1): ("DEATH SENTENCE", ["AT RISK OF EXECUTION"]),
    ("at_risk", "en", 2): ("DEATH SENTENCE", ["AT RISK OF EXECUTION"]),
    ("at_risk", "fa", 1): ("حکم اعدام", ["در خطر اجرای حکم"]),
    ("at_risk", "fa", 2): ("حکم اعدام", ["در خطر اجرای حکم"]),
}

# worn ink: fine speckle + mid-size broken patches + soft density patches, dark halo under the ink
STAMP_FILTER = (
    '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><filter id="worn" x="-15%" y="-15%" width="130%" height="130%" color-interpolation-filters="sRGB">'
    '<feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="1" seed="4" result="fine"/>'
    '<feColorMatrix in="fine" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  -16 0 0 0 12" result="h1"/>'
    '<feTurbulence type="fractalNoise" baseFrequency="0.09" numOctaves="2" seed="9" result="mid"/>'
    '<feColorMatrix in="mid" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  -22 0 0 0 16" result="h2"/>'
    '<feTurbulence type="fractalNoise" baseFrequency="0.018" numOctaves="2" seed="13" result="coarse"/>'
    '<feColorMatrix in="coarse" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0.6 0 0 0 0.68" result="patch"/>'
    '<feComposite in="h1" in2="h2" operator="arithmetic" k1="1" result="hh"/>'
    '<feComposite in="hh" in2="patch" operator="arithmetic" k1="1" result="mask"/>'
    '<feComposite in="SourceGraphic" in2="mask" operator="in" result="ink"/>'
    '<feGaussianBlur in="SourceAlpha" stdDeviation="8" result="b"/>'
    '<feColorMatrix in="b" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 0.55 0" result="halo"/>'
    '<feMerge><feMergeNode in="halo"/><feMergeNode in="ink"/></feMerge></filter></svg>')

# fit the stamp text (main word fills the inner width) and place the stamp; runs before the screenshot
STAMP_JS = """<script>
document.fonts.ready.then(()=>{document.querySelectorAll('.mstamp').forEach(s=>{
 const box=s.querySelector('.ink2'),cs=getComputedStyle(box);
 const inner=box.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight);
 const set=(els,f)=>els.forEach(x=>x.style.fontSize=f+'px'),wid=els=>Math.max(...els.map(x=>x.scrollWidth));
 const m=[s.querySelector('.main')];set(m,100);const mf=100*inner*0.98/wid(m);set(m,mf);
 const fa=s.classList.contains('fa');
 const sm=[...s.querySelectorAll('.small')],dt=[s.querySelector('.date')].filter(Boolean);
 let f=mf*(fa?.3:.42);set(sm,f);if(wid(sm)>inner)set(sm,f*inner/wid(sm));
 if(dt.length){f=mf*(fa?.32:.48);set(dt,f);if(wid(dt)>inner)set(dt,f*inner/wid(dt));}
 if(!s.classList.contains('single')||s.classList.contains('tstamp'))return;
 const g=s.closest('.pblock'),gr=g.getBoundingClientRect(),r=g.querySelector('.pimg').getBoundingClientRect();
 s.style.left=(r.right-gr.left-s.offsetWidth*0.72)+'px';s.style.top=(r.bottom-gr.top-s.offsetHeight-14)+'px';
});document.body.dataset.stamped=1;});
</script>"""


def stamp_html(post, s, status: str, n: int) -> str:
    """One red rubber stamp for the whole slide: date line, rule, main word, rule, 1-2 small lines."""
    lang = s.get("stamp_lang", "en")
    main, small = STAMP_TEXT[(status, lang, 1 if n == 1 else 2)]
    small = s.get("stamp_lines_en" if lang == "en" else "stamp_lines") or small
    if lang == "en":
        date = " · ".join(x for x in [s.get("date_en", ""), s.get("place_en", "")] if x).upper()
        txt = lambda x: e(x, digits=False)
    else:
        date = " · ".join(x for x in [s.get("date", ""), s.get("place", "")] if x)
        txt = e
    width = 432 if n == 1 else 520 if n in (2, 4) else 420
    t = width * .022
    v = (f"width:{width}px;transform:rotate({s.get('stamp_rotate', -4 if n == 1 else -3)}deg);--t:{t:.1f}px;--t2:{t/3:.1f}px;"
         f"--g:{t*.7:.1f}px;--r:{width*.02:.1f}px;--rule:{t*.55:.1f}px;--pad:{width*.035:.1f}px {width*.045:.1f}px")
    pos = s.get("stamp_pos") or "top"
    return (f'<div class="mstamp {lang} {"single" if n == 1 else "multi"} at-{pos}" style="{v}"><div class="back"></div><div class="ink" style="filter:url(#worn)"><div class="ink2">'
            + (f'<div class="date">{txt(date)}</div><hr>' if date else "")
            + f'<div class="main">{txt(main)}</div><hr>'
            + "".join(f'<div class="small">{txt(x)}</div>' for x in small)
            + "</div></div></div>")


def stamp_pos_for(photo: Path) -> str:
    """Stamp over the top or the bottom of a single portrait: never over the face.
    Finds the face (OpenCV); a face in the upper half sends the stamp to the bottom. No face found: bottom."""
    try:
        import cv2
        img = cv2.imread(str(photo))
        g = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        h = g.shape[0]
        c = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces = c.detectMultiScale(g, 1.1, 5, minSize=(int(g.shape[1] * .08),) * 2)
    except Exception:
        return "bottom"
    if len(faces) == 0:
        return "bottom"
    x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])  # the biggest face is the person; smaller hits are noise
    cy = (y + fh / 2) / h
    pos = "top" if cy > .55 else "bottom"
    print(f"  portrait: face centre at {cy:.0%} of the photo height, stamp {pos}")
    return pos


def portraits_html(post, s, base: Path) -> str:
    """Memorial / warning cards: a photo (or a plain silhouette) per person and one red stamp for the slide.
    Executed: black-and-white photos with a black mourning band across the corner. Death sentence: colour, no band."""
    status = s.get("status", "at_risk")
    d = {**PORTRAIT_DEFAULTS.get(status, PORTRAIT_DEFAULTS["at_risk"]), **{k: v for k, v in s.items() if v}}
    people = s.get("people") or []
    bw = status == "executed"
    cards = ""
    for p in people:
        ph = p.get("photo")
        src = (base / ph).resolve().as_uri() if ph else SILHOUETTE
        pos = p.get("photo_position", "50% 30%")
        cards += (f'<figure class="pcard{"" if ph else " nophoto"}{" bw" if bw else ""}"><div class="pwrap"><div class="pimg">'
                  f'<img src="{src}" alt="" style="object-position:{e(pos, digits=False)}">'
                  + ('<div class="mourn"><i></i></div>' if bw else "") + '</div></div>'
                  f'<figcaption><div class="pnameen" dir="ltr">{e(p.get("name_en"), digits=False)}</div>'
                  f'<div class="pname">{e(p.get("name"))}</div>'
                  + (f'<div class="pnote">{e(p["note"])}</div>' if p.get("note") else "")
                  + "</figcaption></figure>")
    n = len(people)
    if n == 1 and not s.get("stamp_pos") and people[0].get("photo"):
        s = {**s, "stamp_pos": stamp_pos_for(base / people[0]["photo"])}
    cols = 1 if n == 1 else 2 if n == 2 else 4 if n == 4 else 3
    out = en(d.get("title_en"), "div", "en h2en") + f'<h2>{e(d.get("title"))}</h2>'
    if d.get("subtitle_en"):
        out += f'<div class="psub en2" dir="ltr">{e(d["subtitle_en"], digits=False)}</div>'
    if d.get("subtitle"):
        out += f'<div class="psub fa2">{e(d["subtitle"])}</div>'
    out += (f'<div class="pblock">{STAMP_FILTER}<div class="pgrid c{cols} n{n}">{cards}</div>'
            + (stamp_html(post, s, status, n) if n and s.get("stamp", True) is not False else "") + "</div>")
    out += (f'<div class="pfoot"><span dir="ltr">{e(d.get("footer_en"), digits=False)}</span>'
            f'<span>{e(d.get("footer"))}</span></div>')
    if d.get("photo_credit"):
        out += f'<div class="pcredit">{e(d["photo_credit"], digits=False)}</div>'
    return out + STAMP_JS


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
        pos = s.get("corner") or auto_corner(base / s["video"], s)
        return f'<section class="slide video corner-{pos}"><div class="flag"><i></i><i></i><i></i></div>{corner}</section>'
    elif t == "photo":
        if s.get("title"):
            inner += en(s.get("title_en"), "div", "en h2en") + f'<h2>{e(s["title"])}</h2>'
        pos = s.get("photo_position", "50% 50%")
        tall = ""
        try:  # a portrait-shaped photo (a face) keeps its shape: never squeezed into a strip across the eyes
            from PIL import Image as _Im
            with _Im.open(base / s["photo"]) as _im:
                tall = " tall" if _im.height > _im.width * 0.85 else ""
        except Exception:
            pass
        fig = (f'<figure class="pphoto{tall}"><img src="{(base / s["photo"]).resolve().as_uri()}" alt="" '
               f'style="object-position:{e(pos, digits=False)}"></figure>')
        if s.get("terrorist"):
            # regime officials: a red TERRORIST stamp over the lower part of the photo, never over the face
            w = 320
            t = w * .022
            v = (f"width:{w}px;transform:translateX(-50%) rotate({s.get('stamp_rotate', -6)}deg);--t:{t:.1f}px;--t2:{t/3:.1f}px;"
                 f"--g:{t*.7:.1f}px;--r:{w*.02:.1f}px;--rule:{t*.55:.1f}px;--pad:{w*.035:.1f}px {w*.045:.1f}px")
            # terrorist: "regime" (officials) or "irgc" (IRGC commanders), wording fixed by the page owner
            lines = s.get("stamp_lines_en") or (["MEMBER OF", "IRGC TERRORIST ENTITY"] if s.get("terrorist") == "irgc"
                                                else ["OF THE ISLAMIC", "REPUBLIC REGIME"])
            stamp = (f'<div class="mstamp en single tstamp" style="{v}"><div class="back"></div><div class="ink" style="filter:url(#worn)"><div class="ink2">'
                     f'<div class="main">TERRORIST</div><hr>' + "".join(f'<div class="small">{e(x, digits=False)}</div>' for x in lines)
                     + "</div></div></div>")
            fig = f'<div class="tblock{tall}">{STAMP_FILTER}{fig}{stamp}</div>' + STAMP_JS
        inner += fig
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
    # the caption also goes out as a Word file: plain text loses its layout when copied
    from caption_docx import write_caption_docx
    write_caption_docx(post, post_dir(a.post_id) / "out" / "caption.docx")
    (post_dir(a.post_id) / "out" / "caption.txt").write_text(post["caption"], encoding="utf-8")
    post["status"] = "ready"
    post.pop("approval", None)
    log_event(post, "rendered", slides=len(slides))
    save_post(post)
    return 0


if __name__ == "__main__":
    sys.exit(main())
