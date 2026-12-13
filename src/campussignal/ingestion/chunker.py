from campussignal.ingestion.parser import ParsedDocument
from campussignal.schemas import DocumentChunk, NoticeMetadata


def _split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    text = text.strip()
    if len(text) <= chunk_size:
        return [text] if text else []

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            split_at = text.rfind("\n", start, end)
            if split_at <= start + chunk_size // 2:
                split_at = text.rfind(" ", start, end)
            if split_at > start:
                end = split_at

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def chunk_document(
    doc: ParsedDocument,
    metadata: NoticeMetadata,
    chunk_size: int = 1200,
    overlap: int = 200,
) -> list[DocumentChunk]:
    results: list[DocumentChunk] = []
    for page in doc.pages:
        pieces = _split_text(page.text, chunk_size=chunk_size, overlap=overlap)
        for idx, piece in enumerate(pieces):
            results.append(
                DocumentChunk(
                    doc_hash=doc.doc_hash,
                    source_file=doc.source_file,
                    page_number=page.page_number,
                    chunk_index=idx,
                    raw_text=piece,
                    metadata=metadata,
                )
            )
    return results