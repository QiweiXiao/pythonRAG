"""Import relationship analyzer for Python code."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pythonrag.core.parser.ast_parser import ASTParser, ParseResult, ImportInfo


@dataclass
class ImportRelation:
    """Represents an import relationship."""

    source_file: str
    module: str
    alias: str | None
    imported_names: list[str]
    is_from_import: bool
    level: int
    line_number: int
    resolved_path: str | None = None
    is_stdlib: bool = False
    is_third_party: bool = False
    is_local: bool = False
    confidence: float = 1.0


@dataclass
class ImportAnalysisResult:
    """Result of import analysis for a file or module."""

    file_path: Path
    imports: list[ImportRelation] = field(default_factory=list)
    unresolved_imports: list[dict[str, Any]] = field(default_factory=list)
    circular_imports: list[tuple[str, str]] = field(default_factory=list)


PYTHON_STDLIB_MODULES = frozenset({
    "abc", "aifc", "argparse", "array", "ast", "asynchat", "asyncio",
    "asyncore", "atexit", "audioop", "base64", "bdb", "binascii",
    "binhex", "bisect", "builtins", "bz2", "calendar", "cgi", "cgitb",
    "chunk", "cmath", "cmd", "code", "codecs", "codeop", "collections",
    "colorsys", "compileall", "concurrent", "configparser", "contextlib",
    "contextvars", "copy", "copyreg", "cProfile", "crypt", "csv",
    "ctypes", "curses", "dataclasses", "datetime", "dbm", "decimal",
    "difflib", "dis", "distutils", "doctest", "email", "encodings",
    "enum", "errno", "faulthandler", "fcntl", "filecmp", "fileinput",
    "fnmatch", "fractions", "ftplib", "functools", "gc", "getopt",
    "getpass", "gettext", "glob", "graphlib", "grp", "gzip", "hashlib",
    "heapq", "hmac", "html", "http", "imaplib", "imghdr", "imp",
    "importlib", "inspect", "io", "ipaddress", "itertools", "json",
    "keyword", "lib2to3", "linecache", "locale", "logging", "lzma",
    "mailbox", "mailcap", "marshal", "math", "mimetypes", "mmap",
    "modulefinder", "multiprocessing", "netrc", "nis", "nntplib",
    "numbers", "operator", "optparse", "os", "ossaudiodev", "pathlib",
    "pdb", "pickle", "pickletools", "pipes", "pkgutil", "platform",
    "plistlib", "poplib", "posix", "posixpath", "pprint", "profile",
    "pstats", "pty", "pwd", "py_compile", "pyclbr", "pydoc", "queue",
    "quopri", "random", "re", "readline", "reprlib", "resource",
    "rlcompleter", "runpy", "sched", "secrets", "select", "selectors",
    "shelve", "shlex", "shutil", "signal", "site", "smtpd", "smtplib",
    "sndhdr", "socket", "socketserver", "spwd", "sqlite3", "ssl",
    "stat", "statistics", "string", "stringprep", "struct", "subprocess",
    "sunau", "symtable", "sys", "sysconfig", "syslog", "tabnanny",
    "tarfile", "telnetlib", "tempfile", "termios", "test", "textwrap",
    "threading", "time", "timeit", "tkinter", "token", "tokenize",
    "trace", "traceback", "tracemalloc", "tty", "turtle", "turtledemo",
    "types", "typing", "unicodedata", "unittest", "urllib", "uu",
    "uuid", "venv", "warnings", "wave", "weakref", "webbrowser",
    "winreg", "winsound", "wsgiref", "xdrlib", "xml", "xmlrpc",
    "zipapp", "zipfile", "zipimport", "zlib", "_thread",
})


class ImportAnalyzer:
    """Analyzes import relationships in Python code.

    This analyzer handles:
    - Standard imports: import os, import os as system
    - From imports: from os import path
    - Relative imports: from . import module, from ..package import func
    - Circular import detection
    - Import resolution
    """

    def __init__(self, project_root: Path | None = None) -> None:
        self._parser = ASTParser()
        self._project_root = project_root
        self._module_cache: dict[str, Path] = {}
        self._import_graph: dict[str, set[str]] = {}

    def analyze_file(self, file_path: Path) -> ImportAnalysisResult:
        """Analyze import relationships in a file.

        Args:
            file_path: Path to the Python file

        Returns:
            ImportAnalysisResult with all import relationships
        """
        parse_result = self._parser.parse_file(file_path)
        return self.analyze_parse_result(parse_result)

    def analyze_content(self, content: str, module_name: str = "<module>") -> ImportAnalysisResult:
        """Analyze import relationships in code content.

        Args:
            content: Python source code
            module_name: Module name for qualified names

        Returns:
            ImportAnalysisResult with all import relationships
        """
        parse_result = self._parser.parse_content(content, module_name)
        return self.analyze_parse_result(parse_result)

    def analyze_parse_result(self, parse_result: ParseResult) -> ImportAnalysisResult:
        """Analyze import relationships from a parse result.

        Args:
            parse_result: Parsed Python code

        Returns:
            ImportAnalysisResult with all import relationships
        """
        result = ImportAnalysisResult(file_path=parse_result.file_path)

        source_file = str(parse_result.file_path)

        for imp in parse_result.imports:
            import_rel = self._process_import(imp, source_file)
            result.imports.append(import_rel)

            if import_rel.resolved_path is None and not import_rel.is_stdlib:
                result.unresolved_imports.append({
                    "module": imp.module,
                    "names": imp.names,
                    "line": imp.line,
                    "source": source_file,
                })

        return result

    def _process_import(self, imp: ImportInfo, source_file: str) -> ImportRelation:
        """Process an import statement and create a relation."""
        is_stdlib = self._is_stdlib(imp.module)
        is_local = False
        is_third_party = False
        resolved_path = None

        if not is_stdlib:
            if imp.level > 0:
                is_local = True
                resolved_path = self._resolve_relative_import(imp, source_file)
            else:
                resolved_path = self._resolve_absolute_import(imp)
                if resolved_path:
                    is_local = True
                else:
                    is_third_party = True

        confidence = self._calculate_confidence(imp, is_stdlib, is_local)

        return ImportRelation(
            source_file=source_file,
            module=imp.module,
            alias=imp.alias,
            imported_names=imp.names,
            is_from_import=imp.is_from_import,
            level=imp.level,
            line_number=imp.line,
            resolved_path=resolved_path,
            is_stdlib=is_stdlib,
            is_third_party=is_third_party,
            is_local=is_local,
            confidence=confidence,
        )

    def _is_stdlib(self, module: str) -> bool:
        """Check if a module is part of the Python standard library."""
        top_level = module.split(".")[0]
        return top_level in PYTHON_STDLIB_MODULES

    def _resolve_relative_import(
        self,
        imp: ImportInfo,
        source_file: str,
    ) -> str | None:
        """Resolve a relative import to an absolute path."""
        if not self._project_root:
            return None

        source_path = Path(source_file)
        if not source_path.is_absolute():
            source_path = self._project_root / source_path

        current_dir = source_path.parent

        for _ in range(imp.level - 1):
            current_dir = current_dir.parent

        if imp.module:
            module_path = current_dir / imp.module.replace(".", "/")
            if module_path.with_suffix(".py").exists():
                return str(module_path.with_suffix(".py"))
            if module_path.is_dir() and (module_path / "__init__.py").exists():
                return str(module_path / "__init__.py")
        else:
            if current_dir.with_suffix(".py").exists():
                return str(current_dir.with_suffix(".py"))

        return None

    def _resolve_absolute_import(self, imp: ImportInfo) -> str | None:
        """Resolve an absolute import to a file path."""
        if not self._project_root:
            return None

        module_path = imp.module.replace(".", "/")

        py_file = self._project_root / f"{module_path}.py"
        if py_file.exists():
            return str(py_file)

        pkg_init = self._project_root / module_path / "__init__.py"
        if pkg_init.exists():
            return str(pkg_init)

        return None

    def _calculate_confidence(
        self,
        imp: ImportInfo,
        is_stdlib: bool,
        is_local: bool,
    ) -> float:
        """Calculate confidence score for an import resolution."""
        if is_stdlib:
            return 1.0

        if is_local:
            return 0.9

        if imp.level > 0:
            return 0.5

        return 0.7

    def build_import_graph(
        self,
        import_results: list[ImportAnalysisResult],
    ) -> dict[str, set[str]]:
        """Build a graph of import dependencies.

        Args:
            import_results: List of import analysis results

        Returns:
            Dictionary mapping files to their imports
        """
        graph: dict[str, set[str]] = {}

        for result in import_results:
            source = str(result.file_path)
            if source not in graph:
                graph[source] = set()

            for imp in result.imports:
                if imp.resolved_path:
                    graph[source].add(imp.resolved_path)

        return graph

    def detect_circular_imports(
        self,
        import_graph: dict[str, set[str]],
    ) -> list[tuple[str, str]]:
        """Detect circular import dependencies.

        Args:
            import_graph: Import dependency graph

        Returns:
            List of circular import pairs
        """
        circular: list[tuple[str, str]] = []
        visited: set[str] = set()

        def has_path(start: str, end: str, visited_set: set[str]) -> bool:
            """Check if there's a path from start to end."""
            if start == end:
                return True
            if start in visited_set:
                return False
            visited_set.add(start)
            for neighbor in import_graph.get(start, set()):
                if has_path(neighbor, end, visited_set):
                    return True
            return False

        for source, imports in import_graph.items():
            for imp in imports:
                if imp in visited:
                    continue

                # Check if there's a path back to source
                if has_path(imp, source, set()):
                    pair = tuple(sorted([source, imp]))
                    if pair not in [(tuple(sorted([a, b]))) for a, b in circular]:
                        circular.append((source, imp))

            visited.add(source)

        return circular

    def get_import_order(
        self,
        import_graph: dict[str, set[str]],
    ) -> list[str]:
        """Get a topological order for imports.

        Args:
            import_graph: Import dependency graph (source -> imports)

        Returns:
            List of modules in import order (dependencies first)
        """
        in_degree: dict[str, int] = {}
        reverse_graph: dict[str, set[str]] = {node: set() for node in import_graph}

        for node in import_graph:
            in_degree[node] = 0

        for source, imports in import_graph.items():
            for imp in imports:
                if imp in in_degree:
                    in_degree[source] += 1
                    reverse_graph[imp].add(source)

        queue = [node for node, degree in in_degree.items() if degree == 0]
        result: list[str] = []

        while queue:
            node = queue.pop(0)
            result.append(node)

            for dependent in reverse_graph.get(node, set()):
                in_degree[dependent] -= 1
                if in_degree[dependent] == 0:
                    queue.append(dependent)

        return result

    def get_module_dependencies(
        self,
        module: str,
        import_graph: dict[str, set[str]],
    ) -> list[str]:
        """Get all dependencies of a module.

        Args:
            module: The module to get dependencies for
            import_graph: Import dependency graph

        Returns:
            List of all dependent modules
        """
        dependencies: set[str] = set()
        queue = [module]

        while queue:
            current = queue.pop(0)
            if current in dependencies:
                continue
            dependencies.add(current)

            if current in import_graph:
                for imp in import_graph[current]:
                    if imp not in dependencies:
                        queue.append(imp)

        dependencies.discard(module)
        return list(dependencies)
