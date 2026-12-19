"""Make a small demo library to try Library with (and to take its screenshots).

    python tools/make_demo.py ~/Demo/Documents
    LIBRARY_HOME=~/Demo/Documents/.library python -m library     # uses only the demo, not your own index

Everything here is made up, apart from the public-domain book titles. Needs PyMuPDF.
"""
import json
import os
import sys
import textwrap
import zipfile
from pathlib import Path

import pymupdf

BOOKS = [  # title, author, year, background, ink, accent
    ("Meditations", "Marcus Aurelius", "c. 180", "#1f3a34", "#f1ead8", "#c9a227"),
    ("Walden", "Henry David Thoreau", "1854", "#e9e1cc", "#22311f", "#5f7f3a"),
    ("The Art of War", "Sun Tzu", "5th c. BC", "#8c2f22", "#f6ecd9", "#1b1b1b"),
    ("The Republic", "Plato", "c. 375 BC", "#f2efe6", "#1d2433", "#b0412e"),
    ("On the Origin of Species", "Charles Darwin", "1859", "#2d4a6b", "#f4efe2", "#e0b65a"),
    ("The Wealth of Nations", "Adam Smith", "1776", "#ead9b8", "#3a2414", "#8a5a2b"),
    ("The Prince", "Niccolò Machiavelli", "1532", "#15161a", "#eae6dc", "#b8963e"),
    ("Middlemarch", "George Eliot", "1871", "#6b3f5e", "#f7efe9", "#e7b7a3"),
]

NOTES = {
    "Reading list.md": "---\ntags: [reading]\n---\n# Reading list\n\nStarted *Walden* this week. Next: *Middlemarch*, then *The Republic*.\n\n- Notes go under Books/\n- One quote per chapter\n",
    "Weekly review.md": "# Weekly review\n\nWhat went well: shipped the transit survey summary. What didn't: too many tabs open.\nNext week: finish the community library brief, book the venue.\n",
    "Design principles.md": "# Design principles\n\n1. Show the real thing first.\n2. One idea per screen.\n3. Quiet colour, loud type.\n4. Every number has a source.\n",
    "Jeepney route notes.md": "# Jeepney route notes\n\nCubao to Quiapo takes 40 minutes at 7 AM and 25 at 10 AM. Most riders transfer at Araneta.\nFare matrix photo in /Study. Ask drivers about the new stops.\n",
    "Ideas.md": "# Ideas\n\n- A lending shelf for the barangay hall\n- Habit tracker that greys out on rest days\n- Weekly digest of transit news\n",
    "Meeting — library committee.md": "# Meeting: library committee\n\nAttendees: Ana, Ben, Carla. Decided: open Saturdays 9–12. Budget draft due Friday.\n",
}

