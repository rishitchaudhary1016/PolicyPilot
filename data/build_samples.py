"""Build .docx and .pdf copies of a few sample documents.

Why: real companies upload Word files and PDFs, not markdown. The demo seed
and the evaluation use these copies so that the PDF parser (page numbers) and
the Word parser (section headings) are exercised too.

Run:  .venv\\Scripts\\python data\\build_samples.py
"""
from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent / "companies"

TO_DOCX = ["nimbuscart/expense_policy_v2.md", "infosphere/travel_expense_policy.md"]
TO_PDF = ["carepoint/infection_control_sop.md", "infosphere/it_security_guide.md"]


def md_blocks(path: Path):
    for raw in path.read_text(encoding="utf-8").split("\n\n"):
        block = raw.strip()
        if not block:
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", block)
        if m:
            yield ("h", len(m.group(1)), m.group(2))
        else:
            yield ("p", 0, " ".join(block.splitlines()))


def to_docx(src: Path) -> Path:
    import docx

    d = docx.Document()
    for kind, level, text in md_blocks(src):
        if kind == "h":
            d.add_heading(text, level=min(level, 3) - 1 if level > 1 else 0)
        else:
            d.add_paragraph(text)
    out = src.with_suffix(".docx")
    d.save(out)
    return out


def to_pdf(src: Path) -> Path:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()
    first_section = True
    for kind, level, text in md_blocks(src):
        text = text.replace("₹", "Rs. ")
        if kind == "h":
            if level == 2 and not first_section and pdf.get_y() > 150:
                pdf.add_page()  # make the PDF span several pages so page citations mean something
            first_section = False
            pdf.set_font("Helvetica", "B", 15 if level == 1 else 12)
            pdf.multi_cell(0, 8, text.upper() if level == 2 else text)
            pdf.ln(1)
        else:
            pdf.set_font("Helvetica", "", 11)
            pdf.multi_cell(0, 6, text)
            pdf.ln(3)
    out = src.with_suffix(".pdf")
    pdf.output(str(out))
    return out


if __name__ == "__main__":
    for rel in TO_DOCX:
        print("docx:", to_docx(HERE / rel))
    for rel in TO_PDF:
        print("pdf: ", to_pdf(HERE / rel))
