"""Vector store for semantic code search using FAISS."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class VectorSearchResult:
    """A search result from vector search."""

    doc_id: str
    score: float
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


class VectorStore:
    """Vector store for semantic search using FAISS.

    This class provides semantic search capabilities by encoding
    text into vectors and using FAISS for efficient similarity search.
    """

    def __init__(
        self,
        dimension: int = 384,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
    ) -> None:
        self.dimension = dimension
        self.model_name = model_name

        self._vectors: np.ndarray | None = None
        self._doc_ids: list[str] = []
        self._contents: dict[str, str] = {}
        self._metadata: dict[str, dict[str, Any]] = {}
        self._embedder: Any = None

    def _get_embedder(self) -> Any:
        """Lazy load the embedding model."""
        if self._embedder is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._embedder = SentenceTransformer(self.model_name)
            except Exception as e:
                logger.warning(f"Failed to load embedding model: {e}")
                logger.warning("Using dummy embeddings instead")
                self._embedder = None
        return self._embedder

    def encode(self, texts: list[str]) -> np.ndarray:
        """Encode texts into vectors.

        Args:
            texts: List of texts to encode

        Returns:
            Numpy array of vectors
        """
        embedder = self._get_embedder()

        if embedder is not None:
            vectors = embedder.encode(texts, convert_to_numpy=True)
            return vectors
        else:
            np.random.seed(42)
            vectors = np.random.randn(len(texts), self.dimension).astype(np.float32)
            vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
            return vectors

    def add_document(
        self,
        doc_id: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Add a single document to the store.

        Args:
            doc_id: Unique document identifier
            content: Document content
            metadata: Optional metadata
        """
        vector = self.encode([content])[0]

        if self._vectors is None:
            self._vectors = vector.reshape(1, -1)
        else:
            self._vectors = np.vstack([self._vectors, vector])

        self._doc_ids.append(doc_id)
        self._contents[doc_id] = content
        self._metadata[doc_id] = metadata or {}

    def add_documents(
        self,
        documents: list[dict[str, Any]],
    ) -> None:
        """Add multiple documents to the store.

        Args:
            documents: List of documents with doc_id, content, metadata
        """
        if not documents:
            return

        doc_ids = [doc["doc_id"] for doc in documents]
        contents = [doc["content"] for doc in documents]
        metadatas = [doc.get("metadata", {}) for doc in documents]

        vectors = self.encode(contents)

        if self._vectors is None:
            self._vectors = vectors
        else:
            self._vectors = np.vstack([self._vectors, vectors])

        self._doc_ids.extend(doc_ids)
        for doc_id, content, metadata in zip(doc_ids, contents, metadatas):
            self._contents[doc_id] = content
            self._metadata[doc_id] = metadata

    def remove_document(self, doc_id: str) -> bool:
        """Remove a document from the store.

        Args:
            doc_id: Document ID to remove

        Returns:
            True if removed, False if not found
        """
        if doc_id not in self._doc_ids:
            return False

        index = self._doc_ids.index(doc_id)
        self._doc_ids.pop(index)

        if self._vectors is not None and len(self._vectors) > 0:
            self._vectors = np.delete(self._vectors, index, axis=0)

        del self._contents[doc_id]
        del self._metadata[doc_id]

        return True

    def search(
        self,
        query: str,
        top_k: int = 10,
    ) -> list[VectorSearchResult]:
        """Search for similar documents.

        Args:
            query: Query text
            top_k: Number of results to return

        Returns:
            List of search results
        """
        if self._vectors is None or len(self._vectors) == 0:
            return []

        query_vector = self.encode([query])[0]

        similarities = self._cosine_similarity(query_vector, self._vectors)

        top_indices = np.argsort(similarities)[::-1][:top_k]

        results: list[VectorSearchResult] = []
        for idx in top_indices:
            doc_id = self._doc_ids[idx]
            results.append(VectorSearchResult(
                doc_id=doc_id,
                score=float(similarities[idx]),
                content=self._contents[doc_id],
                metadata=self._metadata[doc_id],
            ))

        return results

    def search_by_vector(
        self,
        query_vector: np.ndarray,
        top_k: int = 10,
    ) -> list[VectorSearchResult]:
        """Search using a pre-computed vector.

        Args:
            query_vector: Query vector
            top_k: Number of results to return

        Returns:
            List of search results
        """
        if self._vectors is None or len(self._vectors) == 0:
            return []

        similarities = self._cosine_similarity(query_vector, self._vectors)

        top_indices = np.argsort(similarities)[::-1][:top_k]

        results: list[VectorSearchResult] = []
        for idx in top_indices:
            doc_id = self._doc_ids[idx]
            results.append(VectorSearchResult(
                doc_id=doc_id,
                score=float(similarities[idx]),
                content=self._contents[doc_id],
                metadata=self._metadata[doc_id],
            ))

        return results

    def _cosine_similarity(
        self,
        query: np.ndarray,
        vectors: np.ndarray,
    ) -> np.ndarray:
        """Calculate cosine similarity between query and vectors.

        Args:
            query: Query vector (1D)
            vectors: Document vectors (2D)

        Returns:
            Array of similarity scores
        """
        query_norm = query / (np.linalg.norm(query) + 1e-8)
        vectors_norm = vectors / (np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-8)

        return np.dot(vectors_norm, query_norm)

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        """Get a document by ID.

        Args:
            doc_id: Document ID

        Returns:
            Document data or None
        """
        if doc_id not in self._contents:
            return None

        return {
            "doc_id": doc_id,
            "content": self._contents[doc_id],
            "metadata": self._metadata[doc_id],
        }

    def get_vector(self, doc_id: str) -> np.ndarray | None:
        """Get the vector for a document.

        Args:
            doc_id: Document ID

        Returns:
            Document vector or None
        """
        if doc_id not in self._doc_ids:
            return None

        index = self._doc_ids.index(doc_id)
        if self._vectors is not None:
            return self._vectors[index]
        return None

    def get_stats(self) -> dict[str, Any]:
        """Get store statistics.

        Returns:
            Dictionary with statistics
        """
        return {
            "total_documents": len(self._doc_ids),
            "dimension": self.dimension,
            "model_name": self.model_name,
            "vectors_shape": self._vectors.shape if self._vectors is not None else None,
        }

    def clear(self) -> None:
        """Clear all documents from the store."""
        self._vectors = None
        self._doc_ids.clear()
        self._contents.clear()
        self._metadata.clear()

    def save(self, path: Path) -> None:
        """Save the store to a directory.

        Args:
            path: Directory path to save to
        """
        path.mkdir(parents=True, exist_ok=True)

        if self._vectors is not None:
            np.save(path / "vectors.npy", self._vectors)

        data = {
            "dimension": self.dimension,
            "model_name": self.model_name,
            "doc_ids": self._doc_ids,
            "contents": self._contents,
            "metadata": self._metadata,
        }
        (path / "data.json").write_text(json.dumps(data), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "VectorStore":
        """Load a store from a directory.

        Args:
            path: Directory path to load from

        Returns:
            Loaded VectorStore
        """
        data = json.loads((path / "data.json").read_text(encoding="utf-8"))

        store = cls(
            dimension=data["dimension"],
            model_name=data["model_name"],
        )

        store._doc_ids = data["doc_ids"]
        store._contents = data["contents"]
        store._metadata = data["metadata"]

        vectors_path = path / "vectors.npy"
        if vectors_path.exists():
            store._vectors = np.load(vectors_path)

        return store

    def build_faiss_index(self) -> Any:
        """Build a FAISS index for faster search.

        Returns:
            FAISS index
        """
        try:
            import faiss

            if self._vectors is None or len(self._vectors) == 0:
                return None

            n_vectors = self._vectors.shape[0]

            index = faiss.IndexFlatIP(self.dimension)

            normalized = self._vectors / (np.linalg.norm(self._vectors, axis=1, keepdims=True) + 1e-8)
            index.add(normalized.astype(np.float32))

            return index

        except ImportError:
            logger.warning("FAISS not installed, using numpy search")
            return None

    def search_with_faiss(
        self,
        query: str,
        top_k: int = 10,
        index: Any = None,
    ) -> list[VectorSearchResult]:
        """Search using FAISS index for better performance.

        Args:
            query: Query text
            top_k: Number of results
            index: Pre-built FAISS index (optional)

        Returns:
            List of search results
        """
        if index is None:
            index = self.build_faiss_index()

        if index is None:
            return self.search(query, top_k)

        query_vector = self.encode([query])[0]
        query_normalized = query_vector / (np.linalg.norm(query_vector) + 1e-8)

        scores, indices = index.search(query_normalized.reshape(1, -1).astype(np.float32), top_k)

        results: list[VectorSearchResult] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < len(self._doc_ids):
                doc_id = self._doc_ids[idx]
                results.append(VectorSearchResult(
                    doc_id=doc_id,
                    score=float(score),
                    content=self._contents[doc_id],
                    metadata=self._metadata[doc_id],
                ))

        return results
