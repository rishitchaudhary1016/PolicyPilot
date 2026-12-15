"""File parsing keeps page numbers (PDF) and section headings (DOCX / Markdown)."""
import io

from app.services.parsing import chunk_segments, parse_file


def _pdf_bytes() -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "PASSWORDS", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.multi_cell(0, 6, "Passwords must be at least 12 characters long.")
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "LOST DEVICES", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.multi_cell(0, 6, "Report a lost laptop within 24 hours.")
    return bytes(pdf.output())


def _docx_bytes() -> bytes:
    import docx

    d = docx.Document()
    d.add_heading("Travel Policy", 0)
    d.add_heading("Hotels", 1)
    d.add_paragraph("The hotel limit is Rs. 6,000 per night in metro cities.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_pdf_pages_and_headings():
    segs = parse_file(_pdf_bytes(), "guide.pdf")
    lost = next(s for s in segs if "lost laptop" in s.text)
    assert lost.page == 2 and lost.section == "Lost Devices"
    pw = next(s for s in segs if "12 characters" in s.text)
    assert pw.page == 1 and pw.section == "Passwords"


def test_docx_sections():
    segs = parse_file(_docx_bytes(), "travel.docx")
    hotel = next(s for s in segs if "hotel limit" in s.text)
    assert hotel.section == "Hotels" and hotel.page is None


def test_markdown_sections_and_chunking():
    text = "# Policy\n## Part A\n" + ("Rule sentence number one. " * 60) + "\n## Part B\nShort rule."
    segs = parse_file(text.encode(), "p.md")
    chunks = chunk_segments(segs, max_chars=500)
    assert all(len(c.text) <= 520 for c in chunks)
    assert {c.section for c in chunks} == {"Part A", "Part B"}
