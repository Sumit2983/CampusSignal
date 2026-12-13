
from dataclasses import dataclass
import hashlib
from pathlib import Path
import pymupdf
import pdfplumber


@dataclass
class ParsedPage:
    page_number: int
    text: str


@dataclass
class ParsedDocument:
    source_file: str
    doc_hash: str
    pages: list[ParsedPage]

    @property
    def full_text(self) -> str:
        return "\n\n".join(
            f"--- Page {p.page_number} ---\n{p.text}" for p in self.pages if p.text.strip()
        )


def _format_table(table: list[list[str | None]]) -> str:
    rows = []
    for row in table:
        cleaned = [cell.strip().replace("\n", " ") if cell else "" for cell in row]
        if any(cleaned):
            rows.append(" | ".join(cleaned))
    return "\n".join(rows)


def _parse_pdf(file_path: Path) -> list[ParsedPage]:
    pages: list[ParsedPage] = []
    with pdfplumber.open(file_path) as pdf:
        for idx, page in enumerate(pdf.pages, start=1):
            text = (page.extract_text() or "").strip()
            tables = page.extract_tables() or []
            table_blocks = [_format_table(t) for t in tables if t]
            combined = "\n\n".join(part for part in [text, *table_blocks] if part)

            if not combined:
                with pymupdf.open(file_path) as doc:
                    combined = doc[idx - 1].get_text("text").strip()

            if combined:
                pages.append(ParsedPage(page_number=idx, text=combined))

    return pages


def parse_document(file_path: Path) -> ParsedDocument:
    suffix = file_path.suffix.lower()

    if suffix == ".pdf":
        pages = _parse_pdf(file_path)
    elif suffix in {".txt", ".md"}:
        content = file_path.read_text(encoding="utf-8", errors="ignore").strip()
        pages = [ParsedPage(page_number=1, text=content)] if content else []
    else:
        raise ValueError(f"Unsupported file type: {suffix}")

    normalized = "\n".join(p.text for p in pages)
    doc_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    return ParsedDocument(
        source_file=file_path.name,
        doc_hash=doc_hash,
        pages=pages
    )
