"""Call relationship analyzer for Python code."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pythonrag.core.parser.ast_parser import ASTParser, ParseResult, FunctionInfo, ClassInfo


@dataclass
class CallRelation:
    """Represents a function call relationship."""

    caller_name: str
    caller_qualified_name: str
    callee_name: str
    callee_qualified_name: str | None
    line_number: int
    call_type: str  # "direct", "method", "attribute", "dynamic"
    confidence: float = 1.0
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class CallAnalysisResult:
    """Result of call analysis for a file or module."""

    file_path: Path
    calls: list[CallRelation] = field(default_factory=list)
    unresolved_calls: list[dict[str, Any]] = field(default_factory=list)


class CallAnalyzer:
    """Analyzes function call relationships in Python code.

    This analyzer extracts call relationships from parsed Python code,
    handling various call patterns including:
    - Direct function calls: func()
    - Method calls: obj.method()
    - Class method calls: ClassName.method()
    - Chained calls: obj.attr.method()
    """

    def __init__(self) -> None:
        self._parser = ASTParser()
        self._symbol_table: dict[str, FunctionInfo] = {}
        self._class_table: dict[str, ClassInfo] = {}
        self._import_aliases: dict[str, str] = {}

    def analyze_file(self, file_path: Path) -> CallAnalysisResult:
        """Analyze call relationships in a file.

        Args:
            file_path: Path to the Python file

        Returns:
            CallAnalysisResult with all call relationships
        """
        parse_result = self._parser.parse_file(file_path)
        return self.analyze_parse_result(parse_result)

    def analyze_content(self, content: str, module_name: str = "<module>") -> CallAnalysisResult:
        """Analyze call relationships in code content.

        Args:
            content: Python source code
            module_name: Module name for qualified names

        Returns:
            CallAnalysisResult with all call relationships
        """
        parse_result = self._parser.parse_content(content, module_name)
        return self.analyze_parse_result(parse_result)

    def analyze_parse_result(self, parse_result: ParseResult) -> CallAnalysisResult:
        """Analyze call relationships from a parse result.

        Args:
            parse_result: Parsed Python code

        Returns:
            CallAnalysisResult with all call relationships
        """
        result = CallAnalysisResult(file_path=parse_result.file_path)

        self._build_symbol_tables(parse_result)
        self._build_import_aliases(parse_result)

        for func in parse_result.functions:
            self._analyze_function_calls(func, parse_result, result)

        for cls in parse_result.classes:
            for method in cls.methods:
                self._analyze_function_calls(
                    method, parse_result, result, class_context=cls
                )

        return result

    def _build_symbol_tables(self, parse_result: ParseResult) -> None:
        """Build symbol tables for resolution."""
        self._symbol_table.clear()
        self._class_table.clear()

        for func in parse_result.functions:
            self._symbol_table[func.qualified_name] = func
            self._symbol_table[func.name] = func

        for cls in parse_result.classes:
            self._class_table[cls.qualified_name] = cls
            self._class_table[cls.name] = cls

            for method in cls.methods:
                self._symbol_table[method.qualified_name] = method

    def _build_import_aliases(self, parse_result: ParseResult) -> None:
        """Build import alias mapping."""
        self._import_aliases.clear()

        for imp in parse_result.imports:
            if imp.alias:
                self._import_aliases[imp.alias] = imp.module
            if imp.is_from_import and imp.names:
                for name in imp.names:
                    if imp.module:
                        self._import_aliases[name] = f"{imp.module}.{name}"
                    else:
                        self._import_aliases[name] = name

    def _analyze_function_calls(
        self,
        func: FunctionInfo,
        parse_result: ParseResult,
        result: CallAnalysisResult,
        class_context: ClassInfo | None = None,
    ) -> None:
        """Analyze calls within a function."""
        if not parse_result.raw_ast:
            return

        func_node = self._find_function_node(parse_result.raw_ast, func.name)
        if not func_node:
            return

        for node in ast.walk(func_node):
            if isinstance(node, ast.Call):
                call_relation = self._process_call_node(
                    node, func, class_context
                )
                if call_relation:
                    result.calls.append(call_relation)
                else:
                    result.unresolved_calls.append({
                        "caller": func.qualified_name,
                        "line": node.lineno,
                        "call": self._get_call_string(node),
                    })

    def _find_function_node(
        self,
        tree: ast.Module,
        func_name: str
    ) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
        """Find a function node in the AST by name."""
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name == func_name:
                    return node
        return None

    def _process_call_node(
        self,
        node: ast.Call,
        caller_func: FunctionInfo,
        class_context: ClassInfo | None,
    ) -> CallRelation | None:
        """Process a call node and extract relationship."""
        call_type, callee_name, callee_qualified = self._analyze_call_type(node)

        if not callee_name:
            return None

        confidence = self._calculate_confidence(call_type, callee_name)

        context = {}
        if class_context:
            context["class"] = class_context.name
            context["class_qualified"] = class_context.qualified_name

        return CallRelation(
            caller_name=caller_func.name,
            caller_qualified_name=caller_func.qualified_name,
            callee_name=callee_name,
            callee_qualified_name=callee_qualified,
            line_number=node.lineno,
            call_type=call_type,
            confidence=confidence,
            context=context,
        )

    def _analyze_call_type(
        self,
        node: ast.Call
    ) -> tuple[str, str, str | None]:
        """Analyze the type of call and extract callee information.

        Returns:
            Tuple of (call_type, callee_name, callee_qualified_name)
        """
        func = node.func

        if isinstance(func, ast.Name):
            name = func.id
            qualified = self._resolve_name(name)
            return ("direct", name, qualified)

        elif isinstance(func, ast.Attribute):
            attr_name = func.attr

            if isinstance(func.value, ast.Name):
                obj_name = func.value.id

                if obj_name in self._class_table:
                    cls = self._class_table[obj_name]
                    qualified = f"{cls.qualified_name}.{attr_name}"
                    return ("attribute", attr_name, qualified)

                if obj_name == "self" or obj_name == "cls":
                    return ("method", attr_name, None)

                if obj_name in self._import_aliases:
                    module = self._import_aliases[obj_name]
                    qualified = f"{module}.{attr_name}"
                    return ("attribute", attr_name, qualified)

                return ("attribute", attr_name, None)

            elif isinstance(func.value, ast.Attribute):
                chain = self._get_attribute_chain(func)
                return ("attribute", attr_name, ".".join(chain) if chain else None)

            elif isinstance(func.value, ast.Call):
                return ("dynamic", attr_name, None)

            return ("attribute", attr_name, None)

        elif isinstance(func, ast.Subscript):
            return ("dynamic", "<subscript>", None)

        return ("dynamic", "<unknown>", None)

    def _resolve_name(self, name: str) -> str | None:
        """Resolve a name to its qualified form."""
        if name in self._symbol_table:
            return self._symbol_table[name].qualified_name

        if name in self._import_aliases:
            return self._import_aliases[name]

        return None

    def _get_attribute_chain(self, node: ast.Attribute) -> list[str]:
        """Get the full attribute chain from an attribute node."""
        parts: list[str] = []
        current: ast.expr = node

        while isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value

        if isinstance(current, ast.Name):
            parts.append(current.id)

        return list(reversed(parts))

    def _get_call_string(self, node: ast.Call) -> str:
        """Get a string representation of the call for debugging."""
        try:
            return ast.unparse(node)
        except Exception:
            return "<call>"

    def _calculate_confidence(self, call_type: str, callee_name: str) -> float:
        """Calculate confidence score for a call relationship."""
        base_confidence = {
            "direct": 0.9,
            "method": 0.7,
            "attribute": 0.5,
            "dynamic": 0.2,
        }

        confidence = base_confidence.get(call_type, 0.3)

        if callee_name.startswith("_") and not callee_name.startswith("__"):
            confidence *= 0.8

        if callee_name in ("__init__", "__new__", "__call__"):
            confidence *= 1.1

        return min(1.0, confidence)

    def resolve_callee(
        self,
        call: CallRelation,
        all_functions: dict[str, FunctionInfo],
    ) -> FunctionInfo | None:
        """Resolve a call to its target function.

        Args:
            call: The call relation to resolve
            all_functions: Dictionary of all known functions

        Returns:
            The target FunctionInfo if found, None otherwise
        """
        if call.callee_qualified_name:
            if call.callee_qualified_name in all_functions:
                return all_functions[call.callee_qualified_name]

        if call.callee_name in all_functions:
            return all_functions[call.callee_name]

        for qname, func in all_functions.items():
            if func.name == call.callee_name:
                return func

        return None

    def get_call_graph(
        self,
        calls: list[CallRelation],
    ) -> dict[str, list[str]]:
        """Build a simple call graph from call relations.

        Args:
            calls: List of call relations

        Returns:
            Dictionary mapping function names to their callees
        """
        graph: dict[str, list[str]] = {}

        for call in calls:
            caller = call.caller_qualified_name
            callee = call.callee_qualified_name or call.callee_name

            if caller not in graph:
                graph[caller] = []
            if callee not in graph[caller]:
                graph[caller].append(callee)

        return graph
