from datetime import date
from qdrant_client import models
from campussignal.db.qdrant_store import QdrantStore
from campussignal.retrieval.query_parser import QueryFilters


def build_qdrant_filter(filters: QueryFilters, today: date | None = None) -> models.Filter | None:
    today = today or date.today()
    must: list[models.Condition] = []
    must_not: list[models.Condition] = []

    if filters.categories:
        must.append(
            models.FieldCondition(
                key="category",
                match=models.MatchAny(any=filters.categories),
            )
        )

    if filters.semester is not None:
        must.append(
            models.Filter(
                should=[
                    models.FieldCondition(
                        key="eligible_semesters",
                        match=models.MatchValue(value=filters.semester),
                    ),
                    models.IsEmptyCondition(
                        is_empty=models.PayloadField(key="eligible_semesters")
                    ),
                ]
            )
        )

    if filters.branch:
        must.append(
            models.Filter(
                should=[
                    models.FieldCondition(
                        key="eligible_branches",
                        match=models.MatchValue(value=filters.branch.upper()),
                    ),
                    models.IsEmptyCondition(
                        is_empty=models.PayloadField(key="eligible_branches")
                    ),
                ]
            )
        )

    if filters.cgpa is not None:
        must.append(
            models.Filter(
                should=[
                    models.FieldCondition(
                        key="min_cgpa",
                        range=models.Range(lte=filters.cgpa),
                    ),
                    models.IsNullCondition(
                        is_null=models.PayloadField(key="min_cgpa")
                    ),
                ]
            )
        )

    if filters.has_active_backlogs is True:
        must_not.append(
            models.FieldCondition(
                key="active_backlogs_allowed",
                match=models.MatchValue(value=False),
            )
        )

    if not filters.include_expired:
        must.append(
            models.Filter(
                should=[
                    models.FieldCondition(
                        key="deadline_iso",
                        range=models.DatetimeRange(gte=today),
                    ),
                    models.IsNullCondition(
                        is_null=models.PayloadField(key="deadline_iso")
                    ),
                ]
            )
        )

    if not must and not must_not:
        return None
    return models.Filter(must=must or None, must_not=must_not or None)


def retrieve_chunks(
    store: QdrantStore,
    filters: QueryFilters,
    top_k: int = 5,
) -> list[dict]:
    qdrant_filter = build_qdrant_filter(filters)
    response = store.client.query_points(
        collection_name=store.collection_name,
        query=models.Document(text=filters.semantic_query, model=store.embedding_model),
        query_filter=qdrant_filter,
        limit=top_k,
        with_payload=True,
    )
    results = []
    for pt in response.points:
        payload = pt.payload or {}
        results.append({"score": round(pt.score, 4), **payload})
    return results