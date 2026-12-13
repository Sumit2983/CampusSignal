from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Groq
    groq_api_key: str = Field(..., description="Groq API key for metadata extraction and Q&A")
    groq_model: str = Field(default="openai/gpt-oss-20b")

    # Qdrant (Cloud if qdrant_url is set, otherwise local disk persistence)
    qdrant_url: str | None = Field(default=None)
    qdrant_api_key: str | None = Field(default=None)
    qdrant_local_path: Path = Field(default=Path("data/qdrant_local"))
    qdrant_collection: str = Field(default="campus_notices")

    # Embeddings & Chunking (BAAI/bge-small-en-v1.5 has a 512-token window)
    embedding_model: str = Field(default="BAAI/bge-small-en-v1.5")
    chunk_size_chars: int = Field(default=1200)
    chunk_overlap_chars: int = Field(default=200)

    # Project Paths
    raw_data_dir: Path = Field(default=Path("data/raw"))
    processed_data_dir: Path = Field(default=Path("data/processed"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()