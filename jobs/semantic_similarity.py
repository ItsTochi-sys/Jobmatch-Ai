"""Local semantic similarity using Ollama embeddings."""

import math
import os
from functools import lru_cache
from typing import Sequence

import ollama


OLLAMA_HOST = os.getenv(
    "JOBMATCH_OLLAMA_HOST",
    "http://localhost:12000",
)
EMBEDDING_MODEL = os.getenv(
    "JOBMATCH_EMBEDDING_MODEL",
    "nomic-embed-text",
)


EMBEDDING_TIMEOUT = float(os.getenv("JOBMATCH_EMBEDDING_TIMEOUT", "60"))
EMBEDDING_KEEP_ALIVE = os.getenv("JOBMATCH_EMBEDDING_KEEP_ALIVE", "30m")


class SemanticEmbeddingError(RuntimeError):
    """Raised when local semantic embeddings cannot be generated."""


@lru_cache(maxsize=2048)
def _embed_text(text: str) -> tuple[float, ...]:
    """Generate and cache one text embedding."""

    if not text or not text.strip():
        raise ValueError("Text must not be empty.")

    try:
        client = ollama.Client(host=OLLAMA_HOST, timeout=EMBEDDING_TIMEOUT)
        response = client.embed(
            model=EMBEDDING_MODEL,
            input=text.strip(),
            keep_alive=EMBEDDING_KEEP_ALIVE,
        )
        embedding = response.embeddings[0]

    except Exception as exc:
        raise SemanticEmbeddingError(
            "Could not generate a local embedding. "
            f"Check that Ollama is running at {OLLAMA_HOST} "
            f"and that {EMBEDDING_MODEL!r} is installed."
        ) from exc

    if not embedding:
        raise SemanticEmbeddingError(
            "Ollama returned an empty embedding."
        )

    return tuple(float(value) for value in embedding)


def cosine_similarity(
    left: Sequence[float],
    right: Sequence[float],
) -> float:
    """Calculate cosine similarity between two vectors."""

    if not left or not right:
        raise ValueError("Embedding vectors must not be empty.")

    if len(left) != len(right):
        raise ValueError(
            "Embedding vectors must have the same dimensions."
        )

    dot_product = sum(
        a * b for a, b in zip(left, right)
    )
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))

    if left_norm == 0 or right_norm == 0:
        return 0.0

    return dot_product / (left_norm * right_norm)


def semantic_similarity(
    left_text: str,
    right_text: str,
) -> float:
    """Return cosine similarity for two text strings."""

    if not left_text or not left_text.strip():
        raise ValueError("Left text must not be empty.")

    if not right_text or not right_text.strip():
        raise ValueError("Right text must not be empty.")

    left_embedding = _embed_text(left_text.strip())
    right_embedding = _embed_text(right_text.strip())

    return cosine_similarity(
        left_embedding,
        right_embedding,
    )


def is_semantically_similar(
    left_text: str,
    right_text: str,
    threshold: float = 0.72,
) -> bool:
    """
    Apply a configurable similarity threshold.

    The default is provisional. It must be calibrated on project
    examples before being used to influence candidate matching.
    """

    if not 0.0 <= threshold <= 1.0:
        raise ValueError("Threshold must be between 0 and 1.")

    return semantic_similarity(
        left_text,
        right_text,
    ) >= threshold
