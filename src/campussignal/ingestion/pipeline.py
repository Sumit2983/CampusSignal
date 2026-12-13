import json
from pathlib import Path
from campussignal.config import Settings
from campussignal.db.qdrant_store import QdrantStore
from campussignal.ingestion.chunker import chunk_document
from campussignal.ingestion.extractor import MetadataExtractor
from campussignal.ingestion.parser import parse_document

SUPPORTED_EXTS = {".pdf", ".txt", ".md"}


def ingest_directory(settings: Settings, force: bool = False) -> dict[str, int]:
    settings.raw_data_dir.mkdir(parents=True, exist_ok=True)
    settings.processed_data_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(
        p for p in settings.raw_data_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS
    )
    if not files:
        print(f"No .pdf/.txt/.md files found in {settings.raw_data_dir}")
        return {"processed": 0, "skipped": 0, "chunks": 0}

    extractor = MetadataExtractor(settings)
    stats = {"processed": 0, "skipped": 0, "chunks": 0}

    with QdrantStore(settings) as store:
        store.ensure_collection()

        for file_path in files:
            doc = parse_document(file_path)
            if not doc.pages:
                print(f"[SKIP] Empty document: {file_path.name}")
                stats["skipped"] += 1
                continue

            if not force and store.doc_exists(doc.doc_hash):
                print(f"[SKIP] Already indexed: {file_path.name}")
                stats["skipped"] += 1
                continue

            print(f"[EXTRACT] {file_path.name} ({len(doc.pages)} page(s))...")
            metadata = extractor.extract(doc.full_text)

            debug_out = settings.processed_data_dir / f"{file_path.stem}.metadata.json"
            debug_out.write_text(
                json.dumps(metadata.model_dump(), indent=2), encoding="utf-8"
            )

            chunks = chunk_document(
                doc=doc,
                metadata=metadata,
                chunk_size=settings.chunk_size_chars,
                overlap=settings.chunk_overlap_chars,
            )
            count = store.upsert_chunks(chunks)
            print(f"[INDEXED] {file_path.name} -> {count} chunk(s) | Deadline: {metadata.deadline_iso}")

            stats["processed"] += 1
            stats["chunks"] += count

    return stats
def ingest_file(
    file_path: Path,
    settings: Settings,
    store: QdrantStore,
    extractor: MetadataExtractor,
    force: bool = False,
) -> dict:
    settings.processed_data_dir.mkdir(parents=True, exist_ok=True)
    doc = parse_document(file_path)
    if not doc.pages:
        return {"status": "skipped", "reason": "empty_document", "chunks": 0, "metadata": None}

    if not force and store.doc_exists(doc.doc_hash):
        return {"status": "skipped", "reason": "already_indexed", "chunks": 0, "metadata": None}

    metadata = extractor.extract(doc.full_text)
    debug_out = settings.processed_data_dir / f"{file_path.stem}.metadata.json"
    debug_out.write_text(json.dumps(metadata.model_dump(), indent=2), encoding="utf-8")

    chunks = chunk_document(
        doc=doc,
        metadata=metadata,
        chunk_size=settings.chunk_size_chars,
        overlap=settings.chunk_overlap_chars,
    )
    count = store.upsert_chunks(chunks)
    return {
        "status": "indexed",
        "source_file": file_path.name,
        "chunks": count,
        "metadata": metadata.model_dump(),
    }