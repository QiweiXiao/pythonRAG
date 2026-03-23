"""Tests for file walker."""

from pathlib import Path
import tempfile

import pytest

from pythonrag.utils.file_walker import (
    FileWalker,
    FileInfo,
    ScanResult,
    DEFAULT_IGNORE_PATTERNS,
)


class TestFileWalker:
    """Tests for FileWalker."""

    def test_scan_empty_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            walker = FileWalker()
            result = walker.scan_directory(Path(tmpdir))

            assert result.total_files == 0
            assert result.python_files == 0

    def test_scan_python_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            (root / "main.py").write_text("print('hello')")
            (root / "utils.py").write_text("def util(): pass")

            walker = FileWalker()
            result = walker.scan_directory(root)

            assert result.total_files == 2
            assert result.python_files == 2

    def test_scan_ignores_pycache(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            (root / "main.py").write_text("print('hello')")
            (root / "__pycache__").mkdir()
            (root / "__pycache__" / "main.pyc").write_text("binary")

            walker = FileWalker()
            result = walker.scan_directory(root)

            assert result.total_files == 1
            assert result.python_files == 1

    def test_scan_ignores_git(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            (root / "main.py").write_text("print('hello')")
            (root / ".git").mkdir()
            (root / ".git" / "config").write_text("[core]")

            walker = FileWalker()
            result = walker.scan_directory(root)

            assert result.total_files == 1

    def test_scan_ignores_venv(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            (root / "main.py").write_text("print('hello')")
            (root / "venv").mkdir()
            (root / "venv" / "lib").mkdir()
            (root / "venv" / "lib" / "site.py").write_text("# site")

            walker = FileWalker()
            result = walker.scan_directory(root)

            assert result.total_files == 1

    def test_scan_nested_directories(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            (root / "main.py").write_text("print('hello')")
            (root / "src").mkdir()
            (root / "src" / "module.py").write_text("def func(): pass")
            (root / "src" / "sub").mkdir()
            (root / "src" / "sub" / "deep.py").write_text("# deep")

            walker = FileWalker()
            result = walker.scan_directory(root)

            assert result.total_files == 3
            assert result.python_files == 3

    def test_scan_non_python_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            (root / "main.py").write_text("print('hello')")
            (root / "README.md").write_text("# README")
            (root / "config.json").write_text("{}")

            walker = FileWalker()
            result = walker.scan_directory(root)

            assert result.total_files == 1
            assert result.python_files == 1

    def test_file_info_module_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            file_path = root / "src" / "module.py"
            file_path.parent.mkdir(parents=True)
            file_path.write_text("print('hello')")

            walker = FileWalker()
            result = walker.scan_directory(root)

            assert len(result.files) == 1
            file_info = result.files[0]
            assert "module" in file_info.module_name

    def test_file_info_init_module_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            init_path = root / "src" / "package" / "__init__.py"
            init_path.parent.mkdir(parents=True)
            init_path.write_text("")

            walker = FileWalker()
            result = walker.scan_directory(root)

            assert len(result.files) == 1
            file_info = result.files[0]
            assert "package" in file_info.module_name

    def test_iter_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            (root / "a.py").write_text("a")
            (root / "b.py").write_text("b")
            (root / "c.py").write_text("c")

            walker = FileWalker()
            files = list(walker.iter_files(root))

            assert len(files) == 3

    def test_find_python_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            (root / "main.py").write_text("print('hello')")
            (root / "README.md").write_text("# README")

            walker = FileWalker()
            paths = walker.find_python_files(root)

            assert len(paths) == 1
            assert paths[0].name == "main.py"

    def test_get_changed_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            file1 = root / "unchanged.py"
            file2 = root / "changed.py"
            file3 = root / "new.py"

            file1.write_text("unchanged")
            file2.write_text("old content")

            walker = FileWalker()
            result = walker.scan_directory(root)

            known_hashes = {}
            for f in result.files:
                if f.path == file1:
                    known_hashes[f.relative_path] = f.hash

            file2.write_text("new content")
            file3.write_text("new file")

            changed, deleted = walker.get_changed_files(root, known_hashes)

            changed_names = [f.path.name for f in changed]
            assert "changed.py" in changed_names
            assert "new.py" in changed_names
            assert "unchanged.py" not in changed_names

    def test_custom_ignore_patterns(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            (root / "main.py").write_text("print('hello')")
            (root / "test.py").write_text("# test")
            (root / "custom_ignore.py").write_text("# custom")

            walker = FileWalker(ignore_patterns=["test*"])
            result = walker.scan_directory(root)

            names = [f.path.name for f in result.files]
            assert "main.py" in names
            assert "custom_ignore.py" in names
            assert "test.py" not in names

    def test_max_file_size(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            small_file = root / "small.py"
            small_file.write_text("x = 1")

            large_file = root / "large.py"
            large_file.write_text("x" * 1000)

            walker = FileWalker(max_file_size=500)
            result = walker.scan_directory(root)

            assert result.total_files == 1
            assert result.files[0].path.name == "small.py"
