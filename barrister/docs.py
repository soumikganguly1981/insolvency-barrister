"""Read uploaded files and optionally redact names before anything leaves your machine."""
from __future__ import annotations

import io
import re

from docx import Document
from pypdf import PdfReader


def pdf_needs_ocr(data: bytes) -> bool:
    """True if a PDF has under ~200 characters of real text per page (i.e. probably a scan)."""
    try:
        reader = PdfReader(io.BytesIO(data))
        chars = sum(len((p.extract_text() or "").strip()) for p in reader.pages)
        return chars < 200 * max(1, len(reader.pages))
    except Exception:
        return True


def read_upload(name: str, data: bytes, ocr=None, force_ocr: bool = False) -> str:
    """ocr: optional callable(bytes, name) -> text, used for scanned PDFs."""
    lower = name.lower()
    if lower.endswith(".pdf"):
        if ocr and (force_ocr or pdf_needs_ocr(data)):
            return "[Transcribed from scan by Claude - check key passages against the original]\n" + ocr(data, name)
        reader = PdfReader(io.BytesIO(data))
        pages = [f"[Page {i + 1}]\n{p.extract_text() or ''}" for i, p in enumerate(reader.pages)]
        text = "\n\n".join(pages)
        if pdf_needs_ocr(data):
            text += "\n\n[Note: little text extracted - this PDF may be a scan. Turn on 'Read scanned PDFs'.]"
        return text
    if lower.endswith(".docx"):
        doc = Document(io.BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        for t in doc.tables:
            for row in t.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        return "\n".join(parts)
    return data.decode("utf-8", errors="replace")


def build_redactor(names_csv: str) -> tuple[dict[str, str], callable, callable]:
    """Names like 'John Smith, Acme Ltd' -> Party A, Party B. Returns (mapping, redact, unredact)."""
    names = [n.strip() for n in names_csv.split(",") if n.strip()]
    names.sort(key=len, reverse=True)  # longest first so 'John Smith' beats 'John'
    mapping = {n: f"Party {chr(65 + i)}" if i < 26 else f"Party {i + 1}" for i, n in enumerate(names)}

    def redact(text: str) -> str:
        for real, alias in mapping.items():
            text = re.sub(re.escape(real), alias, text, flags=re.I)
        return text

    def unredact(text: str) -> str:
        for real, alias in sorted(mapping.items(), key=lambda kv: -len(kv[1])):
            text = re.sub(rf"\b{re.escape(alias)}\b", real, text)
        return text

    return mapping, redact, unredact
