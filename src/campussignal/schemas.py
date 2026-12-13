from typing import Any, Literal
from uuid import NAMESPACE_DNS, uuid5
from pydantic import BaseModel, ConfigDict, Field

from pydantic import BaseModel, ConfigDict, Field, field_validator

BRANCH_ALIASES: dict[str, str] = {
    "CS": "CSE",
    "COMPUTER SCIENCE": "CSE",
    "COMPUTER SCIENCE AND ENGINEERING": "CSE",
    "INFORMATION TECHNOLOGY": "IT",
    "ELECTRONICS": "ECE",
    "ELECTRONICS AND COMMUNICATION": "ECE",
    "ELECTRICAL": "EE",
    "EEE": "EE",
    "MECH": "ME",
    "MECHANICAL": "ME",
    "MECHANICAL ENGINEERING": "ME",
    "CIVIL": "CE",
    "CIVIL ENGINEERING": "CE",
    "AI & DS": "AIDS",
    "AI & ML": "AIML",
}


def normalize_branch(value: str) -> str:
    cleaned = value.strip().upper()
    return BRANCH_ALIASES.get(cleaned, cleaned)
class NoticeMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(description="Short title of the opportunity, drive, or policy")
    organization: str | None = Field(
        default=None,
        description="Company, placement cell, or scholarship body",
    )
    category: Literal["internship", "placement", "scholarship", "policy", "event"]
    eligible_semesters: list[int] = Field(
        default_factory=list,
        description="Eligible semester numbers (e.g. [5, 6]). Empty if open to all.",
    )
    eligible_branches: list[str] = Field(
        default_factory=list,
        description="Normalized branch codes (e.g. ['CSE', 'IT', 'ECE']). Empty if open to all.",
    )
    min_cgpa: float | None = Field(
        default=None,
        description="Minimum CGPA on a 10-point scale, or null if unspecified",
    )
    active_backlogs_allowed: bool | None = Field(
        default=None,
        description="False if 'no active backlogs' is required, null if unspecified",
    )
    deadline_iso: str | None = Field(
        default=None,
        description="Application deadline in YYYY-MM-DD format, or null if not stated",
    )
    notice_date_iso: str | None = Field(
        default=None,
        description="Date the notice was issued in YYYY-MM-DD format, or null if not stated",
    )
    apply_link: str | None = Field(
        default=None,
        description="Application URL or portal name if mentioned",
    )
    @field_validator("eligible_branches", mode="after")
    @classmethod
    def _normalize_branches(cls, values: list[str]) -> list[str]:
        return [normalize_branch(v) for v in values]


class DocumentChunk(BaseModel):
    doc_hash: str
    source_file: str
    page_number: int
    chunk_index: int
    raw_text: str
    metadata: NoticeMetadata

    @property
    def point_id(self) -> str:
        """Deterministic UUIDv5 so re-ingesting the same notice updates in place."""
        key = f"{self.doc_hash}_{self.page_number}_{self.chunk_index}"
        return str(uuid5(NAMESPACE_DNS, key))

    @property
    def embedded_text(self) -> str:
        """Prepend key metadata so isolated chunks retain notice context when embedded."""
        org = self.metadata.organization or "Campus"
        deadline = self.metadata.deadline_iso or "Unspecified"
        header = f"[Title: {self.metadata.title} | Org: {org} | Category: {self.metadata.category} | Deadline: {deadline}]"
        return f"{header}\n{self.raw_text}"

    def to_payload(self) -> dict[str, Any]:
        """Flatten chunk fields and NoticeMetadata into a Qdrant payload dict."""
        payload = self.metadata.model_dump()
        payload.update(
            {
                "doc_hash": self.doc_hash,
                "source_file": self.source_file,
                "page_number": self.page_number,
                "chunk_index": self.chunk_index,
                "text": self.raw_text,
            }
        )
        return payload