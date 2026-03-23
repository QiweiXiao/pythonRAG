"""Code quality analyzer for detecting issues in Python code."""

from __future__ import annotations

import ast
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pythonrag.core.quality.rules import (
    Issue,
    Rule,
    Severity,
    DEFAULT_RULES,
)

logger = logging.getLogger(__name__)


@dataclass
class QualityAnalysisResult:
    """Result of quality analysis."""

    file_path: Path
    issues: list[Issue] = field(default_factory=list)
    error_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    hint_count: int = 0
    score: float = 100.0


class QualityAnalyzer:
    """Analyzes Python code for quality issues.

    This analyzer runs a configurable set of quality rules
    against Python source code and reports issues.
    """

    def __init__(
        self,
        rules: list[Rule] | None = None,
        enabled_severities: set[Severity] | None = None,
    ) -> None:
        self.rules = rules or DEFAULT_RULES.copy()
        self.enabled_severities = enabled_severities or {
            Severity.ERROR,
            Severity.WARNING,
            Severity.INFO,
            Severity.HINT,
        }

    def analyze_file(self, file_path: Path) -> QualityAnalysisResult:
        """Analyze a Python file for quality issues.

        Args:
            file_path: Path to the Python file

        Returns:
            QualityAnalysisResult with all detected issues
        """
        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception as e:
            logger.error(f"Failed to read file {file_path}: {e}")
            return QualityAnalysisResult(file_path=file_path)

        return self.analyze_content(content, file_path)

    def analyze_content(
        self,
        content: str,
        file_path: Path | None = None,
    ) -> QualityAnalysisResult:
        """Analyze Python code content for quality issues.

        Args:
            content: Python source code
            file_path: Optional file path for context

        Returns:
            QualityAnalysisResult with all detected issues
        """
        if file_path is None:
            file_path = Path("<string>")

        result = QualityAnalysisResult(file_path=file_path)

        try:
            tree = ast.parse(content)
        except SyntaxError as e:
            logger.warning(f"Syntax error in {file_path}: {e}")
            return result

        for rule in self.rules:
            try:
                issues = rule.check(tree, str(file_path))
                for issue in issues:
                    if issue.severity in self.enabled_severities:
                        result.issues.append(issue)
            except Exception as e:
                logger.warning(f"Rule {rule.rule_id} failed: {e}")

        result.error_count = sum(
            1 for i in result.issues if i.severity == Severity.ERROR
        )
        result.warning_count = sum(
            1 for i in result.issues if i.severity == Severity.WARNING
        )
        result.info_count = sum(
            1 for i in result.issues if i.severity == Severity.INFO
        )
        result.hint_count = sum(
            1 for i in result.issues if i.severity == Severity.HINT
        )

        result.score = self._calculate_score(result)

        return result

    def _calculate_score(self, result: QualityAnalysisResult) -> float:
        """Calculate an overall quality score.

        The score starts at 100 and is reduced based on issues found.
        """
        score = 100.0

        score -= result.error_count * 20
        score -= result.warning_count * 5
        score -= result.info_count * 1
        score -= result.hint_count * 0.5

        return max(0.0, score)

    def analyze_directory(
        self,
        root_path: Path,
        recursive: bool = True,
    ) -> list[QualityAnalysisResult]:
        """Analyze all Python files in a directory.

        Args:
            root_path: Root directory to analyze
            recursive: Whether to search recursively

        Returns:
            List of QualityAnalysisResult for each file
        """
        results: list[QualityAnalysisResult] = []

        pattern = "**/*.py" if recursive else "*.py"
        for py_file in root_path.glob(pattern):
            if self._should_skip(py_file):
                continue

            result = self.analyze_file(py_file)
            results.append(result)

        return results

    def _should_skip(self, path: Path) -> bool:
        """Check if a path should be skipped."""
        skip_parts = {
            "__pycache__",
            ".git",
            ".venv",
            "venv",
            "node_modules",
            ".mypy_cache",
            ".pytest_cache",
            ".ruff_cache",
        }

        for part in path.parts:
            if part in skip_parts:
                return True

        return False

    def get_summary(
        self,
        results: list[QualityAnalysisResult],
    ) -> dict[str, Any]:
        """Get a summary of quality analysis results.

        Args:
            results: List of analysis results

        Returns:
            Dictionary with summary statistics
        """
        total_issues = sum(len(r.issues) for r in results)

        return {
            "total_files": len(results),
            "total_issues": total_issues,
            "errors": sum(r.error_count for r in results),
            "warnings": sum(r.warning_count for r in results),
            "infos": sum(r.info_count for r in results),
            "hints": sum(r.hint_count for r in results),
            "average_score": sum(r.score for r in results) / len(results) if results else 100.0,
        }

    def get_issues_by_type(
        self,
        results: list[QualityAnalysisResult],
    ) -> dict[str, list[Issue]]:
        """Group issues by type.

        Args:
            results: List of analysis results

        Returns:
            Dictionary mapping issue types to issues
        """
        by_type: dict[str, list[Issue]] = {}

        for result in results:
            for issue in result.issues:
                type_name = issue.issue_type.value
                if type_name not in by_type:
                    by_type[type_name] = []
                by_type[type_name].append(issue)

        return by_type

    def get_issues_by_severity(
        self,
        results: list[QualityAnalysisResult],
    ) -> dict[Severity, list[Issue]]:
        """Group issues by severity.

        Args:
            results: List of analysis results

        Returns:
            Dictionary mapping severities to issues
        """
        by_severity: dict[Severity, list[Issue]] = {s: [] for s in Severity}

        for result in results:
            for issue in result.issues:
                by_severity[issue.severity].append(issue)

        return by_severity

    def add_rule(self, rule: Rule) -> None:
        """Add a custom rule to the analyzer.

        Args:
            rule: Rule to add
        """
        self.rules.append(rule)

    def remove_rule(self, rule_id: str) -> bool:
        """Remove a rule by ID.

        Args:
            rule_id: ID of the rule to remove

        Returns:
            True if rule was removed
        """
        for i, rule in enumerate(self.rules):
            if rule.rule_id == rule_id:
                self.rules.pop(i)
                return True
        return False

    def enable_severity(self, severity: Severity) -> None:
        """Enable a severity level.

        Args:
            severity: Severity to enable
        """
        self.enabled_severities.add(severity)

    def disable_severity(self, severity: Severity) -> None:
        """Disable a severity level.

        Args:
            severity: Severity to disable
        """
        self.enabled_severities.discard(severity)
