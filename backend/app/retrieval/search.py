"""Stores document chunks in Qdrant and finds the ones closest in meaning to a question."""

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from app.gateway.gateway import EMBEDDING_SIZE, Gateway
from app.retrieval.chunks import Chunk

COLLECTION = "documents"
# Gemini accepts at most 100 texts in one embedding request.
BATCH_SIZE = 100


class DocumentSearch:
    def __init__(self, qdrant_url: str, gateway: Gateway, collection: str = COLLECTION) -> None:
        self._qdrant = AsyncQdrantClient(url=qdrant_url, timeout=30)
        self._gateway = gateway
        self._collection = collection

    async def rebuild(self, chunks: list[Chunk]) -> None:
        """Replace everything in the index."""
        # Get the vectors first: if that fails, the old index is still there.
        vectors: list[list[float]] = []
        for start in range(0, len(chunks), BATCH_SIZE):
            texts = [chunk.text for chunk in chunks[start : start + BATCH_SIZE]]
            vectors += (await self._gateway.embed(texts, "RETRIEVAL_DOCUMENT"))[0]

        if await self._qdrant.collection_exists(self._collection):
            await self._qdrant.delete_collection(self._collection)
        await self._qdrant.create_collection(
            self._collection,
            vectors_config=VectorParams(size=EMBEDDING_SIZE, distance=Distance.COSINE),
        )
        await self._qdrant.upsert(
            self._collection,
            [
                PointStruct(id=number, vector=vector, payload=chunk.model_dump())
                for number, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
            ],
            wait=True,
        )

    async def is_ready(self) -> bool:
        return await self._qdrant.collection_exists(self._collection)

    async def search(self, question: str, limit: int) -> tuple[list[Chunk], float]:
        """Return the closest chunks, best first, and the cost of the search."""
        vectors, cost = await self._gateway.embed([question], "RETRIEVAL_QUERY")
        found = await self._qdrant.query_points(self._collection, query=vectors[0], limit=limit)
        return [Chunk.model_validate(point.payload) for point in found.points], cost

    async def close(self) -> None:
        await self._qdrant.close()
