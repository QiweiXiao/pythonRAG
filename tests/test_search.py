"""Tests for search modules."""

import pytest
import tempfile
from pathlib import Path

from pythonrag.core.search.bm25 import BM25Index, BM25Result
from pythonrag.core.search.vector_store import VectorStore, VectorSearchResult
from pythonrag.core.search.hybrid_search import HybridSearchEngine, SearchResult


class TestBM25Index:
    """Tests for BM25Index."""

    def test_add_document(self) -> None:
        index = BM25Index()
        index.add_document("doc1", "def hello_world(): pass", {"type": "function"})

        assert len(index.documents) == 1
        assert "doc1" in index.documents

    def test_add_multiple_documents(self) -> None:
        index = BM25Index()
        index.add_documents([
            {"doc_id": "doc1", "content": "def foo(): pass"},
            {"doc_id": "doc2", "content": "def bar(): pass"},
            {"doc_id": "doc3", "content": "class Baz: pass"},
        ])

        assert len(index.documents) == 3

    def test_search_basic(self) -> None:
        index = BM25Index()
        index.add_document("doc1", "def hello_world(): return 'hello'")
        index.add_document("doc2", "def goodbye(): return 'bye'")

        results = index.search("hello")

        assert len(results) >= 1
        assert results[0].doc_id == "doc1"

    def test_search_returns_correct_types(self) -> None:
        index = BM25Index()
        index.add_document("doc1", "def process_data(data): return data")

        results = index.search("process")

        assert len(results) >= 1
        assert isinstance(results[0], BM25Result)
        assert isinstance(results[0].score, float)
        assert isinstance(results[0].content, str)

    def test_remove_document(self) -> None:
        index = BM25Index()
        index.add_document("doc1", "test content")
        index.add_document("doc2", "other content")

        removed = index.remove_document("doc1")

        assert removed is True
        assert "doc1" not in index.documents
        assert len(index.documents) == 1

    def test_remove_nonexistent_document(self) -> None:
        index = BM25Index()

        removed = index.remove_document("nonexistent")

        assert removed is False

    def test_tokenize_code(self) -> None:
        index = BM25Index()
        tokens = index.tokenize("def helloWorld(): pass")

        assert len(tokens) > 0
        assert any("hello" in t.lower() for t in tokens)

    def test_tokenize_filters_stopwords(self) -> None:
        index = BM25Index()
        tokens = index.tokenize("def foo(): return the value")

        assert "the" not in tokens

    def test_get_stats(self) -> None:
        index = BM25Index()
        index.add_document("doc1", "test content here")
        index.add_document("doc2", "more test content")

        stats = index.get_stats()

        assert stats["total_documents"] == 2
        assert stats["vocabulary_size"] > 0

    def test_clear(self) -> None:
        index = BM25Index()
        index.add_document("doc1", "test")
        index.add_document("doc2", "test")

        index.clear()

        assert len(index.documents) == 0
        assert index._total_docs == 0

    def test_save_and_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "bm25_index.json"

            index = BM25Index()
            index.add_document("doc1", "hello world")
            index.add_document("doc2", "foo bar")
            index.save(path)

            loaded = BM25Index.load(path)

            assert len(loaded.documents) == 2
            assert "doc1" in loaded.documents


