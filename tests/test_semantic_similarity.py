import unittest
from unittest.mock import patch

from jobs.semantic_similarity import (
    SemanticEmbeddingError,
    _embed_text,
    cosine_similarity,
    is_semantically_similar,
    semantic_similarity,
)


class SemanticSimilarityTests(unittest.TestCase):

    def tearDown(self):
        _embed_text.cache_clear()

    def test_identical_vectors_have_similarity_one(self):
        score = cosine_similarity(
            [1.0, 0.0],
            [1.0, 0.0],
        )
        self.assertAlmostEqual(score, 1.0)

    def test_orthogonal_vectors_have_similarity_zero(self):
        score = cosine_similarity(
            [1.0, 0.0],
            [0.0, 1.0],
        )
        self.assertAlmostEqual(score, 0.0)

    def test_zero_vector_returns_zero(self):
        self.assertEqual(
            cosine_similarity([0.0, 0.0], [1.0, 0.0]),
            0.0,
        )

    def test_mismatched_dimensions_raise_error(self):
        with self.assertRaises(ValueError):
            cosine_similarity([1.0], [1.0, 0.0])

    def test_empty_text_is_rejected(self):
        with self.assertRaises(ValueError):
            semantic_similarity("", "Teamwork")

    @patch(
        "jobs.semantic_similarity._embed_text",
        side_effect=[
            (1.0, 0.0),
            (0.8, 0.6),
        ],
    )
    def test_semantic_similarity_uses_embeddings(self, mock_embed):
        score = semantic_similarity("Teamwork", "Collaboration")
        self.assertAlmostEqual(score, 0.8)
        self.assertEqual(mock_embed.call_count, 2)

    @patch(
        "jobs.semantic_similarity.semantic_similarity",
        return_value=0.8,
    )
    def test_threshold_accepts_score_above_threshold(self, mock_score):
        self.assertTrue(
            is_semantically_similar(
                "Teamwork",
                "Collaboration",
                threshold=0.72,
            )
        )

    @patch(
        "jobs.semantic_similarity.semantic_similarity",
        return_value=0.4,
    )
    def test_threshold_rejects_score_below_threshold(self, mock_score):
        self.assertFalse(
            is_semantically_similar(
                "Teamwork",
                "Payroll tax regulations",
                threshold=0.72,
            )
        )

    def test_invalid_threshold_is_rejected(self):
        with self.assertRaises(ValueError):
            is_semantically_similar(
                "Teamwork",
                "Collaboration",
                threshold=1.5,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
