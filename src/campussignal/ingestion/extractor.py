from datetime import date
from typing import Any
from groq import Groq
from campussignal.config import Settings
from campussignal.schemas import NoticeMetadata

SYSTEM_PROMPT = """You extract structured eligibility metadata from Indian college placement notices,
internship announcements, scholarship PDFs, and university policies.

Rules:
- Normalize branch names to standard short codes (e.g., CSE, IT, ECE, EE, ME, CE, AIDS, AIML).
- If a notice says "3rd year", map to semesters [5, 6]; "4th year" -> [7, 8]; "2nd year" -> [3, 4].
- If open to all branches or semesters, return an empty list [].
- Convert all dates to YYYY-MM-DD. If no year is stated, infer from the notice date or current year.
- Never guess values not supported by the text; use null when unspecified.
"""


def _strict_schema(model_cls: type[NoticeMetadata]) -> dict[str, Any]:
    schema = model_cls.model_json_schema()
    schema["additionalProperties"] = False
    schema["required"] = list(schema.get("properties", {}).keys())
    return schema


class MetadataExtractor:
    def __init__(self, settings: Settings) -> None:
        self.client = Groq(api_key=settings.groq_api_key)
        self.model = settings.groq_model
        self._schema = _strict_schema(NoticeMetadata)

    def extract(self, text: str, max_chars: int = 12000) -> NoticeMetadata:
        clipped = text[:max_chars]
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Today's date: {date.today().isoformat()}\n\nNotice text:\n{clipped}",
                },
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "notice_metadata",
                    "strict": True,
                    "schema": self._schema,
                },
            },
        )
        raw_json = response.choices[0].message.content or "{}"
        return NoticeMetadata.model_validate_json(raw_json)