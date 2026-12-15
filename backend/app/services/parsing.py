"""Turn an uploaded file into text pieces that remember WHERE they came from
(page number for PDFs, section heading for Word/Markdown). That location is
what we later show as the citation."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass


@dataclass
class Segment:
    text: str
    page: int | None = None
    section: str | None = None


class UnsupportedFile(ValueError):
    pass


SUPPORTED = (".pdf", ".docx", ".txt", ".md")

_NUMBERED_HEADING = re.compile(r"^(\d+(\.\d+)*\.?)\s+[A-Z][^.!?]{2,80}$")


def _looks_like_heading(line: str) -> bool:
    line = line.strip()
    if not line or len(line) > 90:
        return False
    if _NUMBERED_HEADING.match(line):
        return True
    if line.endswith((".", ",", ";", ":")):
        return False
    letters = [c for c in line if c.isalpha()]
    return len(letters) >= 3 and all(c.isupper() for c in letters)


def _clean_heading(line: str) -> str:
    line = re.sub(r"^\d+(\.\d+)*\.?\s+", "", line.strip())
    if not line.isupper():
        return line
    # "PASSWORD AND VPN RULES" -> "Password and VPN Rules": title case, but short words like
    # VPN/MFA/USB/IT (3 letters or fewer) keep their capitals - almost always acronyms.
    small = {"AND", "OF", "THE", "FOR", "TO", "IN", "ON", "A", "AN", "OR"}
    words = line.split()
    out = []
    for i, w in enumerate(words):
        if w in small and i:
            out.append(w.lower())
        elif len(w) <= 3 and w.isalpha():
            out.append(w)
        else:
            out.append(w.capitalize())
    return " ".join(out)


def parse_pdf(data: bytes) -> list[Segment]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    segments: list[Segment] = []
    section = None
    for page_no, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        buf: list[str] = []
        for line in text.splitlines():
            if _looks_like_heading(line):
                if buf:
                    segments.append(Segment("\n".join(buf).strip(), page_no, section))
                    buf = []
                section = _clean_heading(line)
            else:
                buf.append(line)
        if buf and "\n".join(buf).strip():
            segments.append(Segment("\n".join(buf).strip(), page_no, section))
    return segments


def parse_docx(data: bytes) -> list[Segment]:
    import docx

    d = docx.Document(io.BytesIO(data))
    segments: list[Segment] = []
    section, buf = None, []
    for para in d.paragraphs:
        style = (para.style.name or "").lower() if para.style is not None else ""
        txt = para.text.strip()
        if not txt:
            continue
        if style.startswith("heading") or style == "title":
            if buf:
                segments.append(Segment("\n".join(buf), None, section))
                buf = []
            section = txt
        else:
            buf.append(txt)
    if buf:
        segments.append(Segment("\n".join(buf), None, section))
    # Tables (common in HR docs) - one segment per table, rows as "a | b | c".
    for table in d.tables:
        rows = [" | ".join(c.text.strip() for c in row.cells) for row in table.rows]
        if rows:
            segments.append(Segment("\n".join(rows), None, section))
    return segments


def parse_text(data: bytes) -> list[Segment]:
    text = data.decode("utf-8", errors="replace")
    segments: list[Segment] = []
    section, buf = None, []
    for line in text.splitlines():
        m = re.match(r"^\s{0,3}#{1,6}\s+(.*)$", line)
        if m:
            if "\n".join(buf).strip():
                segments.append(Segment("\n".join(buf).strip(), None, section))
            buf = []
            section = m.group(1).strip()
        else:
            buf.append(line)
    if "\n".join(buf).strip():
        segments.append(Segment("\n".join(buf).strip(), None, section))
    return segments


def parse_file(data: bytes, filename: str) -> list[Segment]:
    name = filename.lower()
    if name.endswith(".pdf"):
        segs = parse_pdf(data)
    elif name.endswith(".docx"):
        segs = parse_docx(data)
    elif name.endswith((".txt", ".md")):
        segs = parse_text(data)
    else:
        raise UnsupportedFile(f"Unsupported file type. Please upload one of: {', '.join(SUPPORTED)}")
    segs = [s for s in segs if s.text.strip()]
    if not segs:
        raise UnsupportedFile("No readable text found in this file (is it a scanned image?).")
    return segs


# ---------------------------------------------------------------------------
# Chunking: cut segments into passages of roughly `max_chars` characters.
# Small enough to be precise, big enough to keep a rule and its conditions together.
# ---------------------------------------------------------------------------
@dataclass
class ChunkPiece:
    text: str
    page: int | None
    section: str | None


def chunk_segments(segments: list[Segment], max_chars: int = 900) -> list[ChunkPiece]:
    pieces: list[ChunkPiece] = []
    for seg in segments:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", seg.text) if p.strip()]
        expanded: list[str] = []
        for p in paragraphs:  # split very long paragraphs on sentence boundaries
            if len(p) <= max_chars:
                expanded.append(p)
                continue
            cur = ""
            for s in re.split(r"(?<=[.!?])\s+", p):
                if cur and len(cur) + len(s) + 1 > max_chars:
                    expanded.append(cur)
                    cur = s
                else:
                    cur = f"{cur} {s}".strip()
            if cur:
                expanded.append(cur)
        cur = ""
        for p in expanded:
            if cur and len(cur) + len(p) + 2 > max_chars:
                pieces.append(ChunkPiece(cur, seg.page, seg.section))
                cur = p
            else:
                cur = f"{cur}\n\n{p}".strip()
        if cur:
            pieces.append(ChunkPiece(cur, seg.page, seg.section))
    return pieces
