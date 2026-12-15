"""Render the small Markdown subset used in these reports to PDF with reportlab.

Supports: # headings, paragraphs, - / 1. lists, > quotes, pipe tables, ---, images,
**bold**, *italic*, `code`. Usage: python md_to_pdf.py input.md output.pdf
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Image,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

FONT_DIR = Path("/System/Library/Fonts/Supplemental")
for name, file in (
    ("Body", "Arial.ttf"),
    ("Body-Bold", "Arial Bold.ttf"),
    ("Body-Italic", "Arial Italic.ttf"),
    ("Body-BoldItalic", "Arial Bold Italic.ttf"),
):
    pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))
pdfmetrics.registerFontFamily(
    "Body", normal="Body", bold="Body-Bold", italic="Body-Italic", boldItalic="Body-BoldItalic"
)

BASE = getSampleStyleSheet()
STYLES = {
    "body": ParagraphStyle(
        "body",
        parent=BASE["Normal"],
        fontName="Body",
        fontSize=9.5,
        leading=13,
        alignment=TA_LEFT,
        spaceAfter=5,
    ),
    "cell": ParagraphStyle(
        "cell", parent=BASE["Normal"], fontName="Body", fontSize=7.8, leading=9.6
    ),
    "quote": ParagraphStyle(
        "quote",
        parent=BASE["Normal"],
        fontName="Body",
        fontSize=8.8,
        leading=12,
        leftIndent=8,
        borderPadding=6,
        backColor=colors.HexColor("#f3f4f6"),
        spaceAfter=8,
    ),
}
for level, size in ((1, 17), (2, 13), (3, 11)):
    STYLES[f"h{level}"] = ParagraphStyle(
        f"h{level}",
        parent=BASE[f"Heading{level}"],
        fontName="Body-Bold",
        fontSize=size,
        leading=size + 4,
        spaceBefore=8,
        spaceAfter=5,
        textColor=colors.HexColor("#111827"),
    )


def inline(text: str) -> str:
    """Convert inline Markdown to reportlab mini-HTML."""
    text = html.escape(text, quote=False).replace("\\*", "&#42;")
    text = re.sub(r"`([^`]+)`", r'<font face="Courier">\1</font>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)


def table(rows: list[str], width: float) -> Table:
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    header, body = cells[0], [r for r in cells[2:]]
    align_right = [bool(re.match(r"^-*:$", a.strip())) for a in cells[1]]
    data = [[Paragraph(f"<b>{inline(c)}</b>", STYLES["cell"]) for c in header]]
    data += [[Paragraph(inline(c), STYLES["cell"]) for c in r] for r in body]
    longest = [
        max(len(r[i]) if i < len(r) else 0 for r in [header] + body) for i in range(len(header))
    ]
    weights = [min(max(n, 7), 60) for n in longest]
    t = Table(data, colWidths=[width * w / sum(weights) for w in weights], repeatRows=1)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#d1d5db")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    style += [("ALIGN", (i, 1), (i, -1), "RIGHT") for i, r in enumerate(align_right) if r]
    t.setStyle(TableStyle(style))
    return t


def build(md_path: Path, pdf_path: Path) -> None:
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=md_path.stem,
    )
    lines = md_path.read_text(encoding="utf-8").splitlines()
    story, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("|"):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i])
                i += 1
            story += [table(block, doc.width), Spacer(1, 6)]
            continue
        if re.match(r"^\s*(- |\d+\. )", line):
            items, ordered = [], bool(re.match(r"^\s*\d+\. ", line))
            while i < len(lines) and re.match(r"^\s*(- |\d+\. )", lines[i]):
                text = re.sub(r"^\s*(- |\d+\. )", "", lines[i])
                items.append(ListItem(Paragraph(inline(text), STYLES["body"]), leftIndent=12))
                i += 1
            story.append(
                ListFlowable(
                    items,
                    bulletType="1" if ordered else "bullet",
                    start="1" if ordered else None,
                    leftIndent=12,
                    bulletFontName="Body",
                    bulletFontSize=8,
                )
            )
            continue
        image = re.match(r"!\[[^\]]*\]\(([^)]+)\)", line)
        if image:
            src = (md_path.parent / image.group(1)).resolve()
            img = Image(str(src))
            scale = doc.width / img.imageWidth
            img.drawWidth, img.drawHeight = doc.width, img.imageHeight * scale
            story += [img, Spacer(1, 6)]
        elif line.startswith("#"):
            level = min(len(line) - len(line.lstrip("#")), 3)
            story.append(Paragraph(inline(line.lstrip("#").strip()), STYLES[f"h{level}"]))
        elif line.strip() == "---":
            story.append(HRFlowable(width="100%", color=colors.HexColor("#d1d5db"), spaceAfter=6))
        elif line.startswith(">"):
            quote = []
            while i < len(lines) and lines[i].startswith(">"):
                quote.append(lines[i].lstrip("> ").strip())
                i += 1
            story.append(Paragraph(inline(" ".join(quote)), STYLES["quote"]))
            continue
        else:
            para = [line]
            while (
                i + 1 < len(lines)
                and lines[i + 1].strip()
                and not re.match(r"^(#|\||>|!\[|---|\s*- |\s*\d+\. )", lines[i + 1])
            ):
                i += 1
                para.append(lines[i])
            story.append(Paragraph("<br/>".join(inline(p) for p in para), STYLES["body"]))
        i += 1
    doc.build(story)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
