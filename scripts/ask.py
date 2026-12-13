import argparse
import json
from campussignal.config import get_settings
from campussignal.db.qdrant_store import QdrantStore
from campussignal.retrieval.generator import AnswerGenerator
from campussignal.retrieval.query_parser import QueryParser
from campussignal.retrieval.retriever import retrieve_chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask CampusSignal a question.")
    parser.add_argument("query", type=str, help="Natural language student question")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--debug", action="store_true", help="Print parsed filters and retrieved sources")
    args = parser.parse_args()

    settings = get_settings()
    query_parser = QueryParser(settings)
    generator = AnswerGenerator(settings)

    filters = query_parser.parse(args.query)
    if args.debug:
        print("\n[PARSED FILTERS]")
        print(json.dumps(filters.model_dump(), indent=2))

    with QdrantStore(settings) as store:
        store.ensure_collection()
        chunks = retrieve_chunks(store, filters, top_k=args.top_k)

    if args.debug:
        print(f"\n[RETRIEVED {len(chunks)} CHUNK(S)]")
        for c in chunks:
            print(f" - {c['source_file']} (p.{c['page_number']}) | score={c['score']} | deadline={c.get('deadline_iso')}")

    answer = generator.generate(args.query, chunks)
    print("\n[ANSWER]\n")
    print(answer)


if __name__ == "__main__":
    main()