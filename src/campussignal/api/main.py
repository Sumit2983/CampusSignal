from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from campussignal.config import get_settings
from campussignal.db.qdrant_store import QdrantStore
from campussignal.ingestion.extractor import MetadataExtractor
from campussignal.ingestion.pipeline import SUPPORTED_EXTS, ingest_file
from campussignal.retrieval.generator import AnswerGenerator
from campussignal.retrieval.query_parser import QueryParser
from campussignal.retrieval.retriever import retrieve_chunks
from campussignal.schemas import normalize_branch


class AppState:
    store: QdrantStore
    query_parser: QueryParser
    generator: AnswerGenerator
    extractor: MetadataExtractor


state = AppState()


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    state.store = QdrantStore(settings)
    state.store.ensure_collection()
    state.query_parser = QueryParser(settings)
    state.generator = AnswerGenerator(settings)
    state.extractor = MetadataExtractor(settings)
    try:
        yield
    finally:
        state.store.close()


app = FastAPI(title="CampusSignal API", version="0.1.0", lifespan=lifespan)


class AskRequest(BaseModel):
    query: str = Field(..., min_length=2)
    semester: int | None = Field(default=None, ge=1, le=8)
    branch: str | None = None
    cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    has_active_backlogs: bool | None = None
    include_expired: bool | None = None
    top_k: int = Field(default=5, ge=1, le=15)


class SourceCitation(BaseModel):
    source_file: str
    page_number: int
    title: str | None = None
    category: str | None = None
    deadline_iso: str | None = None
    min_cgpa: float | None = None
    apply_link: str | None = None
    score: float
    excerpt: str


class AskResponse(BaseModel):
    answer: str
    parsed_filters: dict[str, Any]
    sources: list[SourceCitation]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    filters = state.query_parser.parse(req.query)

    # Sidebar profile values act as defaults whenever the query didn't specify them
    if filters.semester is None and req.semester is not None:
        filters.semester = req.semester
    if filters.branch is None and req.branch:
        filters.branch = normalize_branch(req.branch)
    if filters.cgpa is None and req.cgpa is not None:
        filters.cgpa = req.cgpa
    if filters.has_active_backlogs is None and req.has_active_backlogs is not None:
        filters.has_active_backlogs = req.has_active_backlogs
    if req.include_expired is True:
        filters.include_expired = True

    chunks = retrieve_chunks(state.store, filters, top_k=req.top_k)
    answer = state.generator.generate(req.query, chunks, profile=filters.model_dump())

    sources = [
        SourceCitation(
            source_file=c.get("source_file", "unknown"),
            page_number=c.get("page_number", 1),
            title=c.get("title"),
            category=c.get("category"),
            deadline_iso=c.get("deadline_iso"),
            min_cgpa=c.get("min_cgpa"),
            apply_link=c.get("apply_link"),
            score=c.get("score", 0.0),
            excerpt=(c.get("text", "")[:260] + "...") if len(c.get("text", "")) > 260 else c.get("text", ""),
        )
        for c in chunks
    ]
    return AskResponse(answer=answer, parsed_filters=filters.model_dump(), sources=sources)


@app.post("/ingest")
async def ingest(file: UploadFile = File(...), force: bool = False) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in SUPPORTED_EXTS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {suffix}. Use PDF, TXT, or MD.")

    settings = get_settings()
    settings.raw_data_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename).name
    dest = settings.raw_data_dir / safe_name

    content = await file.read()
    dest.write_bytes(content)

    result = ingest_file(dest, settings, state.store, state.extractor, force=force)
    return result
