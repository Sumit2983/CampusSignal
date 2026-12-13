import argparse
from campussignal.config import get_settings
from campussignal.ingestion.pipeline import ingest_directory


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest campus notices into Qdrant.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-extract and re-index files even if their doc_hash already exists.",
    )
    args = parser.parse_args()

    settings = get_settings()
    stats = ingest_directory(settings, force=args.force)
    print(f"\nDone: {stats['processed']} processed, {stats['skipped']} skipped, {stats['chunks']} chunks indexed.")


if __name__ == "__main__":
    main()