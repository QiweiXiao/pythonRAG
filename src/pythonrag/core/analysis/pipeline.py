"""Analysis pipeline for orchestrating the complete analysis process."""

from __future__ import annotations

import logging
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from pythonrag.core.analysis.call_analyzer import CallAnalyzer, CallAnalysisResult
from pythonrag.core.analysis.graph_builder import GraphBuilder, BuildResult
from pythonrag.core.analysis.heritage_analyzer import HeritageAnalyzer, HeritageAnalysisResult
from pythonrag.core.analysis.import_analyzer import ImportAnalyzer, ImportAnalysisResult
from pythonrag.core.parser.ast_parser import ASTParser, ParseResult
from pythonrag.storage.neo4j_client import Neo4jClient
from pythonrag.utils.config import Config, get_config
from pythonrag.utils.file_walker import FileWalker, FileInfo, ScanResult

logger = logging.getLogger(__name__)


@dataclass
class AnalysisProgress:
    """Progress information for analysis."""

    phase: str
    current: int
    total: int
    message: str = ""


@dataclass
class FileAnalysisResult:
    """Complete analysis result for a single file."""

    file_path: Path
    parse_result: ParseResult | None = None
    call_result: CallAnalysisResult | None = None
    heritage_result: HeritageAnalysisResult | None = None
    import_result: ImportAnalysisResult | None = None
    errors: list[str] = field(default_factory=list)


