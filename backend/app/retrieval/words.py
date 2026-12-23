"""Word search (BM25): finds exact words, which search by meaning can miss."""

import re
import zlib
from collections import Counter

from qdrant_client.models import SparseVector

# The usual BM25 settings: how fast repeats stop counting, and how much length matters.
REPEAT_LIMIT = 1.2
LENGTH_WEIGHT = 0.75


def split_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def document_vectors(texts: list[str]) -> list[SparseVector]:
    """One weight per word. Qdrant multiplies it by how rare the word is."""
    word_lists = [split_words(text) for text in texts]
    average_length = sum(len(words) for words in word_lists) / len(word_lists)
    vectors = []
    for words in word_lists:
        length = 1 - LENGTH_WEIGHT + LENGTH_WEIGHT * len(words) / average_length
        weights = {
            _word_id(word): count * (REPEAT_LIMIT + 1) / (count + REPEAT_LIMIT * length)
            for word, count in Counter(words).items()
        }
        vectors.append(SparseVector(indices=list(weights), values=list(weights.values())))
    return vectors


def question_vector(question: str) -> SparseVector:
    ids = sorted({_word_id(word) for word in split_words(question)})
    return SparseVector(indices=ids, values=[1.0] * len(ids))


def _word_id(word: str) -> int:
    # Qdrant needs numbers. Unlike hash(), crc32 gives the same number in every run.
    return zlib.crc32(word.encode())
