"""Stores document chunks in Qdrant and finds the ones that help to answer a question."""

import re
from pathlib import Path

from pydantic import BaseModel
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    Filter,
    Fusion,
    FusionQuery,
    IsNullCondition,
    Modifier,
    PayloadField,
    PointStruct,
    Prefetch,
    SparseVectorParams,
    VectorParams,
)

from app.gateway.gateway import EMBEDDING_SIZE, Gateway
from app.retrieval.chunks import Chunk
from app.retrieval.words import document_vectors, question_vector

COLLECTION = "documents"
# Gemini accepts at most 100 texts in one embedding request.
BATCH_SIZE = 100
# How many chunks to look at before filtering duplicates and reranking.
CANDIDATES = 30
RERANK_PAGES = 12

# The names of the vectors stored for each chunk.
MEANING = "meaning"
MEANING_WITH_TITLE = "meaning_with_title"
WORDS = "words"

RERANK_PROMPT = Path(__file__).parents[1] / "agents" / "prompts" / "rerank_v1.md"
ASKS_ABOUT_THE_PAST = re.compile(
    r"\b(old|older|previous|previously|former|formerly|earlier|original|used to|version)\b", re.I
)


class SearchOptions(BaseModel):
    """Each option is one improvement. With all of them off, this is the baseline search."""

    # Search each chunk together with its document title.
    titles: bool = False
    # Combine search by meaning with search by exact words.
    hybrid: bool = False
    # Leave out replaced documents, unless the question asks about the past.
    current_only: bool = False
    # Return whole pages, each page once, instead of chunks.
    whole_pages: bool = False
    # Let the chat model sort the best pages.
    rerank: bool = False


class PageOrder(BaseModel):
    numbers: list[int]


class DocumentSearch:
    def __init__(self, qdrant_url: str, gateway: Gateway, collection: str = COLLECTION) -> None:
        self._qdrant = AsyncQdrantClient(url=qdrant_url, timeout=30)
        self._gateway = gateway
        self._collection = collection
        self._rerank_prompt = RERANK_PROMPT.read_text()

    async def rebuild(self, chunks: list[Chunk]) -> None:
        """Replace everything in the index."""
        # Get the vectors first: if that fails, the old index is still there.
        titled_texts = [f"{chunk.title}, version {chunk.version}\n{chunk.text}" for chunk in chunks]
        meaning = await self._embed_all([chunk.text for chunk in chunks])
        meaning_with_title = await self._embed_all(titled_texts)
        words = document_vectors(titled_texts)

        if await self._qdrant.collection_exists(self._collection):
            await self._qdrant.delete_collection(self._collection)
        size = VectorParams(size=EMBEDDING_SIZE, distance=Distance.COSINE)
        await self._qdrant.create_collection(
            self._collection,
            vectors_config={MEANING: size, MEANING_WITH_TITLE: size},
            # IDF makes rare words count more than common ones.
            sparse_vectors_config={WORDS: SparseVectorParams(modifier=Modifier.IDF)},
        )
        await self._qdrant.upsert(
            self._collection,
            [
                PointStruct(
                    id=number,
                    vector={
                        MEANING: meaning[number],
                        MEANING_WITH_TITLE: meaning_with_title[number],
                        WORDS: words[number],
                    },
                    payload=chunk.model_dump(mode="json"),
                )
                for number, chunk in enumerate(chunks)
            ],
            wait=True,
        )

    async def _embed_all(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = texts[start : start + BATCH_SIZE]
            vectors += (await self._gateway.embed(batch, "RETRIEVAL_DOCUMENT"))[0]
        return vectors

    async def is_ready(self) -> bool:
        """False when there is no index, or when an older version of this code made it."""
        if not await self._qdrant.collection_exists(self._collection):
            return False
        vectors = (await self._qdrant.get_collection(self._collection)).config.params.vectors
        return isinstance(vectors, dict) and MEANING_WITH_TITLE in vectors

    async def search(
        self, question: str, limit: int, options: SearchOptions
    ) -> tuple[list[Chunk], float]:
        """Return the best chunks or pages, best first, and the cost of the search."""
        vectors, cost = await self._gateway.embed([question], "RETRIEVAL_QUERY")
        only = None
        if options.current_only and not ASKS_ABOUT_THE_PAST.search(question):
            only = Filter(must=[IsNullCondition(is_null=PayloadField(key="superseded_on"))])
        meaning = MEANING_WITH_TITLE if options.titles else MEANING

        if options.hybrid:
            # Each search makes its own ranking. Reciprocal rank fusion merges the two.
            words = question_vector(question)
            found = await self._qdrant.query_points(
                self._collection,
                prefetch=[
                    Prefetch(query=vectors[0], using=meaning, limit=CANDIDATES, filter=only),
                    Prefetch(query=words, using=WORDS, limit=CANDIDATES, filter=only),
                ],
                query=FusionQuery(fusion=Fusion.RRF),
                limit=CANDIDATES,
            )
        else:
            found = await self._qdrant.query_points(
                self._collection,
                query=vectors[0],
                using=meaning,
                limit=CANDIDATES,
                query_filter=only,
            )
        results = [Chunk.model_validate(point.payload) for point in found.points]

        if options.whole_pages:
            results = _whole_pages(results)
        if options.rerank:
            results, rerank_cost = await self._rerank(question, results[:RERANK_PAGES])
            cost += rerank_cost
        return results[:limit], cost

    async def _rerank(self, question: str, pages: list[Chunk]) -> tuple[list[Chunk], float]:
        listed = "\n\n".join(
            f"Page number {number}: {page.title}, version {page.version}, page {page.page}\n"
            f"{page.text}"
            for number, page in enumerate(pages)
        )
        reply = await self._gateway.generate(
            "rerank", self._rerank_prompt, f"Question: {question}\n\n{listed}", PageOrder
        )
        # Keep the model's order, ignore numbers that do not exist, and add what it left out.
        wanted = [number for number in reply.output.numbers if 0 <= number < len(pages)]
        order = dict.fromkeys([*wanted, *range(len(pages))])
        return [pages[number] for number in order], reply.cost_usd

    async def close(self) -> None:
        await self._qdrant.close()


def _whole_pages(chunks: list[Chunk]) -> list[Chunk]:
    """Swap each chunk for its page. A page counts once, at its best position."""
    pages: dict[tuple[str, int], Chunk] = {}
    for chunk in chunks:
        pages.setdefault(
            (chunk.document_id, chunk.page), chunk.model_copy(update={"text": chunk.page_text})
        )
    return list(pages.values())
