"""Hybrid search engine combining BM25 and vector search."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pythonrag.core.search.bm25 import BM25Index, BM25Result
from pythonrag.core.search.vector_store import VectorStore, VectorSearchResult


@dataclass
class SearchResult:
    """A combined search result."""

    doc_id: str
    score: float
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    bm25_score: float | None = None
    vector_score: float | None = None


class HybridSearchEngine:
    """Hybrid search engine combining BM25 and vector search.

    This engine combines keyword-based (BM25) and semantic (vector) search
    to provide more relevant and comprehensive search results.

    Fusion methods:
    - weighted: Weighted average of normalized scores
    - rrf: Reciprocal Rank Fusion
    - max: Maximum of the two scores
    """

    def __init__(
        self,
        bm25_weight: float = 0.4,
        vector_weight: float = 0.6,
        fusion_method: str = "weighted",
        bm25_k1: float = 1.5,
        bm25_b: float = 0.75,
        embedding_dimension: int = 384,
        embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
    ) -> None:
        self.bm25_weight = bm25_weight
        self.vector_weight = vector_weight
        self.fusion_method = fusion_method

        self.bm25 = BM25Index(k1=bm25_k1, b=bm25_b)
        self.vector_store = VectorStore(
            dimension=embedding_dimension,
            model_name=embedding_model,
        )

        self._doc_count: int = 0

    def add_document(
        self,
        doc_id: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Add a document to both indexes.

        Args:
            doc_id: Unique document identifier
            content: Document content
            metadata: Optional metadata
        """
        self.bm25.add_document(doc_id, content, metadata)
        self.vector_store.add_document(doc_id, content, metadata)
        self._doc_count += 1

    def add_documents(
        self,
        documents: list[dict[str, Any]],
    ) -> None:
        """Add multiple documents to both indexes.

        Args:
            documents: List of documents with doc_id, content, metadata
        """
        for doc in documents:
            self.add_document(
                doc_id=doc["doc_id"],
                content=doc["content"],
                metadata=doc.get("metadata"),
            )

    def remove_document(self, doc_id: str) -> bool:
        """Remove a document from both indexes.

        Args:
            doc_id: Document ID to remove

        Returns:
            True if removed from both
        """
        bm25_removed = self.bm25.remove_document(doc_id)
        vector_removed = self.vector_store.remove_document(doc_id)

        if bm25_removed and vector_removed:
            self._doc_count -= 1
            return True

        return False

    def search(
        self,
        query: str,
        top_k: int = 10,
        bm25_top_k: int | None = None,
        vector_top_k: int | None = None,
    ) -> list[SearchResult]:
        """Search using hybrid approach.

        Args:
            query: Search query
            top_k: Number of final results
            bm25_top_k: Number of BM25 results (default: top_k * 2)
            vector_top_k: Number of vector results (default: top_k * 2)

        Returns:
            List of combined search results
        """
        if bm25_top_k is None:
            bm25_top_k = top_k * 2
        if vector_top_k is None:
            vector_top_k = top_k * 2

        bm25_results = self.bm25.search(query, bm25_top_k)
        vector_results = self.vector_store.search(query, vector_top_k)

        if self.fusion_method == "weighted":
            return self._weighted_fusion(bm25_results, vector_results, top_k)
        elif self.fusion_method == "rrf":
            return self._rrf_fusion(bm25_results, vector_results, top_k)
        elif self.fusion_method == "max":
            return self._max_fusion(bm25_results, vector_results, top_k)
        else:
            return self._weighted_fusion(bm25_results, vector_results, top_k)

    def _weighted_fusion(
        self,
        bm25_results: list[BM25Result],
        vector_results: list[VectorSearchResult],
        top_k: int,
    ) -> list[SearchResult]:
        """Combine results using weighted average of normalized scores."""
        bm25_scores = {r.doc_id: r.score for r in bm25_results}
        vector_scores = {r.doc_id: r.score for r in vector_results}

        all_doc_ids = set(bm25_scores.keys()) | set(vector_scores.keys())

        max_bm25 = max(bm25_scores.values()) if bm25_scores else 1.0
        max_vector = max(vector_scores.values()) if vector_scores else 1.0

        combined: list[tuple[str, float, float, float]] = []
        for doc_id in all_doc_ids:
            bm25_norm = bm25_scores.get(doc_id, 0.0) / max_bm25 if max_bm25 > 0 else 0.0
            vector_norm = vector_scores.get(doc_id, 0.0) / max_vector if max_vector > 0 else 0.0

            combined_score = (
                self.bm25_weight * bm25_norm +
                self.vector_weight * vector_norm
            )

            combined.append((doc_id, combined_score, bm25_scores.get(doc_id, 0.0), vector_scores.get(doc_id, 0.0)))

        combined.sort(key=lambda x: x[1], reverse=True)

        results: list[SearchResult] = []
        for doc_id, score, bm25_score, vector_score in combined[:top_k]:
            doc = self.bm25.get_document(doc_id)
            if doc:
                results.append(SearchResult(
                    doc_id=doc_id,
                    score=score,
                    content=doc.content,
                    metadata=doc.metadata,
                    bm25_score=bm25_score,
                    vector_score=vector_score,
                ))

        return results

    def _rrf_fusion(
        self,
        bm25_results: list[BM25Result],
        vector_results: list[VectorSearchResult],
        top_k: int,
        k: int = 60,
    ) -> list[SearchResult]:
        """Combine results using Reciprocal Rank Fusion.

        RRF score = Σ 1 / (k + rank)
        """
        rrf_scores: dict[str, float] = {}
        bm25_ranks: dict[str, int] = {}
        vector_ranks: dict[str, int] = {}

        for rank, result in enumerate(bm25_results, 1):
            rrf_scores[result.doc_id] = rrf_scores.get(result.doc_id, 0.0) + 1.0 / (k + rank)
            bm25_ranks[result.doc_id] = rank

        for rank, result in enumerate(vector_results, 1):
            rrf_scores[result.doc_id] = rrf_scores.get(result.doc_id, 0.0) + 1.0 / (k + rank)
            vector_ranks[result.doc_id] = rank

        sorted_docs = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)

        results: list[SearchResult] = []
        for doc_id, score in sorted_docs[:top_k]:
            doc = self.bm25.get_document(doc_id)
            if doc:
                bm25_result = next((r for r in bm25_results if r.doc_id == doc_id), None)
                vector_result = next((r for r in vector_results if r.doc_id == doc_id), None)

                results.append(SearchResult(
                    doc_id=doc_id,
                    score=score,
                    content=doc.content,
                    metadata=doc.metadata,
                    bm25_score=bm25_result.score if bm25_result else None,
                    vector_score=vector_result.score if vector_result else None,
                ))

        return results

    def _max_fusion(
        self,
        bm25_results: list[BM25Result],
        vector_results: list[VectorSearchResult],
        top_k: int,
    ) -> list[SearchResult]:
        """Combine results using maximum score."""
        bm25_scores = {r.doc_id: r.score for r in bm25_results}
        vector_scores = {r.doc_id: r.score for r in vector_results}

        all_doc_ids = set(bm25_scores.keys()) | set(vector_scores.keys())

        max_bm25 = max(bm25_scores.values()) if bm25_scores else 1.0
        max_vector = max(vector_scores.values()) if vector_scores else 1.0

        combined: list[tuple[str, float, float, float]] = []
        for doc_id in all_doc_ids:
            bm25_norm = bm25_scores.get(doc_id, 0.0) / max_bm25 if max_bm25 > 0 else 0.0
            vector_norm = vector_scores.get(doc_id, 0.0) / max_vector if max_vector > 0 else 0.0

            max_score = max(bm25_norm, vector_norm)

            combined.append((doc_id, max_score, bm25_scores.get(doc_id, 0.0), vector_scores.get(doc_id, 0.0)))

        combined.sort(key=lambda x: x[1], reverse=True)

        results: list[SearchResult] = []
        for doc_id, score, bm25_score, vector_score in combined[:top_k]:
            doc = self.bm25.get_document(doc_id)
            if doc:
                results.append(SearchResult(
                    doc_id=doc_id,
                    score=score,
                    content=doc.content,
                    metadata=doc.metadata,
                    bm25_score=bm25_score,
                    vector_score=vector_score,
                ))

        return results

    def bm25_only_search(self, query: str, top_k: int = 10) -> list[BM25Result]:
        """Search using BM25 only.

        Args:
            query: Search query
            top_k: Number of results

        Returns:
            List of BM25 results
        """
        return self.bm25.search(query, top_k)

    def vector_only_search(self, query: str, top_k: int = 10) -> list[VectorSearchResult]:
        """Search using vector search only.

        Args:
            query: Search query
            top_k: Number of results

        Returns:
            List of vector search results
        """
        return self.vector_store.search(query, top_k)

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        """Get a document by ID.

        Args:
            doc_id: Document ID

        Returns:
            Document data or None
        """
        doc = self.bm25.get_document(doc_id)
        if doc:
            return {
                "doc_id": doc.doc_id,
                "content": doc.content,
                "metadata": doc.metadata,
            }
        return None

    def get_stats(self) -> dict[str, Any]:
        """Get engine statistics.

        Returns:
            Dictionary with statistics
        """
        return {
            "document_count": self._doc_count,
            "bm25_weight": self.bm25_weight,
            "vector_weight": self.vector_weight,
            "fusion_method": self.fusion_method,
            "bm25_stats": self.bm25.get_stats(),
            "vector_stats": self.vector_store.get_stats(),
        }

    def clear(self) -> None:
        """Clear all documents from both indexes."""
        self.bm25.clear()
        self.vector_store.clear()
        self._doc_count = 0

    def save(self, path: Path) -> None:
        """Save the engine to a directory.

        Args:
            path: Directory path
        """
        path.mkdir(parents=True, exist_ok=True)
        self.bm25.save(path / "bm25.json")
        self.vector_store.save(path / "vectors")

    @classmethod
    def load(cls, path: Path) -> "HybridSearchEngine":
        """Load an engine from a directory.

        Args:
            path: Directory path

        Returns:
            Loaded HybridSearchEngine
        """
        bm25 = BM25Index.load(path / "bm25.json")
        vector_store = VectorStore.load(path / "vectors")

        engine = cls()
        engine.bm25 = bm25
        engine.vector_store = vector_store
        engine._doc_count = len(bm25.documents)

        return engine
