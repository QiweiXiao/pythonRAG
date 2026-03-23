"""Code quality rules for detecting issues in Python code."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Severity(Enum):
    """Severity level for issues."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    HINT = "hint"


class IssueType(Enum):
    """Types of code issues."""

    COMPLEXITY = "complexity"
    LONG_FUNCTION = "long_function"
    LONG_CLASS = "long_class"
    DUPLICATE_CODE = "duplicate_code"
    UNUSED_VARIABLE = "unused_variable"
    UNUSED_IMPORT = "unused_import"
    UNREACHABLE_CODE = "unreachable_code"
    MAGIC_METHOD = "magic_method"
    HARDCODED_SECRET = "hardcoded_secret"
    SQL_INJECTION = "sql_injection"
    MISSING_DOCSTRING = "missing_docstring"
    NAMING_CONVENTION = "naming_convention"
    TYPE_ANNOTATION = "type_annotation"
    TOO_MANY_PARAMETERS = "too_many_parameters"


@dataclass
class Issue:
    """A detected code issue."""

    rule_id: str
    issue_type: IssueType
    severity: Severity
    message: str
    line: int
    file_path: str
    end_line: int | None = None
    function_name: str | None = None
    class_name: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class Rule:
    """Base class for quality rules."""

    rule_id: str = ""
    description: str = ""
    severity: Severity = Severity.WARNING

    def check(self, node: ast.AST, file_path: str = "") -> list[Issue]:
        raise NotImplementedError

    def _create_issue(
        self,
        node: ast.AST,
        line: int,
        message: str,
        file_path: str = "",
    ) -> Issue:
        issue_type_map = {
            "long_function": IssueType.LONG_FUNCTION,
            "complexity": IssueType.COMPLEXITY,
            "unused_variable": IssueType.UNUSED_VARIABLE,
            "hardcoded_secret": IssueType.HARDCODED_SECRET,
            "missing_docstring": IssueType.MISSING_DOCSTRING,
            "naming_convention": IssueType.NAMING_CONVENTION,
            "long_class": IssueType.LONG_CLASS,
            "too_many_parameters": IssueType.TOO_MANY_PARAMETERS,
        }
        return Issue(
            rule_id=self.rule_id,
            issue_type=issue_type_map.get(self.rule_id, IssueType.COMPLEXITY),
            severity=self.severity,
            message=message,
            line=line,
            end_line=getattr(node, "end_lineno", line),
            file_path=file_path,
            function_name=getattr(node, "name", None),
            class_name=getattr(node, "class_name", None),
        )


