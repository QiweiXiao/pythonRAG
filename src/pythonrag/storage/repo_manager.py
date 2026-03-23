"""Repository manager for tracking analyzed repositories."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)


@dataclass
class Repository:
    """Information about an analyzed repository."""

    id: str
    name: str
    path: str
    created_at: str
    updated_at: str
    metadata: dict[str, Any] = field(default_factory=dict)


class RepoManager:
    """Manages the registry of analyzed repositories.

    This class provides persistence for repository metadata,
    allowing PythonRAG to track multiple analyzed codebases.
    """

    REGISTRY_FILE = "repos.json"

    def __init__(self, data_dir: Path | None = None) -> None:
        self._data_dir = data_dir or Path("./data")
        self._data_dir.mkdir(parents=True, exist_ok=True)

        self._repos: dict[str, Repository] = {}
        self._load_registry()

    def _get_registry_path(self) -> Path:
        """Get the path to the registry file."""
        return self._data_dir / self.REGISTRY_FILE

    def _load_registry(self) -> None:
        """Load the repository registry from disk."""
        registry_path = self._get_registry_path()

        if not registry_path.exists():
            logger.info("No existing registry found, starting fresh")
            return

        try:
            data = json.loads(registry_path.read_text(encoding="utf-8"))
            for repo_id, repo_data in data.get("repos", {}).items():
                self._repos[repo_id] = Repository(
                    id=repo_data["id"],
                    name=repo_data["name"],
                    path=repo_data["path"],
                    created_at=repo_data["created_at"],
                    updated_at=repo_data["updated_at"],
                    metadata=repo_data.get("metadata", {}),
                )
            logger.info(f"Loaded {len(self._repos)} repositories from registry")
        except Exception as e:
            logger.error(f"Failed to load registry: {e}")

    def _save_registry(self) -> bool:
        """Save the repository registry to disk."""
        registry_path = self._get_registry_path()

        try:
            data = {
                "version": "1.0",
                "repos": {
                    repo_id: {
                        "id": repo.id,
                        "name": repo.name,
                        "path": repo.path,
                        "created_at": repo.created_at,
                        "updated_at": repo.updated_at,
                        "metadata": repo.metadata,
                    }
                    for repo_id, repo in self._repos.items()
                },
            }
            registry_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            logger.debug(f"Saved registry with {len(self._repos)} repositories")
            return True
        except Exception as e:
            logger.error(f"Failed to save registry: {e}")
            return False

    def register_repo(
        self,
        name: str,
        path: str,
        metadata: dict[str, Any] | None = None,
    ) -> Repository:
        """Register a new repository.

        Args:
            name: Repository name
            path: Path to the repository root
            metadata: Optional metadata

        Returns:
            The created Repository object
        """
        now = datetime.now().isoformat()

        for repo in self._repos.values():
            if repo.path == path:
                repo.updated_at = now
                if metadata:
                    repo.metadata.update(metadata)
                self._save_registry()
                logger.info(f"Updated existing repository: {name}")
                return repo

        repo_id = str(uuid4())
        repo = Repository(
            id=repo_id,
            name=name,
            path=path,
            created_at=now,
            updated_at=now,
            metadata=metadata or {},
        )

        self._repos[repo_id] = repo
        self._save_registry()

        logger.info(f"Registered new repository: {name}")
        return repo

    def unregister_repo(self, repo_id: str) -> bool:
        """Unregister a repository.

        Args:
            repo_id: Repository ID to unregister

        Returns:
            True if the repository was removed
        """
        if repo_id in self._repos:
            del self._repos[repo_id]
            self._save_registry()
            logger.info(f"Unregistered repository: {repo_id}")
            return True
        return False

    def get_repo(self, repo_id: str) -> Repository | None:
        """Get a repository by ID.

        Args:
            repo_id: Repository ID

        Returns:
            Repository if found, None otherwise
        """
        return self._repos.get(repo_id)

    def get_repo_by_name(self, name: str) -> Repository | None:
        """Get a repository by name.

        Args:
            name: Repository name

        Returns:
            Repository if found, None otherwise
        """
        for repo in self._repos.values():
            if repo.name == name:
                return repo
        return None

    def get_repo_by_path(self, path: str) -> Repository | None:
        """Get a repository by path.

        Args:
            path: Repository path

        Returns:
            Repository if found, None otherwise
        """
        for repo in self._repos.values():
            if repo.path == path:
                return repo
        return None

    def list_repos(self) -> list[dict[str, Any]]:
        """List all registered repositories.

        Returns:
            List of repository information dictionaries
        """
        return [
            {
                "id": repo.id,
                "name": repo.name,
                "path": repo.path,
                "created_at": repo.created_at,
                "updated_at": repo.updated_at,
                **repo.metadata,
            }
            for repo in self._repos.values()
        ]

    def update_metadata(
        self,
        repo_id: str,
        metadata: dict[str, Any],
    ) -> bool:
        """Update metadata for a repository.

        Args:
            repo_id: Repository ID
            metadata: Metadata to update

        Returns:
            True if updated successfully
        """
        repo = self._repos.get(repo_id)
        if repo is None:
            return False

        repo.metadata.update(metadata)
        repo.updated_at = datetime.now().isoformat()
        self._save_registry()
        return True

    def get_stats(self) -> dict[str, Any]:
        """Get statistics about registered repositories.

        Returns:
            Dictionary with statistics
        """
        total_files = sum(
            repo.metadata.get("file_count", 0)
            for repo in self._repos.values()
        )
        total_functions = sum(
            repo.metadata.get("function_count", 0)
            for repo in self._repos.values()
        )
        total_classes = sum(
            repo.metadata.get("class_count", 0)
            for repo in self._repos.values()
        )

        return {
            "total_repos": len(self._repos),
            "total_files": total_files,
            "total_functions": total_functions,
            "total_classes": total_classes,
        }

    def clear(self) -> None:
        """Clear all registered repositories."""
        self._repos.clear()
        self._save_registry()
        logger.info("Cleared all repositories from registry")