@dataclass
class PipelineResult:
    """Result of running the complete analysis pipeline."""

    repository_id: str
    repository_name: str
    root_path: Path
    start_time: datetime
    end_time: datetime | None = None
    total_files: int = 0
    total_classes: int = 0
    total_functions: int = 0
    total_variables: int = 0
    total_calls: int = 0
    total_inheritance: int = 0
    total_imports: int = 0
    file_results: list[FileAnalysisResult] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class AnalysisPipeline:
    """Orchestrates the complete analysis pipeline.

    The pipeline consists of the following phases:
    1. Scan - Discover Python files
    2. Parse - Parse AST and extract symbols
    3. Analyze - Analyze relationships (calls, heritage, imports)
    4. Build - Build the knowledge graph in Neo4j
    """

    def __init__(
        self,
        config: Config | None = None,
        neo4j_client: Neo4jClient | None = None,
    ) -> None:
        self._config = config or get_config()
        self._client = neo4j_client
        self._walker = FileWalker()
        self._parser = ASTParser()
        self._call_analyzer = CallAnalyzer()
        self._heritage_analyzer = HeritageAnalyzer()
        self._import_analyzer = ImportAnalyzer()

        self._progress_callback: Callable[[AnalysisProgress], None] | None = None

    def set_progress_callback(
        self,
        callback: Callable[[AnalysisProgress], None] | None,
    ) -> None:
        """Set a callback for progress updates."""
        self._progress_callback = callback

    def _report_progress(self, progress: AnalysisProgress) -> None:
        """Report progress to the callback."""
        if self._progress_callback:
            self._progress_callback(progress)
        logger.info(f"[{progress.phase}] {progress.current}/{progress.total}: {progress.message}")

    def analyze_repository(
        self,
        root_path: Path,
        name: str | None = None,
        build_graph: bool = True,
    ) -> PipelineResult:
        """Run the complete analysis pipeline on a repository.

        Args:
            root_path: Root directory of the repository
            name: Optional repository name
            build_graph: Whether to build the Neo4j graph

        Returns:
            PipelineResult with all analysis results
        """
        start_time = datetime.now()
        repo_name = name or root_path.name

        result = PipelineResult(
            repository_id="",
            repository_name=repo_name,
            root_path=root_path,
            start_time=start_time,
        )

        scan_result = self._phase_scan(root_path)
        result.total_files = scan_result.python_files

        file_results = self._phase_parse_and_analyze(scan_result)
        result.file_results = file_results

        for fr in file_results:
            if fr.parse_result:
                result.total_classes += len(fr.parse_result.classes)
                result.total_functions += len(fr.parse_result.functions)
                result.total_variables += len(fr.parse_result.variables)
            if fr.call_result:
                result.total_calls += len(fr.call_result.calls)
            if fr.heritage_result:
                result.total_inheritance += len(fr.heritage_result.relations)
            if fr.import_result:
                result.total_imports += len(fr.import_result.imports)
            result.errors.extend(fr.errors)

        if build_graph and self._client:
            build_result = self._phase_build(root_path, repo_name)
            result.repository_id = build_result.repository_id
            result.errors.extend(build_result.errors)

        result.end_time = datetime.now()
        return result

    def _phase_scan(self, root_path: Path) -> ScanResult:
        """Phase 1: Scan for Python files."""
        self._report_progress(AnalysisProgress(
            phase="scan",
            current=0,
            total=1,
            message="Scanning for Python files...",
        ))

        result = self._walker.scan_directory(root_path)

        self._report_progress(AnalysisProgress(
            phase="scan",
            current=1,
            total=1,
            message=f"Found {result.python_files} Python files",
        ))

        return result

    def _phase_parse_and_analyze(
        self,
        scan_result: ScanResult,
    ) -> list[FileAnalysisResult]:
        """Phase 2 & 3: Parse and analyze all files."""
        files = [f for f in scan_result.files if f.is_python]
        total = len(files)
        results: list[FileAnalysisResult] = []

        for i, file_info in enumerate(files):
            self._report_progress(AnalysisProgress(
                phase="analyze",
                current=i + 1,
                total=total,
                message=f"Analyzing {file_info.relative_path}",
            ))

            result = self._analyze_file(file_info)
            results.append(result)

        return results

    def _analyze_file(self, file_info: FileInfo) -> FileAnalysisResult:
        """Analyze a single file."""
        result = FileAnalysisResult(file_path=file_info.path)

        try:
            result.parse_result = self._parser.parse_file(file_info.path)

            if result.parse_result.syntax_errors:
                result.errors.extend(result.parse_result.syntax_errors)
                return result

            result.call_result = self._call_analyzer.analyze_parse_result(
                result.parse_result
            )
            result.heritage_result = self._heritage_analyzer.analyze_parse_result(
                result.parse_result
            )
            result.import_result = self._import_analyzer.analyze_parse_result(
                result.parse_result
            )

        except Exception as e:
            result.errors.append(f"Error analyzing {file_info.path}: {e}")

        return result

    def _phase_build(
        self,
        root_path: Path,
        repo_name: str,
    ) -> BuildResult:
        """Phase 4: Build the knowledge graph."""
        self._report_progress(AnalysisProgress(
            phase="build",
            current=0,
            total=1,
            message="Building knowledge graph...",
        ))

        builder = GraphBuilder(self._client)
        result = builder.build_from_directory(root_path, repo_name)

        self._report_progress(AnalysisProgress(
            phase="build",
            current=1,
            total=1,
            message=f"Built graph with {result.total_classes} classes, {result.total_functions} functions",
        ))

        return result

    def analyze_file(self, file_path: Path) -> FileAnalysisResult:
        """Analyze a single file without building the graph.

        Args:
            file_path: Path to the Python file

        Returns:
            FileAnalysisResult with all analysis results
        """
        return self._analyze_file(FileInfo(
            path=file_path,
            relative_path=file_path.name,
            size=0,
            hash="",
            extension=".py",
        ))

    def analyze_incremental(
        self,
        root_path: Path,
        changed_files: list[Path],
        deleted_files: list[str],
    ) -> list[FileAnalysisResult]:
        """Perform incremental analysis on changed files.

        Args:
            root_path: Root directory of the repository
            changed_files: List of changed file paths
            deleted_files: List of deleted file paths (relative)

        Returns:
            List of FileAnalysisResult for changed files
        """
        results: list[FileAnalysisResult] = []

        if self._client:
            for deleted in deleted_files:
                self._delete_file_from_graph(deleted)

        for file_path in changed_files:
            if file_path.suffix == ".py":
                result = self._analyze_file(FileInfo(
                    path=file_path,
                    relative_path=str(file_path.relative_to(root_path)),
                    size=0,
                    hash="",
                    extension=".py",
                ))
                results.append(result)

        return results

    def _delete_file_from_graph(self, relative_path: str) -> None:
        """Delete a file and its definitions from the graph."""
        if not self._client:
            return

        query = """
        MATCH (f:File {path: $path})
        OPTIONAL MATCH (f)-[:DEFINES]->(d)
        OPTIONAL MATCH (f)-[:IMPORTS]->(i)
        DETACH DELETE f, d, i
        """
        self._client.run_query(query, {"path": relative_path})

    def get_analysis_summary(
        self,
        result: PipelineResult,
    ) -> dict[str, Any]:
        """Get a summary of the analysis results.

        Args:
            result: PipelineResult to summarize

        Returns:
            Dictionary with analysis summary
        """
        duration = 0.0
        if result.end_time and result.start_time:
            duration = (result.end_time - result.start_time).total_seconds()

        return {
            "repository": {
                "id": result.repository_id,
                "name": result.repository_name,
                "path": str(result.root_path),
            },
            "statistics": {
                "files": result.total_files,
                "classes": result.total_classes,
                "functions": result.total_functions,
                "variables": result.total_variables,
                "calls": result.total_calls,
                "inheritance": result.total_inheritance,
                "imports": result.total_imports,
            },
            "errors": {
                "count": len(result.errors),
                "messages": result.errors[:10],
            },
            "duration_seconds": duration,
        }

    def export_results(
        self,
        result: PipelineResult,
        output_path: Path,
        format: str = "json",
    ) -> None:
        """Export analysis results to a file.

        Args:
            result: PipelineResult to export
            output_path: Path to write the output
            format: Output format (json, yaml)
        """
        import json

        summary = self.get_analysis_summary(result)

        if format == "json":
            output_path.write_text(
                json.dumps(summary, indent=2, default=str),
                encoding="utf-8",
            )
        else:
            raise ValueError(f"Unsupported format: {format}")
