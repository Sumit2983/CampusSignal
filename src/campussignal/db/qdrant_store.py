
from qdrant_client import QdrantClient, models
from campussignal.config import Settings
from campussignal.schemas import DocumentChunk


PAYLOAD_INDEXES: dict[str, models.PayloadSchemaType] = {
    "category": models.PayloadSchemaType.KEYWORD,
    "eligible_branches": models.PayloadSchemaType.KEYWORD,
    "eligible_semesters": models.PayloadSchemaType.INTEGER,
    "min_cgpa": models.PayloadSchemaType.FLOAT,
    "active_backlogs_allowed": models.PayloadSchemaType.BOOL,
    "deadline_iso": models.PayloadSchemaType.DATETIME,
    "doc_hash": models.PayloadSchemaType.KEYWORD,
}


class QdrantStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.collection_name = settings.qdrant_collection
        self.embedding_model = settings.embedding_model
        self._is_remote = bool(settings.qdrant_url)

        if self._is_remote:
            self.client = QdrantClient(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key,
            )
        else:
            settings.qdrant_local_path.mkdir(parents=True, exist_ok=True)
            self.client = QdrantClient(path=str(settings.qdrant_local_path))

    def ensure_collection(self) -> None:
        """Create the collection and payload indexes if they do not already exist."""
        if not self.client.collection_exists(self.collection_name):
            vector_size = self.client.get_embedding_size(self.embedding_model)
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=vector_size,
                    distance=models.Distance.COSINE,
                ),
            )

        # Payload indexes apply to remote Qdrant servers (Cloud / Docker)
        if self._is_remote:
            for field_name, schema_type in PAYLOAD_INDEXES.items():
                self.client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name=field_name,
                    field_schema=schema_type,
                )

    def doc_exists(self, doc_hash: str) -> bool:
        """Return True if any chunk with this SHA-256 doc_hash is already indexed."""
        result = self.client.count(
            collection_name=self.collection_name,
            count_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="doc_hash",
                        match=models.MatchValue(value=doc_hash),
                    )
                ]
            ),
            exact=True,
        )
        return result.count > 0

    def upsert_chunks(self, chunks: list[DocumentChunk], batch_size: int = 32) -> int:
        """Embed chunks locally with FastEmbed and upload them to Qdrant."""
        if not chunks:
            return 0

        vectors = [
            models.Document(text=chunk.embedded_text, model=self.embedding_model)
            for chunk in chunks
        ]
        payloads = [chunk.to_payload() for chunk in chunks]
        ids = [chunk.point_id for chunk in chunks]

        self.client.upload_collection(
            collection_name=self.collection_name,
            vectors=vectors,
            payload=payloads,
            ids=ids,
            batch_size=batch_size,
        )
        return len(chunks)

    def delete_by_doc_hash(self, doc_hash: str) -> None:
        """Remove all chunks belonging to a specific notice (useful for updates)."""
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="doc_hash",
                            match=models.MatchValue(value=doc_hash),
                        )
                    ]
                )
            ),
        )

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> "QdrantStore":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
