"""File walker for scanning Python source files."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

DEFAULT_IGNORE_PATTERNS = [
    "__pycache__",
    ".git",
    ".hg",
    ".svn",
    ".tox",
    ".nox",
    ".venv",
    "venv",
    "env",
    ".env",
    "node_modules",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "*.egg-info",
    "dist",
    "build",
    "*.pyc",
    "*.pyo",
    "*.pyd",
    ".DS_Store",
    "Thumbs.db",
]


@dataclass
class FileInfo:
    """Information about a discovered file."""

    path: Path
    relative_path: str
    size: int
    hash: str
    extension: str
    is_python: bool = True

    @property
    def module_name(self) -> str:
        """Get the module name from the file path."""
        parts = list(self.path.parts)
        if parts and parts[-1] == "__init__.py":
            parts = parts[:-1]
        elif parts:
            parts[-1] = self.path.stem
        return ".".join(parts) if parts else ""

    def read_content(self) -> str:
        """Read the file content."""
        return self.path.read_text(encoding="utf-8", errors="ignore")


@dataclass
class ScanResult:
    """Result of scanning a directory."""

    root_path: Path
    files: list[FileInfo] = field(default_factory=list)
    total_files: int = 0
    total_size: int = 0
    python_files: int = 0
    errors: list[str] = field(default_factory=list)


class FileWalker:
    """File walker for scanning Python source files.

    Supports ignore patterns and filtering.
    """

    def __init__(
        self,
        ignore_patterns: list[str] | None = None,
        include_patterns: list[str] | None = None,
        max_file_size: int = 10 * 1024 * 1024,
    ) -> None:
        """Initialize the file walker.

        Args:
            ignore_patterns: Patterns to ignore (glob patterns)
            include_patterns: Patterns to include (glob patterns)
            max_file_size: Maximum file size in bytes
        """
        self.ignore_patterns = ignore_patterns or DEFAULT_IGNORE_PATTERNS.copy()
        self.include_patterns = include_patterns or ["*.py"]
        self.max_file_size = max_file_size

        self._ignore_regex = self._compile_patterns(self.ignore_patterns)
        self._include_regex = self._compile_patterns(self.include_patterns)

    def _compile_patterns(self, patterns: list[str]) -> re.Pattern:
        """Compile glob patterns to regex."""
        regex_parts = []
        for pattern in patterns:
            regex = self._glob_to_regex(pattern)
            regex_parts.append(regex)
        return re.compile("|".join(regex_parts))

    def _glob_to_regex(self, pattern: str) -> str:
        """Convert a glob pattern to regex."""
        result = ""
        i = 0
        while i < len(pattern):
            c = pattern[i]
            if c == "*":
                if i + 1 < len(pattern) and pattern[i + 1] == "*":
                    result += ".*"
                    i += 2
                else:
                    result += "[^/\\\\]*"
                    i += 1
            elif c == "?":
                result += "[^/\\\\]"
                i += 1
            elif c in ".^$+{}[]|()":
                result += "\\" + c
                i += 1
            else:
                result += c
                i += 1
        return result

    def _should_ignore(self, path: Path, root: Path) -> bool:
        """Check if a path should be ignored."""
        try:
            relative = path.relative_to(root)
            relative_str = str(relative).replace("\\", "/")
        except ValueError:
            return False

        if self._ignore_regex.search(relative_str):
            return True

        for part in path.parts:
            if self._ignore_regex.search(part):
                return True

        return False

    def _should_include(self, path: Path) -> bool:
        """Check if a path should be included."""
        name = path.name
        return bool(self._include_regex.search(name))

    def _compute_hash(self, content: bytes) -> str:
        """Compute MD5 hash of content."""
        return hashlib.md5(content).hexdigest()

    def scan_directory(
        self,
        root_path: Path,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> ScanResult:
        """Scan a directory for Python files.

        Args:
            root_path: Root directory to scan
            progress_callback: Optional callback for progress updates

        Returns:
            ScanResult with discovered files
        """
        root_path = root_path.resolve()
        result = ScanResult(root_path=root_path)

        if not root_path.exists():
            result.errors.append(f"Path does not exist: {root_path}")
            return result

        if not root_path.is_dir():
            result.errors.append(f"Path is not a directory: {root_path}")
            return result

        all_files = list(root_path.rglob("*"))
        total = len(all_files)
        processed = 0

        for path in all_files:
            processed += 1
            if progress_callback:
                progress_callback(processed, total)

            try:
                if not path.is_file():
                    continue
            except OSError as e:
                result.errors.append(f"Cannot access file: {path} ({e})")
                continue

            if self._should_ignore(path, root_path):
                continue

            if not self._should_include(path):
                continue

            try:
                stat = path.stat()
                if stat.st_size > self.max_file_size:
                    result.errors.append(f"File too large: {path}")
                    continue

                content = path.read_bytes()
                file_hash = self._compute_hash(content)

                try:
                    relative_path = str(path.relative_to(root_path))
                except ValueError:
                    relative_path = str(path)

                file_info = FileInfo(
                    path=path,
                    relative_path=relative_path,
                    size=stat.st_size,
                    hash=file_hash,
                    extension=path.suffix,
                    is_python=path.suffix == ".py",
                )

                result.files.append(file_info)
                result.total_size += stat.st_size

                if file_info.is_python:
                    result.python_files += 1

            except PermissionError:
                result.errors.append(f"Permission denied: {path}")
            except Exception as e:
                result.errors.append(f"Error reading {path}: {e}")

        result.total_files = len(result.files)
        return result

    def iter_files(
        self,
        root_path: Path,
    ) -> Iterator[FileInfo]:
        """Iterate over Python files in a directory.

        Args:
            root_path: Root directory to scan

        Yields:
            FileInfo for each discovered file
        """
        root_path = root_path.resolve()

        if not root_path.exists() or not root_path.is_dir():
            return

        for path in root_path.rglob("*"):
            try:
                if not path.is_file():
                    continue
            except OSError:
                continue

            if self._should_ignore(path, root_path):
                continue

            if not self._should_include(path):
                continue

            try:
                stat = path.stat()
                if stat.st_size > self.max_file_size:
                    continue

                content = path.read_bytes()
                file_hash = self._compute_hash(content)

                try:
                    relative_path = str(path.relative_to(root_path))
                except ValueError:
                    relative_path = str(path)

                yield FileInfo(
                    path=path,
                    relative_path=relative_path,
                    size=stat.st_size,
                    hash=file_hash,
                    extension=path.suffix,
                    is_python=path.suffix == ".py",
                )

            except (PermissionError, OSError):
                continue

    def find_python_files(self, root_path: Path) -> list[Path]:
        """Find all Python files in a directory.

        Args:
            root_path: Root directory to scan

        Returns:
            List of Python file paths
        """
        return [
            f.path for f in self.iter_files(root_path) if f.is_python
        ]

    def get_changed_files(
        self,
        root_path: Path,
        known_hashes: dict[str, str],
    ) -> tuple[list[FileInfo], list[str]]:
        """Find files that have changed based on hashes.

        Args:
            root_path: Root directory to scan
            known_hashes: Dictionary of relative paths to known hashes

        Returns:
            Tuple of (changed files, deleted paths)
        """
        changed: list[FileInfo] = []
        current_paths: set[str] = set()

        for file_info in self.iter_files(root_path):
            current_paths.add(file_info.relative_path)

            old_hash = known_hashes.get(file_info.relative_path)
            if old_hash is None or old_hash != file_info.hash:
                changed.append(file_info)

        deleted = [
            path for path in known_hashes
            if path not in current_paths
        ]

        return changed, deleted
