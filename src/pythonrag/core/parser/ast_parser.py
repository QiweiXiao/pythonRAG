"""AST Parser for Python source code analysis."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pythonrag.core.parser.version_detector import PythonVersion, VersionInfo, detect_version


@dataclass
class FunctionInfo:
    """Information about a function definition."""

    name: str
    qualified_name: str
    line_start: int
    line_end: int
    docstring: str | None = None
    is_async: bool = False
    is_method: bool = False
    decorators: list[str] = field(default_factory=list)
    parameters: list[dict[str, Any]] = field(default_factory=list)
    returns: str | None = None


@dataclass
class ClassInfo:
    """Information about a class definition."""

    name: str
    qualified_name: str
    line_start: int
    line_end: int
    docstring: str | None = None
    bases: list[str] = field(default_factory=list)
    decorators: list[str] = field(default_factory=list)
    metaclass: str | None = None
    has_metaclass: bool = False
    methods: list[FunctionInfo] = field(default_factory=list)
    attributes: list[str] = field(default_factory=list)


@dataclass
class ImportInfo:
    """Information about an import statement."""

    module: str
    alias: str | None = None
    names: list[str] = field(default_factory=list)
    is_from_import: bool = False
    level: int = 0
    line: int = 0


@dataclass
class VariableInfo:
    """Information about a variable."""

    name: str
    qualified_name: str
    line: int
    inferred_type: str | None = None
    scope: str = "module"


@dataclass
class ParseResult:
    """Result of parsing a Python file."""

    file_path: Path
    version_info: VersionInfo
    functions: list[FunctionInfo] = field(default_factory=list)
    classes: list[ClassInfo] = field(default_factory=list)
    imports: list[ImportInfo] = field(default_factory=list)
    variables: list[VariableInfo] = field(default_factory=list)
    module_docstring: str | None = None
    syntax_errors: list[str] = field(default_factory=list)
    raw_ast: ast.Module | None = None


class ASTParser:
    """AST Parser for Python source code.

    Supports both Python 2.7 and Python 3.x syntax.
    """

    def __init__(self) -> None:
        self._current_module: str = ""

    def parse_file(self, file_path: Path, module_name: str | None = None) -> ParseResult:
        """Parse a Python source file.

        Args:
            file_path: Path to the Python file
            module_name: Optional module name for qualified names

        Returns:
            ParseResult containing extracted information
        """
        self._current_module = module_name or file_path.stem

        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            return ParseResult(
                file_path=file_path,
                version_info=VersionInfo(PythonVersion.UNKNOWN, 0.0, [str(e)]),
                syntax_errors=[f"Failed to read file: {e}"],
            )

        version_info = detect_version(content)

        try:
            tree = ast.parse(content)
        except SyntaxError as e:
            return ParseResult(
                file_path=file_path,
                version_info=version_info,
                syntax_errors=[f"Syntax error at line {e.lineno}: {e.msg}"],
            )

        result = ParseResult(
            file_path=file_path,
            version_info=version_info,
            raw_ast=tree,
        )

        self._extract_module_info(tree, result)
        self._extract_imports(tree, result)
        self._extract_classes(tree, result)
        self._extract_functions(tree, result)
        self._extract_variables(tree, result)

        return result

    def parse_content(self, content: str, module_name: str = "<module>") -> ParseResult:
        """Parse Python source code content.

        Args:
            content: Python source code
            module_name: Module name for qualified names

        Returns:
            ParseResult containing extracted information
        """
        self._current_module = module_name

        version_info = detect_version(content)

        try:
            tree = ast.parse(content)
        except SyntaxError as e:
            return ParseResult(
                file_path=Path("<string>"),
                version_info=version_info,
                syntax_errors=[f"Syntax error at line {e.lineno}: {e.msg}"],
            )

        result = ParseResult(
            file_path=Path("<string>"),
            version_info=version_info,
            raw_ast=tree,
        )

        self._extract_module_info(tree, result)
        self._extract_imports(tree, result)
        self._extract_classes(tree, result)
        self._extract_functions(tree, result)
        self._extract_variables(tree, result)

        return result

    def _extract_module_info(self, tree: ast.Module, result: ParseResult) -> None:
        """Extract module-level docstring."""
        result.module_docstring = ast.get_docstring(tree)

    def _extract_imports(self, tree: ast.Module, result: ParseResult) -> None:
        """Extract import statements."""
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    result.imports.append(
                        ImportInfo(
                            module=alias.name,
                            alias=alias.asname,
                            line=node.lineno,
                        )
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                result.imports.append(
                    ImportInfo(
                        module=module,
                        names=[alias.name for alias in node.names],
                        is_from_import=True,
                        level=node.level,
                        line=node.lineno,
                    )
                )

    def _extract_classes(self, tree: ast.Module, result: ParseResult) -> None:
        """Extract class definitions."""
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.ClassDef):
                class_info = self._process_class(node)
                result.classes.append(class_info)

    def _process_class(self, node: ast.ClassDef, parent_name: str = "") -> ClassInfo:
        """Process a class definition node."""
        qualified_name = f"{parent_name}.{node.name}" if parent_name else node.name

        bases = []
        metaclass = None
        has_metaclass = False

        for base in node.bases:
            if isinstance(base, ast.Name):
                bases.append(base.id)
            elif isinstance(base, ast.Attribute):
                bases.append(self._get_attribute_name(base))

        for keyword in node.keywords:
            if keyword.arg == "metaclass":
                has_metaclass = True
                if isinstance(keyword.value, ast.Name):
                    metaclass = keyword.value.id
                elif isinstance(keyword.value, ast.Attribute):
                    metaclass = self._get_attribute_name(keyword.value)

        for item in node.body:
            if isinstance(item, ast.Assign):
                for target in item.targets:
                    if isinstance(target, ast.Name) and target.id == "__metaclass__":
                        has_metaclass = True
                        if isinstance(item.value, ast.Name):
                            metaclass = item.value.id

        decorators = []
        for decorator in node.decorator_list:
            decorators.append(self._get_decorator_name(decorator))

        methods = []
        attributes = []

        for item in node.body:
            if isinstance(item, ast.FunctionDef) or isinstance(item, ast.AsyncFunctionDef):
                method_info = self._process_function(item, qualified_name, is_method=True)
                methods.append(method_info)
            elif isinstance(item, ast.Assign):
                for target in item.targets:
                    if isinstance(target, ast.Name):
                        attributes.append(target.id)

        line_end = self._get_end_line(node)

        return ClassInfo(
            name=node.name,
            qualified_name=f"{self._current_module}.{qualified_name}",
            line_start=node.lineno,
            line_end=line_end,
            docstring=ast.get_docstring(node),
            bases=bases,
            decorators=decorators,
            metaclass=metaclass,
            has_metaclass=has_metaclass,
            methods=methods,
            attributes=attributes,
        )

    def _extract_functions(self, tree: ast.Module, result: ParseResult) -> None:
        """Extract top-level function definitions."""
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
                func_info = self._process_function(node)
                result.functions.append(func_info)

    def _process_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        parent_name: str = "",
        is_method: bool = False,
    ) -> FunctionInfo:
        """Process a function definition node."""
        qualified_name = f"{parent_name}.{node.name}" if parent_name else node.name

        parameters = []
        for arg in node.args.args:
            param = {
                "name": arg.arg,
                "annotation": None,
            }
            if arg.annotation:
                param["annotation"] = self._get_annotation_string(arg.annotation)
            parameters.append(param)

        if node.args.vararg:
            parameters.append({
                "name": f"*{node.args.vararg.arg}",
                "annotation": None,
            })

        for arg in node.args.kwonlyargs:
            param = {
                "name": arg.arg,
                "annotation": None,
            }
            if arg.annotation:
                param["annotation"] = self._get_annotation_string(arg.annotation)
            parameters.append(param)

        if node.args.kwarg:
            parameters.append({
                "name": f"**{node.args.kwarg.arg}",
                "annotation": None,
            })

        returns = None
        if node.returns:
            returns = self._get_annotation_string(node.returns)

        decorators = []
        for decorator in node.decorator_list:
            decorators.append(self._get_decorator_name(decorator))

        line_end = self._get_end_line(node)

        return FunctionInfo(
            name=node.name,
            qualified_name=f"{self._current_module}.{qualified_name}",
            line_start=node.lineno,
            line_end=line_end,
            docstring=ast.get_docstring(node),
            is_async=isinstance(node, ast.AsyncFunctionDef),
            is_method=is_method,
            decorators=decorators,
            parameters=parameters,
            returns=returns,
        )

    def _extract_variables(self, tree: ast.Module, result: ParseResult) -> None:
        """Extract module-level variable assignments."""
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        result.variables.append(
                            VariableInfo(
                                name=target.id,
                                qualified_name=f"{self._current_module}.{target.id}",
                                line=node.lineno,
                                scope="module",
                            )
                        )
            elif isinstance(node, ast.AnnAssign):
                if isinstance(node.target, ast.Name):
                    inferred_type = None
                    if node.annotation:
                        inferred_type = self._get_annotation_string(node.annotation)
                    result.variables.append(
                        VariableInfo(
                            name=node.target.id,
                            qualified_name=f"{self._current_module}.{node.target.id}",
                            line=node.lineno,
                            inferred_type=inferred_type,
                            scope="module",
                        )
                    )

    def _get_decorator_name(self, decorator: ast.expr) -> str:
        """Get the name of a decorator."""
        if isinstance(decorator, ast.Name):
            return decorator.id
        elif isinstance(decorator, ast.Attribute):
            return self._get_attribute_name(decorator)
        elif isinstance(decorator, ast.Call):
            return self._get_decorator_name(decorator.func)
        return ""

    def _get_attribute_name(self, node: ast.Attribute) -> str:
        """Get the full name of an attribute access."""
        parts = []
        current: ast.expr = node
        while isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name):
            parts.append(current.id)
        return ".".join(reversed(parts))

    def _get_annotation_string(self, annotation: ast.expr) -> str:
        """Convert an annotation AST node to string."""
        if isinstance(annotation, ast.Name):
            return annotation.id
        elif isinstance(annotation, ast.Attribute):
            return self._get_attribute_name(annotation)
        elif isinstance(annotation, ast.Subscript):
            value = self._get_annotation_string(annotation.value)
            slice_str = self._get_annotation_string(annotation.slice)
            return f"{value}[{slice_str}]"
        elif isinstance(annotation, ast.Tuple):
            elements = [self._get_annotation_string(el) for el in annotation.elts]
            return ", ".join(elements)
        elif isinstance(annotation, ast.Constant):
            return repr(annotation.value)
        return ""

    def _get_end_line(self, node: ast.AST) -> int:
        """Get the end line of an AST node."""
        if hasattr(node, "end_lineno") and node.end_lineno:
            return node.end_lineno

        end_line = getattr(node, "lineno", 1)
        for child in ast.iter_child_nodes(node):
            child_end = self._get_end_line(child)
            end_line = max(end_line, child_end)
        return end_line

    def get_function_calls(self, tree: ast.Module) -> list[dict[str, Any]]:
        """Extract function calls from AST.

        Args:
            tree: AST module to analyze

        Returns:
            List of function call information
        """
        calls = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                call_info = {
                    "line": node.lineno,
                    "function": None,
                    "module": None,
                }

                if isinstance(node.func, ast.Name):
                    call_info["function"] = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    call_info["function"] = node.func.attr
                    if isinstance(node.func.value, ast.Name):
                        call_info["module"] = node.func.value.id

                calls.append(call_info)

        return calls
