"""Step 1a: pull plain text paragraphs and tables out of an uploaded syllabus."""

import io
import time
from dataclasses import dataclass, field

import pdfplumber
from docx import Document

# Reading PDF pages is slow (about 0.1 s each, more when deployed). A syllabus is a few pages long, so a book-sized
# file is cut off, with a warning, instead of keeping the person waiting. The time limit is for pages full of drawings.
MAX_PDF_PAGES = 40
MAX_PDF_SECONDS = 20.0


@dataclass
class ExtractedDocument:
    kind: str  # "docx" | "pdf"
    paragraphs: list[str] = field(default_factory=list)
    # tables[t][row][col] -> cell text (may contain newlines)
    tables: list[list[list[str]]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)  # shown to the admin who reviews the result

    @property
    def full_text(self) -> str:
        parts = list(self.paragraphs)
        for table in self.tables:
            parts += [" | ".join(row) for row in table]
        return "\n".join(parts)


class UnsupportedDocumentError(ValueError):
    pass


def extract_document(data: bytes, suffix: str) -> ExtractedDocument:
    """Parse an uploaded file from memory (no disk needed, so it also works on Vercel)."""
    suffix = suffix.lower()
    if suffix == ".docx":
        return _extract_docx(data)
    if suffix == ".pdf":
        return _extract_pdf(data)
    raise UnsupportedDocumentError(f"Unsupported file type '{suffix}'. Upload a .docx or .pdf syllabus.")


def _extract_docx(data: bytes) -> ExtractedDocument:
    doc = Document(io.BytesIO(data))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    tables = []
    for table in doc.tables:
        rows = []
        for row in table.rows:
            cells = []
            for cell in row.cells:
                text = "\n".join(p.text.strip() for p in cell.paragraphs if p.text.strip())
                if not cells or text != cells[-1]:  # merged cells repeat their text
                    cells.append(text)
            rows.append(cells)
        tables.append(rows)
    return ExtractedDocument(kind="docx", paragraphs=paragraphs, tables=tables)


def _extract_pdf(data: bytes) -> ExtractedDocument:
    paragraphs: list[str] = []
    tables: list[list[list[str]]] = []
    warnings: list[str] = []
    started = time.monotonic()
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        total = len(pdf.pages)
        for n, page in enumerate(pdf.pages):
            if n >= MAX_PDF_PAGES or time.monotonic() - started > MAX_PDF_SECONDS:
                warnings.append(f"Only the first {n} of {total} pages were read. If the weekly schedule comes later, "
                                "upload a file with just the syllabus pages.")
                break
            text = page.extract_text() or ""
            paragraphs += [line.strip() for line in text.splitlines() if line.strip()]
            for table in page.extract_tables():
                rows = [[(cell or "").strip() for cell in row] for row in table if any(row)]
                if rows:
                    tables.append(rows)
            page.close()  # free the parsed page
    return ExtractedDocument(kind="pdf", paragraphs=paragraphs, tables=tables, warnings=warnings)
