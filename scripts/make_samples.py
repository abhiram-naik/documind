"""Generate the bundled sample PDFs from scripts/sample_content.py.

Run from the repo root:  python scripts/make_samples.py
Needs reportlab (in requirements-dev.txt). The generated PDFs are committed, so the app itself
never needs reportlab.
"""

from __future__ import annotations

import sys
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sample_content import SAMPLES  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "documind" / "samples" / "docs"


def build(sample: dict) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{sample['slug']}.pdf"
    styles = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=10.5, leading=15, spaceAfter=8)
    heading = ParagraphStyle("h", parent=styles["Heading3"], spaceBefore=6, spaceAfter=4)
    story = []
    for i, page in enumerate(sample["pages"]):
        if i == 0:
            story.append(Paragraph(sample["title"], styles["Title"]))
            story.append(Paragraph(f"<i>{sample['subtitle']}</i>", styles["Italic"]))
            story.append(Spacer(1, 6 * mm))
        for block in page:
            # Short lines without a full stop are section headings.
            is_heading = len(block) < 60 and not block.endswith(".")
            story.append(Paragraph(block, heading if is_heading else body))
        if i < len(sample["pages"]) - 1:
            story.append(PageBreak())

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"{sample['title']}  |  page {doc.page}")

    doc = SimpleDocTemplate(
        str(path), pagesize=A4, title=sample["title"], author="DocuMind sample data",
        leftMargin=22 * mm, rightMargin=22 * mm, topMargin=20 * mm, bottomMargin=22 * mm,
        invariant=1,  # reproducible output: no timestamps or random ids
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return path


if __name__ == "__main__":
    for s in SAMPLES:
        print("wrote", build(s))
