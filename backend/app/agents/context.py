"""What the agents tell the model about the user, the database and the evidence."""

from pathlib import Path

from app.agents.models import Role
from app.retrieval.chunks import Chunk
from app.sql.execute import MAX_ROWS, QueryResult

PROMPTS = Path(__file__).with_name("prompts")
SCHEMA = Path(__file__).parents[1] / "seed" / "schema.sql"

# This only informs the model. It does not enforce access, which arrives in milestone 14.
USERS: dict[Role, str] = {
    "admin": "an administrator who may see all regions",
    "analyst_north": "an analyst who may only see the north region",
    "analyst_south": "an analyst who may only see the south region",
}


def read_schema() -> str:
    """The same file that creates the tables, without the DROP at the top."""
    _, create, tables = SCHEMA.read_text().partition("CREATE TABLE")
    return create + tables


def format_passages(chunks: list[Chunk]) -> str:
    return "\n\n".join(
        f"Passage from document id {chunk.document_id}, page {chunk.page}:\n{chunk.text}"
        for chunk in chunks
    )


def format_result(result: QueryResult, max_rows: int = MAX_ROWS) -> str:
    lines = [" | ".join(result.columns)]
    lines += [" | ".join(str(value) for value in row) for row in result.rows[:max_rows]]
    if result.truncated or len(result.rows) > max_rows:
        lines.append("(more rows were cut off)")
    return "\n".join(lines)
