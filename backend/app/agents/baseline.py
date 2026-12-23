"""The baseline: simple vector search, one SQL query, one answer.

It is simple on purpose. Later versions are compared with it, so do not improve it.
"""

import psycopg
from pydantic import BaseModel

from app.agents.context import PROMPTS, USERS, format_passages, format_result, read_schema
from app.agents.models import Answer, Behaviour, DocumentPage, Role, Turn
from app.gateway.gateway import Gateway
from app.retrieval.search import DocumentSearch, SearchOptions
from app.settings import Settings
from app.sql.execute import execute_readonly

PASSAGES = 5

SQL_PROMPT = PROMPTS / "baseline_sql_v1.md"
ANSWER_PROMPT = PROMPTS / "baseline_answer_v1.md"


class SqlDraft(BaseModel):
    sql: str | None


class AnswerDraft(BaseModel):
    behaviour: Behaviour
    text: str
    citations: list[DocumentPage]


class Baseline:
    def __init__(
        self,
        settings: Settings,
        gateway: Gateway,
        search: DocumentSearch,
        options: SearchOptions | None = None,
    ) -> None:
        """Without options this is the baseline. Options change the search and nothing else."""
        self._settings = settings
        self._gateway = gateway
        self._search = search
        self._options = options or SearchOptions()
        self._schema = read_schema()
        self._sql_prompt = SQL_PROMPT.read_text()
        self._answer_prompt = ANSWER_PROMPT.read_text()

    async def answer(self, question: str, role: Role, history: list[Turn] | None = None) -> Answer:
        """Answers each question on its own. It does not use the history."""
        chunks, search_cost = await self._search.search(question, PASSAGES, self._options)
        context = f"User: {USERS[role]}\nQuestion: {question}\n\n{format_passages(chunks)}"

        draft = await self._gateway.generate(
            "baseline_sql",
            self._sql_prompt,
            f"Database schema:\n{self._schema}\n\n{context}",
            SqlDraft,
        )
        query = draft.output.sql
        result = await self._run(query) if query else "No query was needed."

        reply = await self._gateway.generate(
            "baseline_answer",
            self._answer_prompt,
            f"{context}\n\nQuery:\n{query}\n\nQuery result:\n{result}",
            AnswerDraft,
        )
        return Answer(
            behaviour=reply.output.behaviour,
            text=reply.output.text,
            sql=query,
            citations=reply.output.citations,
            retrieved=[DocumentPage(id=chunk.document_id, page=chunk.page) for chunk in chunks],
            cost_usd=search_cost + draft.cost_usd + reply.cost_usd,
            cached_calls=draft.cached + reply.cached,
        )

    async def _run(self, query: str) -> str:
        try:
            return format_result(await execute_readonly(self._settings, query))
        except psycopg.Error as error:
            # The baseline does not try again. Fixing failed queries is the planner's job.
            return f"The query failed: {error}"
