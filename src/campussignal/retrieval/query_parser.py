
from typing import Any, Literal

from campussignal.schemas import normalize_branch
from groq import Groq
from pydantic import BaseModel, ConfigDict, Field, field_validator

from campussignal.config import Settings


QUERY_SYSTEM_PROMPT = """You parse a college student's natural-language question into structured search filters.

Rules:
- Normalize branch names to standard short codes: CSE, IT, ECE, EE, ME, CE, AIDS, AIML (e.g., "Mechanical" -> "ME", "Computer Science" -> "CSE").
- Map year mentions: "3rd year" -> semester 5, "4th year" -> semester 7, "2nd year" -> semester 3.
- Category routing:
  - Always include "internship", "placement", or "scholarship" whenever the user asks about internships, placement drives, specific company drives, or scholarships—including eligibility checks ("Am I eligible for X?") and past/expired queries.
  - Use ["policy"] ONLY for general university or T&P rules (Dream/Super-Dream offers, One-Student-One-Offer, PPO conversion rules, general backlog rules) when the user is NOT asking about a specific drive, internship, or scholarship.
  - Leave `categories` as [] ONLY if the user does not specify any opportunity type or policy topic.
- Set `include_expired` to true ONLY if the user explicitly asks about past, closed, or expired notices.
- Set `semantic_query` to a concise search phrase capturing what they are looking for.
- Leave any unmentioned field as null.
"""



class QueryFilters(BaseModel):
  
    model_config = ConfigDict(extra="forbid")

    semantic_query: str = Field(description="Clean search query for vector similarity")
    categories: list[Literal["internship", "placement", "scholarship", "policy", "event"]] = Field(
        default_factory=list,
        description="One or more categories mentioned by the user. Empty list if unspecified.",
    )
    semester: int | None = Field(default=None, description="Student's current semester (1-8)")
    branch: str | None = Field(default=None, description="Normalized branch code like CSE, IT, ECE")
    cgpa: float | None = Field(default=None, description="Student's CGPA on a 10-point scale")
    has_active_backlogs: bool | None = Field(default=None, description="True if student mentions having an active backlog")
    include_expired: bool = Field(default=False, description="True only if user asks for past/expired notices")
    @field_validator("branch", mode="after")
    @classmethod
    def _normalize_branch(cls, value: str | None) -> str | None:
       return normalize_branch(value) if value else None


def _strict_schema(model_cls: type[QueryFilters]) -> dict[str, Any]:
    schema = model_cls.model_json_schema()
    schema["additionalProperties"] = False
    schema["required"] = list(schema.get("properties", {}).keys())
    return schema


class QueryParser:
    def __init__(self, settings: Settings) -> None:
        self.client = Groq(api_key=settings.groq_api_key)
        self.model = settings.groq_model
        self._schema = _strict_schema(QueryFilters)

    def parse(self, user_query: str) -> QueryFilters:
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[
                {"role": "system", "content": QUERY_SYSTEM_PROMPT},
                {"role": "user", "content": user_query},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "query_filters",
                    "strict": True,
                    "schema": self._schema,
                },
            },
        )
        raw = response.choices[0].message.content or "{}"
        return QueryFilters.model_validate_json(raw)
