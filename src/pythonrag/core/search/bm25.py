"""BM25 index for keyword-based code search."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class BM25Result:
    """A search result from BM25."""

    doc_id: str
    score: float
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Document:
    """A document in the index."""

    doc_id: str
    content: str
    tokens: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    token_freqs: dict[str, int] = field(default_factory=dict)


class BM25Index:
    """BM25 index for keyword-based search.

    BM25 (Best Matching 25) is a probabilistic ranking function
    that estimates the relevance of documents to a search query.
    """

    CODE_TOKEN_PATTERN = re.compile(
        r"""
        [A-Z][a-z]+[A-Z][a-z]+  |
        [a-z]+_[a-z_]+          |
        [a-z]+                  |
        [A-Z]+                  |
        \d+                     |
        [+\-*/=<>!&|]+          |
        [()\[\]{}.,;:]
        """,
        re.VERBOSE
    )

    PYTHON_KEYWORDS = frozenset({
        "False", "None", "True", "and", "as", "assert", "async", "await",
        "break", "class", "continue", "def", "del", "elif", "else", "except",
        "finally", "for", "from", "global", "if", "import", "in", "is",
        "lambda", "nonlocal", "not", "or", "pass", "raise", "return", "try",
        "while", "with", "yield",
    })

    STOP_WORDS = frozenset({
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "could",
        "should", "may", "might", "must", "shall", "can", "need", "dare",
        "ought", "used", "to", "of", "in", "for", "on", "with", "at", "by",
        "from", "up", "about", "into", "over", "after", "beneath", "under",
        "above", "it", "its", "this", "that", "these", "those",
    })

    def __init__(
        self,
        k1: float = 1.5,
        b: float = 0.75,
        lowercase: bool = True,
    ) -> None:
        self.k1 = k1
        self.b = b
        self.lowercase = lowercase

        self.documents: dict[str, Document] = {}
        self.doc_freqs: dict[str, int] = {}
        self.avgdl: float = 0.0

        self._total_docs: int = 0
        self._total_tokens: int = 0

    def tokenize(self, text: str) -> list[str]:
        """Tokenize text into tokens for indexing."""
        tokens = []

        matches = self.CODE_TOKEN_PATTERN.findall(text)
        for match in matches:
            if self.lowercase:
                match = match.lower()

            if match in self.PYTHON_KEYWORDS:
                continue
            if match in self.STOP_WORDS:
                continue
            if len(match) < 2:
                continue

            tokens.append(match)

        for part in re.split(r"[_\s]+", text):
            if not part:
                continue
            for i in range(len(part) - 1):
                bigram = part[i:i+2].lower() if self.lowercase else part[i:i+2]
                if bigram.isalnum():
                    tokens.append(f"#{bigram}")

        return tokens

    def add_document(
        self,
        doc_id: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Add a document to the index."""
        tokens = self.tokenize(content)
        token_freqs: dict[str, int] = {}

        for token in tokens:
            token_freqs[token] = token_freqs.get(token, 0) + 1

        doc = Document(
            doc_id=doc_id,
            content=content,
            tokens=tokens,
            metadata=metadata or {},
            token_freqs=token_freqs,
        )

        self.documents[doc_id] = doc
        self._total_docs += 1
        self._total_tokens += len(tokens)

        for token in token_freqs:
            self.doc_freqs[token] = self.doc_freqs.get(token, 0) + 1

        self._update_avgdl()

    def add_documents(
        self,
        documents: list[dict[str, Any]],
    ) -> None:
        """Add multiple documents to the index."""
        for doc in documents:
            self.add_document(
                doc_id=doc["doc_id"],
                content=doc["content"],
                metadata=doc.get("metadata"),
            )

    def remove_document(self, doc_id: str) -> bool:
        """Remove a document from the index."""
        if doc_id not in self.documents:
            return False

        doc = self.documents[doc_id]
        self._total_docs -= 1
        self._total_tokens -= len(doc.tokens)

        for token in doc.token_freqs:
            if token in self.doc_freqs:
                self.doc_freqs[token] -= 1
                if self.doc_freqs[token] == 0:
                    del self.doc_freqs[token]

        del self.documents[doc_id]
        self._update_avgdl()

        return True

    def _update_avgdl(self) -> None:
        """Update average document length."""
        if self._total_docs > 0:
            self.avgdl = self._total_tokens / self._total_docs
        else:
            self.avgdl = 0.0

    def _idf(self, term: str) -> float:
        """Calculate IDF (Inverse Document Frequency) for a term."""
        df = self.doc_freqs.get(term, 0)
        if df == 0:
            return 0.0

        return math.log((self._total_docs - df + 0.5) / (df + 0.5) + 1)

    def _score_document(self, doc: Document, query_tokens: list[str]) -> float:
        """Calculate BM25 score for a document given query tokens."""
        score = 0.0
        doc_len = len(doc.tokens)

        for term in query_tokens:
            if term not in doc.token_freqs:
                continue

            tf = doc.token_freqs[term]
            idf = self._idf(term)

            numerator = tf * (self.k1 + 1)
            denominator = tf + self.k1 * (1 - self.b + self.b * doc_len / self.avgdl) if self.avgdl > 0 else tf + self.k1

            score += idf * numerator / denominator

        return score

    def search(self, query: str, top_k: int = 10) -> list[BM25Result]:
        """Search for documents matching the query."""
        query_tokens = self.tokenize(query)

        if not query_tokens:
            return []

        scores: list[tuple[str, float]] = []

        for doc_id, doc in self.documents.items():
            score = self._score_document(doc, query_tokens)
            if score > 0:
                scores.append((doc_id, score))

        scores.sort(key=lambda x: x[1], reverse=True)

        results: list[BM25Result] = []
        for doc_id, score in scores[:top_k]:
            doc = self.documents[doc_id]
            results.append(BM25Result(
                doc_id=doc_id,
                score=score,
                content=doc.content,
                metadata=doc.metadata,
            ))

        return results

    def get_document(self, doc_id: str) -> Document | None:
        """Get a document by ID."""
        return self.documents.get(doc_id)

    def get_stats(self) -> dict[str, Any]:
        """Get index statistics."""
        return {
            "total_documents": self._total_docs,
            "total_tokens": self._total_tokens,
            "vocabulary_size": len(self.doc_freqs),
            "average_document_length": self.avgdl,
            "k1": self.k1,
            "b": self.b,
        }

    def clear(self) -> None:
        """Clear all documents from the index."""
        self.documents.clear()
        self.doc_freqs.clear()
        self.avgdl = 0.0
        self._total_docs = 0
        self._total_tokens = 0

    def save(self, path: Path) -> None:
        """Save the index to a file."""
        data = {
            "k1": self.k1,
            "b": self.b,
            "lowercase": self.lowercase,
            "documents": {
                doc_id: {
                    "doc_id": doc.doc_id,
                    "content": doc.content,
                    "tokens": doc.tokens,
                    "metadata": doc.metadata,
                    "token_freqs": doc.token_freqs,
                }
                for doc_id, doc in self.documents.items()
            },
            "doc_freqs": self.doc_freqs,
            "avgdl": self.avgdl,
            "_total_docs": self._total_docs,
            "_total_tokens": self._total_tokens,
        }

        path.write_text(json.dumps(data), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "BM25Index":
        """Load an index from a file."""
        data = json.loads(path.read_text(encoding="utf-8"))

        index = cls(
            k1=data["k1"],
            b=data["b"],
            lowercase=data["lowercase"],
        )

        for doc_id, doc_data in data["documents"].items():
            doc = Document(
                doc_id=doc_data["doc_id"],
                content=doc_data["content"],
                tokens=doc_data["tokens"],
                metadata=doc_data["metadata"],
                token_freqs=doc_data["token_freqs"],
            )
            index.documents[doc_id] = doc

        index.doc_freqs = data["doc_freqs"]
        index.avgdl = data["avgdl"]
        index._total_docs = data["_total_docs"]
        index._total_tokens = data["_total_tokens"]

        return index
