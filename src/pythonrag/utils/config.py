"""Configuration management for PythonRAG."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Configuration settings for PythonRAG."""

    model_config = SettingsConfigDict(
        env_prefix="PYTHONRAG_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    neo4j_uri: str = Field(default="bolt://localhost:7687", description="Neo4j connection URI")
    neo4j_user: str = Field(default="neo4j", description="Neo4j username")
    neo4j_password: str = Field(default="", description="Neo4j password")
    neo4j_database: str = Field(default="neo4j", description="Neo4j database name")
    neo4j_max_connection_pool_size: int = Field(default=50, description="Max connection pool size")
    neo4j_connection_timeout: int = Field(default=30, description="Connection timeout in seconds")

    data_dir: Path = Field(default=Path("./data"), description="Data directory")
    cache_dir: Path = Field(default=Path("./cache"), description="Cache directory")

    max_file_size: int = Field(default=10 * 1024 * 1024, description="Max file size in bytes")
    max_workers: int = Field(default=4, description="Max worker processes for parsing")
    batch_size: int = Field(default=1000, description="Batch size for Neo4j operations")

    embedding_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        description="Embedding model for vector search",
    )
    embedding_dimension: int = Field(default=384, description="Embedding vector dimension")

    bm25_k1: float = Field(default=1.5, description="BM25 k1 parameter")
    bm25_b: float = Field(default=0.75, description="BM25 b parameter")

    log_level: str = Field(default="INFO", description="Logging level")
    log_file: Path | None = Field(default=None, description="Log file path")

    mcp_server_name: str = Field(default="pythonrag", description="MCP server name")
    mcp_server_version: str = Field(default="0.1.0", description="MCP server version")

    def get_neo4j_config(self) -> dict[str, Any]:
        """Get Neo4j connection configuration."""
        return {
            "uri": self.neo4j_uri,
            "user": self.neo4j_user,
            "password": self.neo4j_password,
            "database": self.neo4j_database,
            "max_connection_pool_size": self.neo4j_max_connection_pool_size,
            "connection_timeout": self.neo4j_connection_timeout,
        }

    def ensure_directories(self) -> None:
        """Ensure data and cache directories exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def repo_registry_path(self) -> Path:
        """Path to the repository registry database."""
        return self.data_dir / "repos.db"

    @property
    def cache_db_path(self) -> Path:
        """Path to the cache database."""
        return self.cache_dir / "cache.db"


@lru_cache
def get_config() -> Config:
    """Get the configuration singleton.

    Returns:
        Config instance
    """
    return Config()
