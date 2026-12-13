from datetime import date
from groq import Groq
from campussignal.config import Settings

ANSWER_SYSTEM_PROMPT = """You are CampusSignal, an assistant for college placement notices, internships, scholarships, and university policies.

Strict Rules:
- Answer ONLY using the provided notice excerpts. Never invent deadlines, stipends, or eligibility rules.
- Cite every claim inline using the exact format `[source_file | p. page_number]`.
- Always highlight the application deadline and any key eligibility conditions (CGPA, branch, semester, backlogs).
- If the provided excerpts do not answer the question, state clearly that no matching active notice was found.
"""


def _format_context(chunks: list[dict]) -> str:
    blocks = []
    for i, c in enumerate(chunks, start=1):
        blocks.append(
            f"### Source {i}: [{c.get('source_file')} | p. {c.get('page_number')}]\n"
            f"Title: {c.get('title')} | Category: {c.get('category')} | Deadline: {c.get('deadline_iso')}\n"
            f"Min CGPA: {c.get('min_cgpa')} | Semesters: {c.get('eligible_semesters')} | Branches: {c.get('eligible_branches')}\n"
            f"Content:\n{c.get('text')}"
        )
    return "\n\n".join(blocks)


class AnswerGenerator:
    def __init__(self, settings: Settings) -> None:
        self.client = Groq(api_key=settings.groq_api_key)
        self.model = settings.groq_model

    def generate(self, user_query: str, chunks: list[dict], profile: dict | None = None) -> str:
        if not chunks:
            return "No active notices in the database match your eligibility criteria."

        profile_line = ""
        if profile:
            parts = [
                f"Semester: {profile['semester']}" if profile.get("semester") else None,
                f"Branch: {profile['branch']}" if profile.get("branch") else None,
                f"CGPA: {profile['cgpa']}" if profile.get("cgpa") is not None else None,
                f"Active Backlogs: {profile['has_active_backlogs']}" if profile.get("has_active_backlogs") is not None else None,
            ]
            filled = [p for p in parts if p]
            if filled:
                profile_line = f"Student Profile: {', '.join(filled)}\n"

        context = _format_context(chunks)
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0.1,
            messages=[
                {"role": "system", "content": ANSWER_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"Today's date: {date.today().isoformat()}\n"
                        f"{profile_line}\n"
                        f"Student Question: {user_query}\n\n"
                        f"Retrieved Notices:\n{context}"
                    ),
                },
            ],
        )
        return response.choices[0].message.content or "Unable to generate a response."