class TestVectorStore:
    """Tests for VectorStore."""

    def test_add_document(self) -> None:
        store = VectorStore(dimension=384)
        store.add_document("doc1", "def hello(): pass")

        assert len(store._doc_ids) == 1

    def test_add_multiple_documents(self) -> None:
        store = VectorStore(dimension=384)
        store.add_documents([
            {"doc_id": "doc1", "content": "def foo(): pass"},
            {"doc_id": "doc2", "content": "def bar(): pass"},
        ])

        assert len(store._doc_ids) == 2

    def test_search(self) -> None:
        store = VectorStore(dimension=384)
        store.add_document("doc1", "def process_data(data): return data")
        store.add_document("doc2", "def calculate_sum(a, b): return a + b")

        results = store.search("process data", top_k=2)

        assert len(results) >= 1
        assert isinstance(results[0], VectorSearchResult)

    def test_remove_document(self) -> None:
        store = VectorStore(dimension=384)
        store.add_document("doc1", "test content")
        store.add_document("doc2", "other content")

        removed = store.remove_document("doc1")

        assert removed is True
        assert "doc1" not in store._doc_ids

    def test_get_stats(self) -> None:
        store = VectorStore(dimension=384)
        store.add_document("doc1", "test")

        stats = store.get_stats()

        assert stats["total_documents"] == 1
        assert stats["dimension"] == 384

    def test_save_and_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "vectors"

            store = VectorStore(dimension=384)
            store.add_document("doc1", "hello world")
            store.save(path)

            loaded = VectorStore.load(path)

            assert len(loaded._doc_ids) == 1


class TestHybridSearchEngine:
    """Tests for HybridSearchEngine."""

    def test_add_document(self) -> None:
        engine = HybridSearchEngine()
        engine.add_document("doc1", "def hello(): pass")

        assert engine._doc_count == 1

    def test_add_multiple_documents(self) -> None:
        engine = HybridSearchEngine()
        engine.add_documents([
            {"doc_id": "doc1", "content": "def foo(): pass"},
            {"doc_id": "doc2", "content": "def bar(): pass"},
        ])

        assert engine._doc_count == 2

    def test_search_weighted_fusion(self) -> None:
        engine = HybridSearchEngine(fusion_method="weighted")
        engine.add_document("doc1", "def process_data(data): return data")
        engine.add_document("doc2", "def calculate_sum(a, b): return a + b")

        results = engine.search("process data", top_k=2)

        assert len(results) >= 1
        assert isinstance(results[0], SearchResult)

    def test_search_rrf_fusion(self) -> None:
        engine = HybridSearchEngine(fusion_method="rrf")
        engine.add_document("doc1", "def process_data(data): return data")
        engine.add_document("doc2", "def calculate_sum(a, b): return a + b")

        results = engine.search("process data", top_k=2)

        assert len(results) >= 1

    def test_search_max_fusion(self) -> None:
        engine = HybridSearchEngine(fusion_method="max")
        engine.add_document("doc1", "def process_data(data): return data")
        engine.add_document("doc2", "def calculate_sum(a, b): return a + b")

        results = engine.search("process data", top_k=2)

        assert len(results) >= 1

    def test_bm25_only_search(self) -> None:
        engine = HybridSearchEngine()
        engine.add_document("doc1", "def hello(): pass")

        results = engine.bm25_only_search("hello")

        assert len(results) >= 1

    def test_vector_only_search(self) -> None:
        engine = HybridSearchEngine()
        engine.add_document("doc1", "def hello(): pass")

        results = engine.vector_only_search("hello")

        assert len(results) >= 1

    def test_remove_document(self) -> None:
        engine = HybridSearchEngine()
        engine.add_document("doc1", "test content")

        removed = engine.remove_document("doc1")

        assert removed is True
        assert engine._doc_count == 0

    def test_get_stats(self) -> None:
        engine = HybridSearchEngine()
        engine.add_document("doc1", "test content")

        stats = engine.get_stats()

        assert stats["document_count"] == 1
        assert "bm25_stats" in stats
        assert "vector_stats" in stats

    def test_clear(self) -> None:
        engine = HybridSearchEngine()
        engine.add_document("doc1", "test")
        engine.add_document("doc2", "test")

        engine.clear()

        assert engine._doc_count == 0

    def test_save_and_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "engine"

            engine = HybridSearchEngine()
            engine.add_document("doc1", "hello world")
            engine.save(path)

            loaded = HybridSearchEngine.load(path)

            assert loaded._doc_count == 1
