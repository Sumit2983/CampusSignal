import argparse
import json
from pathlib import Path
import statistics
import time
from qdrant_client import models
from campussignal.config import get_settings
from campussignal.db.qdrant_store import QdrantStore
from campussignal.retrieval.generator import AnswerGenerator
from campussignal.retrieval.query_parser import QueryParser
from campussignal.retrieval.retriever import retrieve_chunks

REFUSAL_PHRASES = (
    "no active notices",
    "no matching",
    "not eligible",
    "no notices",
    "none of the",
)


def _naive_retrieve(store: QdrantStore, query_text: str, top_k: int) -> list[dict]:
    """Baseline: pure vector similarity with zero metadata filtering."""
    response = store.client.query_points(
        collection_name=store.collection_name,
        query=models.Document(text=query_text, model=store.embedding_model),
        query_filter=None,
        limit=top_k,
        with_payload=True,
    )
    return [{"score": round(pt.score, 4), **(pt.payload or {})} for pt in response.points]


def _score_retrieval(retrieved_sources: list[str], expected_sources: list[str]) -> dict[str, float]:
    got = set(retrieved_sources)
    exp = set(expected_sources)

    if not exp:
        # Negative test case: ideal retrieval returns 0 ineligible notices
        exact = 1.0 if not got else 0.0
        precision = 1.0 if not got else 0.0
        recall = 1.0
    else:
        hits = len(got & exp)
        recall = hits / len(exp)
        precision = hits / len(got) if got else 0.0
        exact = 1.0 if got == exp else 0.0

    return {"recall": recall, "precision": precision, "exact": exact}


def _check_filters(parsed: dict, expected: dict) -> bool:
    for key, exp_val in expected.items():
        got_val = parsed.get(key)
        if isinstance(exp_val, str) and isinstance(got_val, str):
            if got_val.upper() != exp_val.upper():
                return False
        elif got_val != exp_val:
            return False
    return True


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(int(round((p / 100.0) * (len(ordered) - 1))), len(ordered) - 1)
    return ordered[idx]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CampusSignal evaluation benchmark.")
    parser.add_argument("--dataset", type=Path, default=Path("tests/eval_queries.json"))
    parser.add_argument("--out", type=Path, default=Path("tests/eval_report.json"))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--skip-generation",
        action="store_true",
        help="Skip LLM answer generation to benchmark parsing + retrieval faster.",
    )
    parser.add_argument("--delay", type=float, default=0.5, help="Seconds between Groq calls to respect free-tier RPM.")
    args = parser.parse_args()

    cases = json.loads(args.dataset.read_text(encoding="utf-8"))
    settings = get_settings()
    query_parser = QueryParser(settings)
    generator = AnswerGenerator(settings)

    filtered_scores: list[dict[str, float]] = []
    naive_scores: list[dict[str, float]] = []
    filter_matches = 0
    refusal_total = 0
    refusal_passed = 0
    latencies_ms: list[float] = []
    detailed_results: list[dict] = []

    with QdrantStore(settings) as store:
        store.ensure_collection()

        for case in cases:
            t0 = time.perf_counter()
            parsed_filters = query_parser.parse(case["query"])
            filtered_chunks = retrieve_chunks(store, parsed_filters, top_k=args.top_k)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            latencies_ms.append(elapsed_ms)

            naive_chunks = _naive_retrieve(store, case["query"], top_k=args.top_k)

            f_sources = list(dict.fromkeys(c["source_file"] for c in filtered_chunks))
            n_sources = list(dict.fromkeys(c["source_file"] for c in naive_chunks))

            f_metrics = _score_retrieval(f_sources, case["expected_sources"])
            n_metrics = _score_retrieval(n_sources, case["expected_sources"])
            filtered_scores.append(f_metrics)
            naive_scores.append(n_metrics)

            filter_ok = _check_filters(parsed_filters.model_dump(), case["expected_filters"])
            if filter_ok:
                filter_matches += 1

            answer = None
            refusal_ok = None
            if not args.skip_generation:
                answer = generator.generate(case["query"], filtered_chunks)
                if case["expect_refusal"]:
                    refusal_total += 1
                    refusal_ok = any(p in answer.lower() for p in REFUSAL_PHRASES)
                    if refusal_ok:
                        refusal_passed += 1
            elif case["expect_refusal"]:
                refusal_total += 1
                refusal_ok = len(f_sources) == 0
                if refusal_ok:
                    refusal_passed += 1

            status = "PASS" if f_metrics["exact"] == 1.0 and filter_ok else "FAIL"
            print(
                f"[{status}] {case['id']} | expected={case['expected_sources']} | "
                f"filtered={f_sources} | naive_count={len(n_sources)} | {elapsed_ms:.0f}ms"
            )
            if status == "FAIL":
                print(f"       parsed_filters={parsed_filters.model_dump()}")

            detailed_results.append(
                {
                    "id": case["id"],
                    "query": case["query"],
                    "expected_sources": case["expected_sources"],
                    "filtered_sources": f_sources,
                    "naive_sources": n_sources,
                    "parsed_filters": parsed_filters.model_dump(),
                    "filter_ok": filter_ok,
                    "filtered_metrics": f_metrics,
                    "naive_metrics": n_metrics,
                    "refusal_ok": refusal_ok,
                    "latency_ms": round(elapsed_ms, 1),
                    "answer": answer,
                }
            )

            if args.delay > 0:
                time.sleep(args.delay)

    def avg(rows: list[dict[str, float]], key: str) -> float:
        return round((sum(r[key] for r in rows) / len(rows)) * 100, 1)

    summary = {
        "total_queries": len(cases),
        "filter_extraction_accuracy_pct": round((filter_matches / len(cases)) * 100, 1),
        "filtered_recall_pct": avg(filtered_scores, "recall"),
        "filtered_precision_pct": avg(filtered_scores, "precision"),
        "filtered_exact_match_pct": avg(filtered_scores, "exact"),
        "naive_recall_pct": avg(naive_scores, "recall"),
        "naive_precision_pct": avg(naive_scores, "precision"),
        "naive_exact_match_pct": avg(naive_scores, "exact"),
        "refusal_accuracy_pct": round((refusal_passed / refusal_total) * 100, 1) if refusal_total else 100.0,
        "p50_latency_ms": round(statistics.median(latencies_ms), 1),
        "p95_latency_ms": round(_percentile(latencies_ms, 95), 1),
    }

    args.out.write_text(json.dumps({"summary": summary, "results": detailed_results}, indent=2), encoding="utf-8")

    print("\n=== CampusSignal Evaluation Summary (README-Ready) ===")
    print("| Metric | Naive Vector RAG | CampusSignal (Filtered RAG) |")
    print("| :--- | :---: | :---: |")
    print(f"| Recall@{args.top_k} | {summary['naive_recall_pct']}% | **{summary['filtered_recall_pct']}%** |")
    print(f"| Precision@{args.top_k} | {summary['naive_precision_pct']}% | **{summary['filtered_precision_pct']}%** |")
    print(f"| Exact-Set Match | {summary['naive_exact_match_pct']}% | **{summary['filtered_exact_match_pct']}%** |")
    print(f"| Filter Extraction Accuracy | — | **{summary['filter_extraction_accuracy_pct']}%** |")
    print(f"| Negative Refusal Accuracy | — | **{summary['refusal_accuracy_pct']}%** |")
    print(f"| Retrieval Latency (P50 / P95) | — | **{summary['p50_latency_ms']} ms / {summary['p95_latency_ms']} ms** |")
    print(f"\nFull report saved to {args.out}")


if __name__ == "__main__":
    main()