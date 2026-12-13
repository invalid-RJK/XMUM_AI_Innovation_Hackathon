"""Step 1a: pull plain text paragraphs and tables out of an uploaded syllabus."""

import io
from dataclasses import dataclass, field

import pdfplumber
from docx import Document


@dataclass
class ExtractedDocument:
    kind: str  # "docx" | "pdf"
    paragraphs: list[str] = field(default_factory=list)
    # tables[t][row][col] -> cell text (may contain newlines)
    tables: list[list[list[str]]] = field(default_factory=list)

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
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            paragraphs += [line.strip() for line in text.splitlines() if line.strip()]
            for table in page.extract_tables():
                rows = [[(cell or "").strip() for cell in row] for row in table if any(row)]
                if rows:
                    tables.append(rows)
    return ExtractedDocument(kind="pdf", paragraphs=paragraphs, tables=tables)