class LongFunctionRule(Rule):
    """Rule to detect functions that are too long."""

    rule_id = "long_function"
    description = "Function is too long"
    severity = Severity.WARNING
    max_lines: int = 50

    def __init__(self, max_lines: int = 50) -> None:
        self.max_lines = max_lines

    def check(self, node: ast.AST, file_path: str = "") -> list[Issue]:
        issues = []

        for child in ast.walk(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if hasattr(child, "end_lineno") and child.end_lineno:
                    func_lines = child.end_lineno - child.lineno + 1
                    if func_lines > self.max_lines:
                        issues.append(self._create_issue(
                            child,
                            child.lineno,
                            f"Function '{child.name}' has {func_lines} lines, exceeds {self.max_lines} lines",
                            file_path,
                        ))

        return issues


class ComplexFunctionRule(Rule):
    """Rule to detect functions with high complexity."""

    rule_id = "complexity"
    description = "Function has high cyclomatic complexity"
    severity = Severity.WARNING
    max_complexity: int = 10

    def __init__(self, max_complexity: int = 10) -> None:
        self.max_complexity = max_complexity

    def check(self, node: ast.AST, file_path: str = "") -> list[Issue]:
        issues = []

        for child in ast.walk(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                complexity = self._calculate_complexity(child)
                if complexity > self.max_complexity:
                    issue = self._create_issue(
                        child,
                        child.lineno,
                        f"Function '{child.name}' has complexity {complexity}, exceeds {self.max_complexity}",
                        file_path,
                    )
                    issue.metadata["complexity"] = complexity
                    issues.append(issue)

        return issues

    def _calculate_complexity(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
        complexity = 1

        for child in ast.walk(node):
            if isinstance(child, (ast.If, ast.For, ast.While)):
                complexity += 1
            elif isinstance(child, ast.BoolOp):
                complexity += len(child.values) - 1
            elif isinstance(child, ast.ExceptHandler):
                complexity += 1

        return complexity


class UnusedVariableRule(Rule):
    """Rule to detect unused variables."""

    rule_id = "unused_variable"
    description = "Variable is assigned but never used"
    severity = Severity.INFO
    skip_names = frozenset({
        "self", "cls", "_", "__all__", "__class__", "__dict__", "__doc__",
        "__name__", "__module__", "__package__", "__file__", "__line__",
    })

    def check(self, node: ast.AST, file_path: str = "") -> list[Issue]:
        issues = []

        assigned_vars: dict[str, ast.Assign] = {}
        used_vars: set[str] = set()

        for child in ast.walk(node):
            if isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name):
                        name = target.id
                        if name not in self.skip_names and not name.startswith("__"):
                            assigned_vars[name] = child

            elif isinstance(child, ast.AnnAssign):
                if isinstance(child.target, ast.Name):
                    name = child.target.id
                    if name not in self.skip_names and not name.startswith("__"):
                        assigned_vars[name] = child

            elif isinstance(child, ast.Name):
                if isinstance(child.ctx, ast.Load):
                    continue
                if child.id in assigned_vars:
                    used_vars.add(child.id)

            elif isinstance(child, ast.Attribute):
                if child.attr in assigned_vars:
                    used_vars.add(child.attr)

        for var_name, assign_node in assigned_vars.items():
            if var_name not in used_vars:
                issues.append(self._create_issue(
                    assign_node,
                    assign_node.lineno,
                    f"Variable '{var_name}' is assigned but never used",
                    file_path,
                ))

        return issues


class HardcodedSecretRule(Rule):
    """Rule to detect hardcoded secrets and passwords."""

    rule_id = "hardcoded_secret"
    description = "Potential hardcoded secret or password detected"
    severity = Severity.ERROR

    SECRET_PATTERNS = [
        re.compile(r'password\s*=\s*["\'][^"\']+["\']', re.IGNORECASE),
        re.compile(r'api_key\s*=\s*["\'][^"\']+["\']', re.IGNORECASE),
        re.compile(r'secret\s*=\s*["\'][^"\']+["\']', re.IGNORECASE),
        re.compile(r'token\s*=\s*["\'][^"\']+["\']', re.IGNORECASE),
        re.compile(r'aws_access_key_id\s*=', re.IGNORECASE),
        re.compile(r'aws_secret_access_key\s*=', re.IGNORECASE),
    ]

    def check(self, node: ast.AST, file_path: str = "") -> list[Issue]:
        issues = []

        for child in ast.walk(node):
            if isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name):
                        target_name = target.id.lower()

                        if isinstance(child.value, ast.Constant):
                            if isinstance(child.value.value, str):
                                value = child.value.value
                                if len(value) > 4:
                                    issues.append(self._create_issue(
                                        child,
                                        child.lineno,
                                        f"Potential hardcoded value in variable '{target_name}'",
                                        file_path,
                                    ))

        for pattern in self.SECRET_PATTERNS:
            source = ast.unparse(node) if hasattr(ast, 'unparse') else ""
            matches = pattern.finditer(source)
            for match in matches:
                line_num = source[:match.start()].count('\n') + 1
                issues.append(self._create_issue(
                    node,
                    line_num,
                    f"Potential hardcoded secret detected: {match.group()[:30]}...",
                    file_path,
                ))

        return issues


class MissingDocstringRule(Rule):
    """Rule to check for missing docstrings on public functions."""

    rule_id = "missing_docstring"
    description = "Public function is missing docstring"
    severity = Severity.INFO
    skip_names = frozenset({
        "__init__", "__str__", "__repr__", "__eq__", "__hash__", "__bool__",
        "__len__", "__iter__", "__next__", "__enter__", "__exit__",
    })

    def check(self, node: ast.AST, file_path: str = "") -> list[Issue]:
        issues = []

        for child in ast.walk(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if child.name.startswith("_"):
                    continue

                if child.name in self.skip_names:
                    continue

                docstring = ast.get_docstring(child)
                if not docstring:
                    issues.append(self._create_issue(
                        child,
                        child.lineno,
                        f"Function '{child.name}' is missing docstring",
                        file_path,
                    ))

        return issues


class NamingConventionRule(Rule):
    """Rule to check naming conventions."""

    rule_id = "naming_convention"
    description = "Variable name does not follow naming conventions"
    severity = Severity.HINT

    def check(self, node: ast.AST, file_path: str = "") -> list[Issue]:
        issues = []

        for child in ast.walk(node):
            if isinstance(child, ast.Name):
                if isinstance(child.ctx, ast.Store):
                    continue

                name = child.id

                if name.startswith("__") and name.endswith("__"):
                    continue

                if len(name) == 1 and name != "_":
                    if name.islower():
                        continue
                    issues.append(self._create_issue(
                        child,
                        child.lineno,
                        f"Single-letter variable '{name}' should be '_' or lowercase",
                        file_path,
                    ))

                if name.isupper() and not name.startswith("_"):
                    issues.append(self._create_issue(
                        child,
                        child.lineno,
                        f"Variable '{name}' uses uppercase, consider lowercase with underscores",
                        file_path,
                    ))

        return issues


class LongClassRule(Rule):
    """Rule to detect classes that are too long."""

    rule_id = "long_class"
    description = "Class is too long"
    severity = Severity.WARNING
    max_lines: int = 300

    def __init__(self, max_lines: int = 300) -> None:
        self.max_lines = max_lines

    def check(self, node: ast.AST, file_path: str = "") -> list[Issue]:
        issues = []

        for child in ast.walk(node):
            if isinstance(child, ast.ClassDef):
                if hasattr(child, "end_lineno") and child.end_lineno:
                    class_lines = child.end_lineno - child.lineno + 1
                    if class_lines > self.max_lines:
                        issues.append(self._create_issue(
                            child,
                            child.lineno,
                            f"Class '{child.name}' has {class_lines} lines, exceeds {self.max_lines} lines",
                            file_path,
                        ))

        return issues


class TooManyParametersRule(Rule):
    """Rule to detect functions with too many parameters."""

    rule_id = "too_many_parameters"
    description = "Function has too many parameters"
    severity = Severity.WARNING
    max_params: int = 7

    def __init__(self, max_params: int = 7) -> None:
        self.max_params = max_params

    def check(self, node: ast.AST, file_path: str = "") -> list[Issue]:
        issues = []

        for child in ast.walk(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                param_count = len(child.args.args)
                if child.args.vararg:
                    param_count += 1
                if child.args.kwarg:
                    param_count += 1
                param_count += len(child.args.kwonlyargs)

                if param_count > self.max_params:
                    issues.append(self._create_issue(
                        child,
                        child.lineno,
                        f"Function '{child.name}' has {param_count} parameters, exceeds {self.max_params}",
                        file_path,
                    ))

        return issues


DEFAULT_RULES: list[Rule] = [
    LongFunctionRule(),
    ComplexFunctionRule(),
    UnusedVariableRule(),
    HardcodedSecretRule(),
    MissingDocstringRule(),
    NamingConventionRule(),
    LongClassRule(),
    TooManyParametersRule(),
]