DOCS = {  # path: text, as PDF (multi-page) or .docx or .md/.txt/.csv
    "Work/Community library brief.docx": "Community library brief. Goal: a small lending library in the barangay hall, open Saturday mornings, run by volunteers. Budget: shelves, a laptop, and 300 donated books. Timeline: soft opening in March.",
    "Work/Volunteer schedule.csv": "Saturday,Morning,Afternoon\nMarch 7,Ana,Ben\nMarch 14,Carla,Ana\nMarch 21,Ben,Carla\n",
    "Work/Budget 2026.csv": "Item,Amount (PHP)\nShelves,12000\nLaptop,28000\nSignage,3500\nSnacks for volunteers,2400\n",
    "Work/Reports/Quarterly report.pdf": "Quarterly report. Visitors rose from 120 to 310 a month after Saturday hours were added. Most borrowed: children's books and exam reviewers. Next quarter: a reading hour for kids and a donation drive.",
    "Study/Transit survey summary.pdf": "Transit survey summary. 214 commuters answered. Median one-way trip: 62 minutes. Most common complaint: waiting for a jeepney that has room. Most wanted change: dedicated stops with shade.",
    "Study/Research proposal.pdf": "Research proposal: how shaded stops change waiting behaviour at jeepney stops in Quezon City. Method: observation at six stops over four weeks, before and after temporary shade is added.",
    "Study/Statistics cheat sheet.txt": "Mean, median, mode. Standard deviation measures spread. A p-value is the chance of data this extreme if nothing is going on. Correlation is not causation.",
    "Personal/Lease agreement (sample).pdf": "Lease agreement (sample). This sample agreement is between a landlord and a tenant for a one-bedroom unit. Monthly rent, deposit, and house rules are listed below.",
    "Personal/Trip plan — Baguio.md": "# Trip plan: Baguio\n\nBus at 6 AM from Cubao. Stay two nights. Visit the Mines View park, the market, and the botanical garden.\n",
}


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def book_pdf(path, title, author, year, bg, ink, accent, pages=24):
    doc = pymupdf.open()
    w, h = 432, 648
    page = doc.new_page(width=w, height=h)
    page.draw_rect(page.rect, color=None, fill=rgb(bg))
    page.draw_rect(pymupdf.Rect(36, 36, w - 36, h - 36), color=rgb(accent), width=1.2)
    page.draw_line((72, 300), (w - 72, 300), color=rgb(accent), width=2)
    page.draw_circle((w / 2, 470), 46, color=rgb(accent), width=1.2)
    page.draw_circle((w / 2, 470), 30, color=None, fill=rgb(accent))
    # the largest size at which no word has to break and the title takes at most two lines
    for size in range(60, 24, -2):
        width = lambda t: pymupdf.get_text_length(t, "tiro", size)
        if max(width(word) for word in title.split()) > w - 112:
            continue
        lines, line = 1, ""
        for word in title.split():
            if line and width(line + " " + word) > w - 112:
                lines, line = lines + 1, word
            else:
                line = (line + " " + word).strip()
        if lines > 2:
            continue
        shape = page.new_shape()
        if shape.insert_textbox(pymupdf.Rect(56, 300 - lines * size * 1.75, w - 56, 300), title, fontname="tiro",
                                fontsize=size, color=rgb(ink), align=1) >= 0:
            shape.commit()
            break
    else:
        raise ValueError(f"title does not fit: {title}")
    page.insert_textbox(pymupdf.Rect(56, 318, w - 56, 360), author.upper(), fontname="helv", fontsize=15, color=rgb(ink), align=1)
    page.insert_textbox(pymupdf.Rect(56, 562, w - 56, 600), year, fontname="tiro", fontsize=15, color=rgb(accent), align=1)
    body = (f"{title}, by {author}. " + "This is a demo copy made for trying Library: the real text is not included. ") * 30
    for _ in range(pages - 1):
        p = doc.new_page(width=w, height=h)
        p.insert_textbox(pymupdf.Rect(54, 54, w - 54, h - 54), body, fontname="tiro", fontsize=11)
    doc.set_metadata({"title": title, "author": author})
    doc.save(path)


def text_pdf(path, text, pages=3):
    doc = pymupdf.open()
    title = text.split(".")[0]
    for i in range(pages):
        p = doc.new_page()
        if i == 0:
            p.insert_textbox(pymupdf.Rect(72, 72, 540, 130), title, fontname="helv", fontsize=22)
            p.draw_line((72, 132), (540, 132), color=(0.75, 0.2, 0.15), width=2)
        p.insert_textbox(pymupdf.Rect(72, 150 if i == 0 else 72, 540, 760), textwrap.fill(text * 4, 90), fontname="helv", fontsize=11)
    doc.set_metadata({"title": title})
    doc.save(path)


def docx(path, text):
    para = "".join(f"<w:p><w:r><w:t xml:space=\"preserve\">{s.strip()}.</w:t></w:r></w:p>" for s in text.split(".") if s.strip())
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                   f"<w:body>{para}</w:body></w:document>")


def main(dest):
    root = Path(os.path.expanduser(dest)).resolve()
    (root / "Books").mkdir(parents=True, exist_ok=True)
    for title, author, year, *colors in BOOKS:
        book_pdf(root / "Books" / f"{title}.pdf", title, author, year, *colors)
    vault = root / "Notes"
    (vault / ".obsidian").mkdir(parents=True, exist_ok=True)
    for name, text in NOTES.items():
        (vault / name).write_text(text, encoding="utf-8")
    for rel, text in DOCS.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.suffix == ".pdf":
            text_pdf(p, text)
        elif p.suffix == ".docx":
            docx(p, text)
        else:
            p.write_text(text, encoding="utf-8")
    home = root / ".library"
    home.mkdir(exist_ok=True)
    (home / "config.json").write_text(json.dumps({"sources": [str(root)], "books": []}, indent=2), encoding="utf-8")
    print(f"Demo library in {root}. Try it with:\n  LIBRARY_HOME={home} python -m library")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "~/Demo/Documents")
