"""Incremental update manager for efficient code analysis updates."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from pythonrag.core.analysis.pipeline import AnalysisPipeline, PipelineResult
from pythonrag.core.parser.ast_parser import ASTParser
from pythonrag.storage.neo4j_client import Neo4jClient
from pythonrag.utils.file_walker import FileWalker, FileInfo

logger = logging.getLogger(__name__)


@dataclass
class FileChange:
    """Represents a file change."""

    path: Path
    change_type: str  # "added", "modified", "deleted"
    old_hash: str | None = None
    new_hash: str | None = None


@dataclass
class IncrementalUpdateResult:
    """Result of an incremental update."""

    added_files: int = 0
    modified_files: int = 0
    deleted_files: int = 0
    total_changes: int = 0
    duration_seconds: float = 0.0
    errors: list[str] = field(default_factory=list)


class IncrementalUpdater:
    """Manages incremental updates to the knowledge graph.

    This class tracks file changes and performs efficient incremental
    updates to avoid re-analyzing unchanged files.
    """

    STATE_FILE = "analysis_state.json"

    def __init__(
        self,
        neo4j_client: Neo4jClient,
        state_dir: Path | None = None,
    ) -> None:
        self._client = neo4j_client
        self._state_dir = state_dir or Path("./data")
        self._state_dir.mkdir(parents=True, exist_ok=True)

        self._file_walker = FileWalker()
        self._parser = ASTParser()
        self._pipeline: AnalysisPipeline | None = None

        self._file_hashes: dict[str, str] = {}
        self._file_metadata: dict[str, dict[str, Any]] = {}

        self._change_callbacks: list[Callable[[FileChange], None]] = []

    def load_state(self, repo_id: str) -> bool:
        """Load the analysis state for a repository.

        Args:
            repo_id: Repository identifier

        Returns:
            True if state was loaded successfully
        """
        state_file = self._state_dir / f"{repo_id}_{self.STATE_FILE}"

        if not state_file.exists():
            logger.info(f"No state file found for repo {repo_id}")
            return False

        try:
            data = json.loads(state_file.read_text(encoding="utf-8"))
            self._file_hashes = data.get("file_hashes", {})
            self._file_metadata = data.get("file_metadata", {})
            logger.info(f"Loaded state for {len(self._file_hashes)} files")
            return True
        except Exception as e:
            logger.error(f"Failed to load state: {e}")
            return False

    def save_state(self, repo_id: str) -> bool:
        """Save the current analysis state.

        Args:
            repo_id: Repository identifier

        Returns:
            True if state was saved successfully
        """
        state_file = self._state_dir / f"{repo_id}_{self.STATE_FILE}"

        try:
            data = {
                "file_hashes": self._file_hashes,
                "file_metadata": self._file_metadata,
                "last_updated": datetime.now().isoformat(),
            }
            state_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
            logger.info(f"Saved state for {len(self._file_hashes)} files")
            return True
        except Exception as e:
            logger.error(f"Failed to save state: {e}")
            return False

    def detect_changes(
        self,
        root_path: Path,
    ) -> list[FileChange]:
        """Detect file changes since last analysis.

        Args:
            root_path: Root directory to scan

        Returns:
            List of detected file changes
        """
        changes: list[FileChange] = []

        current_files: dict[str, FileInfo] = {}
        for file_info in self._file_walker.iter_files(root_path):
            if file_info.is_python:
                current_files[file_info.relative_path] = file_info

        for rel_path, file_info in current_files.items():
                old_hash = self._file_hashes.get(rel_path)

                if old_hash is None:
                    changes.append(FileChange(
                        path=file_info.path,
                        change_type="added",
                        new_hash=file_info.hash,
                    ))
                elif old_hash != file_info.hash:
                    changes.append(FileChange(
                        path=file_info.path,
                        change_type="modified",
                        old_hash=old_hash,
                        new_hash=file_info.hash,
                    ))

        for rel_path in self._file_hashes:
            if rel_path not in current_files:
                deleted_path = root_path / rel_path
                changes.append(FileChange(
                    path=deleted_path,
                    change_type="deleted",
                    old_hash=self._file_hashes[rel_path],
                ))

        logger.info(f"Detected {len(changes)} file changes")
        return changes

    def apply_changes(
        self,
        changes: list[FileChange],
        root_path: Path,
        repo_id: str,
    ) -> IncrementalUpdateResult:
        """Apply detected changes to the knowledge graph.

        Args:
            changes: List of file changes to apply
            root_path: Root directory path
            repo_id: Repository identifier

        Returns:
            IncrementalUpdateResult with update statistics
        """
        start_time = datetime.now()
        result = IncrementalUpdateResult()

        for change in changes:
            for callback in self._change_callbacks:
                try:
                    callback(change)
                except Exception as e:
                    logger.warning(f"Change callback failed: {e}")

            try:
                if change.change_type == "deleted":
                    self._handle_deletion(change, repo_id)
                    result.deleted_files += 1
                elif change.change_type == "added":
                    self._handle_addition(change, root_path, repo_id)
                    result.added_files += 1
                elif change.change_type == "modified":
                    self._handle_modification(change, root_path, repo_id)
                    result.modified_files += 1
            except Exception as e:
                error_msg = f"Failed to process {change.path}: {e}"
                logger.error(error_msg)
                result.errors.append(error_msg)

        self.save_state(repo_id)

        result.total_changes = (
            result.added_files +
            result.modified_files +
            result.deleted_files
        )
        result.duration_seconds = (datetime.now() - start_time).total_seconds()

        return result

    def _handle_deletion(self, change: FileChange, repo_id: str) -> None:
        """Handle a deleted file."""
        rel_path = str(change.path)

        query = """
        MATCH (f:File {path: $path})
        OPTIONAL MATCH (f)-[:DEFINES]->(d)
        OPTIONAL MATCH (f)-[:IMPORTS]->(i)
        DETACH DELETE f, d, i
        """
        self._client.run_query(query, {"path": rel_path})

        if rel_path in self._file_hashes:
            del self._file_hashes[rel_path]
        if rel_path in self._file_metadata:
            del self._file_metadata[rel_path]

        logger.debug(f"Deleted file: {rel_path}")

    def _handle_addition(
        self,
        change: FileChange,
        root_path: Path,
        repo_id: str,
    ) -> None:
        """Handle an added file."""
        rel_path = str(change.path.relative_to(root_path))

        parse_result = self._parser.parse_file(change.path)

        if parse_result.syntax_errors:
            logger.warning(f"Syntax errors in {change.path}")
            return

        self._create_file_node(change.path, rel_path, repo_id, parse_result)

        self._file_hashes[rel_path] = change.new_hash or ""
        self._file_metadata[rel_path] = {
            "added_at": datetime.now().isoformat(),
            "classes": len(parse_result.classes),
            "functions": len(parse_result.functions),
        }

        logger.debug(f"Added file: {rel_path}")

    def _handle_modification(
        self,
        change: FileChange,
        root_path: Path,
        repo_id: str,
    ) -> None:
        """Handle a modified file."""
        rel_path = str(change.path.relative_to(root_path))

        self._handle_deletion(
            FileChange(path=change.path, change_type="deleted"),
            repo_id,
        )

        self._handle_addition(change, root_path, repo_id)

        logger.debug(f"Modified file: {rel_path}")

    def _create_file_node(
        self,
        file_path: Path,
        rel_path: str,
        repo_id: str,
        parse_result: Any,
    ) -> None:
        """Create a file node and its definitions in the graph."""
        from pythonrag.core.graph.schema import NodeType, RelationType

        file_id = self._client.create_node(
            NodeType.FILE,
            {
                "path": rel_path,
                "name": file_path.name,
                "hash": parse_result.file_hash if hasattr(parse_result, 'file_hash') else "",
            },
        )

        self._client.create_relation(
            RelationType.CONTAINS,
            repo_id,
            file_id,
        )

        for cls in parse_result.classes:
                class_id = self._client.create_node(
                    NodeType.CLASS,
                    {
                        "name": cls.name,
                        "qualified_name": cls.qualified_name,
                        "line_start": cls.line_start,
                        "line_end": cls.line_end,
                        "docstring": cls.docstring,
                    },
                )
                self._client.create_relation(
                    RelationType.DEFINES,
                    file_id,
                    class_id,
                )

        for func in parse_result.functions:
                func_id = self._client.create_node(
                    NodeType.FUNCTION,
                    {
                        "name": func.name,
                        "qualified_name": func.qualified_name,
                        "line_start": func.line_start,
                        "line_end": func.line_end,
                        "docstring": func.docstring,
                    },
                )
                self._client.create_relation(
                    RelationType.DEFINES,
                    file_id,
                    func_id,
                )

    def register_change_callback(
        self,
        callback: Callable[[FileChange], None],
    ) -> None:
        """Register a callback to be called on file changes.

        Args:
            callback: Function to call on each file change
        """
        self._change_callbacks.append(callback)

    def unregister_change_callback(
        self,
        callback: Callable[[FileChange], None],
    ) -> bool:
        """Unregister a change callback.

        Args:
            callback: Callback to remove

        Returns:
            True if callback was found and removed
        """
        try:
            self._change_callbacks.remove(callback)
            return True
        except ValueError:
            return False

    def get_file_status(self, rel_path: str) -> dict[str, Any]:
        """Get the status of a file.

        Args:
            rel_path: Relative path to the file

        Returns:
            Dictionary with file status information
        """
        return {
            "tracked": rel_path in self._file_hashes,
            "hash": self._file_hashes.get(rel_path),
            "metadata": self._file_metadata.get(rel_path),
        }

    def get_tracked_files(self) -> list[str]:
        """Get list of all tracked files.

        Returns:
            List of tracked file paths
        """
        return list(self._file_hashes.keys())

    def clear_state(self, repo_id: str) -> None:
        """Clear the analysis state for a repository.

        Args:
            repo_id: Repository identifier
        """
        self._file_hashes.clear()
        self._file_metadata.clear()

        state_file = self._state_dir / f"{repo_id}_{self.STATE_FILE}"
        if state_file.exists():
            state_file.unlink()

        logger.info(f"Cleared state for repo {repo_id}")

    def compute_file_hash(self, file_path: Path) -> str:
        """Compute a hash for a file.

        Args:
            file_path: Path to the file

        Returns:
            MD5 hash of the file content
        """
        content = file_path.read_bytes()
        return hashlib.md5(content).hexdigest()

    def get_statistics(self) -> dict[str, Any]:
        """Get statistics about the tracked state.

        Returns:
            Dictionary with statistics
        """
        return {
            "tracked_files": len(self._file_hashes),
            "total_metadata_entries": len(self._file_metadata),
        }
