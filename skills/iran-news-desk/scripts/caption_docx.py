#!/usr/bin/env python3
"""Write a post's caption as a Word file (out/caption.docx), so it copies cleanly:
one paragraph per caption line, Persian paragraphs right-to-left, English left-to-right.

    python3 caption_docx.py <id>      # render.py also writes it on every render
"""
from __future__ import annotations

import re
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from common import compose_caption, load_post, post_dir

PERSIAN = re.compile(r"[؀-ۿ]")


def _rtl(paragraph) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1")
    ppr.append(bidi)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for run in paragraph.runs:
        rpr = run._r.get_or_add_rPr()
        rtl = OxmlElement("w:rtl")
        rtl.set(qn("w:val"), "1")
        rpr.append(rtl)


def write_caption_docx(post: dict, path) -> None:
    caption = post.get("caption") or compose_caption(post)
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Vazirmatn"
    style.font.size = Pt(12)
    rfonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), "Vazirmatn")
    for line in caption.split("\n"):
        p = doc.add_paragraph()
        if line:
            run = p.add_run(line)
            run.font.name = "Vazirmatn"
            run.font.size = Pt(12)
        p.paragraph_format.space_after = Pt(0)
        latin = len(re.findall(r"[A-Za-z]", line))
        if PERSIAN.search(line) and len(PERSIAN.findall(line)) >= latin:
            _rtl(p)
    doc.save(str(path))


def main() -> int:
    post = load_post(sys.argv[1])
    out = post_dir(sys.argv[1]) / "out" / "caption.docx"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_caption_docx(post, out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
