"""Heritage (inheritance) relationship analyzer for Python code."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from pythonrag.core.parser.ast_parser import ASTParser, ParseResult, ClassInfo


class HeritageType(Enum):
    """Type of heritage relationship."""

    EXTENDS = "extends"
    IMPLEMENTS = "implements"
    USES_METACLASS = "uses_metaclass"


@dataclass
class HeritageRelation:
    """Represents an inheritance or implementation relationship."""

    child_name: str
    child_qualified_name: str
    parent_name: str
    parent_qualified_name: str | None
    heritage_type: HeritageType
    line_number: int
    is_interface: bool = False
    confidence: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class HeritageAnalysisResult:
    """Result of heritage analysis for a file or module."""

    file_path: Path
    relations: list[HeritageRelation] = field(default_factory=list)
    class_hierarchy: dict[str, list[str]] = field(default_factory=dict)


class HeritageAnalyzer:
    """Analyzes inheritance and implementation relationships in Python code.

    This analyzer handles:
    - Class inheritance (extends)
    - Interface implementation (implements)
    - Metaclass relationships
    - Multiple inheritance
    - Abstract base classes
    """

    PYTHON_BUILTIN_TYPES = frozenset({
        "object", "type", "str", "int", "float", "bool", "list", "dict",
        "set", "tuple", "bytes", "bytearray", "frozenset", "complex",
        "Exception", "BaseException", "ABC", "ABCMeta",
    })

    COMMON_BASE_CLASSES = frozenset({
        "object", "ABC", "Exception", "BaseException",
        "typing.Generic", "typing.Protocol",
    })

    INTERFACE_INDICATORS = frozenset({
        "ABC", "Protocol", "Interface", "Abstract",
    })

    def __init__(self) -> None:
        self._parser = ASTParser()
        self._class_registry: dict[str, ClassInfo] = {}

    def analyze_file(self, file_path: Path) -> HeritageAnalysisResult:
        """Analyze heritage relationships in a file.

        Args:
            file_path: Path to the Python file

        Returns:
            HeritageAnalysisResult with all heritage relationships
        """
        parse_result = self._parser.parse_file(file_path)
        return self.analyze_parse_result(parse_result)

    def analyze_content(self, content: str, module_name: str = "<module>") -> HeritageAnalysisResult:
        """Analyze heritage relationships in code content.

        Args:
            content: Python source code
            module_name: Module name for qualified names

        Returns:
            HeritageAnalysisResult with all heritage relationships
        """
        parse_result = self._parser.parse_content(content, module_name)
        return self.analyze_parse_result(parse_result)

    def analyze_parse_result(self, parse_result: ParseResult) -> HeritageAnalysisResult:
        """Analyze heritage relationships from a parse result.

        Args:
            parse_result: Parsed Python code

        Returns:
            HeritageAnalysisResult with all heritage relationships
        """
        result = HeritageAnalysisResult(file_path=parse_result.file_path)

        for cls in parse_result.classes:
            self._class_registry[cls.qualified_name] = cls
            self._class_registry[cls.name] = cls

        for cls in parse_result.classes:
            self._analyze_class_heritage(cls, result)

        result.class_hierarchy = self._build_hierarchy(result.relations)

        return result

    def _analyze_class_heritage(
        self,
        cls: ClassInfo,
        result: HeritageAnalysisResult,
    ) -> None:
        """Analyze heritage for a single class."""
        for base in cls.bases:
            if self._is_builtin(base):
                continue

            heritage_type = self._determine_heritage_type(base)
            is_interface = self._is_interface(base)

            confidence = self._calculate_confidence(base, heritage_type)

            parent_qualified = self._resolve_parent(base, cls.qualified_name)

            result.relations.append(HeritageRelation(
                child_name=cls.name,
                child_qualified_name=cls.qualified_name,
                parent_name=base,
                parent_qualified_name=parent_qualified,
                heritage_type=heritage_type,
                line_number=cls.line_start,
                is_interface=is_interface,
                confidence=confidence,
                metadata={
                    "has_metaclass": cls.has_metaclass,
                    "metaclass": cls.metaclass,
                },
            ))

        if cls.has_metaclass and cls.metaclass:
            result.relations.append(HeritageRelation(
                child_name=cls.name,
                child_qualified_name=cls.qualified_name,
                parent_name=cls.metaclass,
                parent_qualified_name=self._resolve_parent(cls.metaclass, cls.qualified_name),
                heritage_type=HeritageType.USES_METACLASS,
                line_number=cls.line_start,
                confidence=0.95,
                metadata={
                    "metaclass_type": "explicit",
                },
            ))

    def _determine_heritage_type(self, base: str) -> HeritageType:
        """Determine if the heritage is extends or implements."""
        if any(indicator in base for indicator in self.INTERFACE_INDICATORS):
            return HeritageType.IMPLEMENTS

        if base in self._class_registry:
            parent_cls = self._class_registry[base]
            if any(m.name.startswith("__") and not m.name.startswith("__init__")
                   for m in parent_cls.methods):
                return HeritageType.IMPLEMENTS

        return HeritageType.EXTENDS

    def _is_builtin(self, name: str) -> bool:
        """Check if a name is a Python builtin type."""
        return name in self.PYTHON_BUILTIN_TYPES

    def _is_interface(self, base: str) -> bool:
        """Check if a base class is likely an interface."""
        if base in self.INTERFACE_INDICATORS:
            return True

        if "Protocol" in base or "Interface" in base or "ABC" in base:
            return True

        return False

    def _resolve_parent(self, parent_name: str, child_qualified: str) -> str | None:
        """Resolve a parent name to its qualified form."""
        if parent_name in self._class_registry:
            return self._class_registry[parent_name].qualified_name

        if "." in parent_name:
            return parent_name

        child_module = ".".join(child_qualified.split(".")[:-1])
        if child_module:
            return f"{child_module}.{parent_name}"

        return None

    def _calculate_confidence(self, base: str, heritage_type: HeritageType) -> float:
        """Calculate confidence score for a heritage relationship."""
        if base in self._class_registry:
            return 0.95

        if base in self.COMMON_BASE_CLASSES:
            return 0.9

        if "." in base:
            return 0.8

        return 0.6

    def _build_hierarchy(
        self,
        relations: list[HeritageRelation],
    ) -> dict[str, list[str]]:
        """Build a class hierarchy dictionary.

        Returns:
            Dictionary mapping class names to their parent classes
        """
        hierarchy: dict[str, list[str]] = {}

        for rel in relations:
            if rel.heritage_type == HeritageType.USES_METACLASS:
                continue

            child = rel.child_qualified_name
            parent = rel.parent_qualified_name or rel.parent_name

            if child not in hierarchy:
                hierarchy[child] = []
            if parent not in hierarchy[child]:
                hierarchy[child].append(parent)

        return hierarchy

    def get_all_ancestors(
        self,
        class_name: str,
        hierarchy: dict[str, list[str]],
    ) -> list[str]:
        """Get all ancestors of a class.

        Args:
            class_name: The class to get ancestors for
            hierarchy: The class hierarchy

        Returns:
            List of all ancestor class names
        """
        ancestors: list[str] = []
        visited: set[str] = set()
        queue = [class_name]

        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)

            parents = hierarchy.get(current, [])
            for parent in parents:
                if parent not in visited:
                    ancestors.append(parent)
                    queue.append(parent)

        return ancestors

    def get_all_descendants(
        self,
        class_name: str,
        hierarchy: dict[str, list[str]],
    ) -> list[str]:
        """Get all descendants of a class.

        Args:
            class_name: The class to get descendants for
            hierarchy: The class hierarchy

        Returns:
            List of all descendant class names
        """
        children_map: dict[str, list[str]] = {}

        for child, parents in hierarchy.items():
            for parent in parents:
                if parent not in children_map:
                    children_map[parent] = []
                children_map[parent].append(child)

        descendants: list[str] = []
        visited: set[str] = set()
        queue = [class_name]

        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)

            children = children_map.get(current, [])
            for child in children:
                if child not in visited:
                    descendants.append(child)
                    queue.append(child)

        return descendants

    def get_method_resolution_order(
        self,
        class_name: str,
        hierarchy: dict[str, list[str]],
    ) -> list[str]:
        """Calculate the Method Resolution Order (MRO) for a class.

        Uses C3 linearization algorithm (simplified).

        Args:
            class_name: The class to calculate MRO for
            hierarchy: The class hierarchy

        Returns:
            List of classes in method resolution order
        """
        def merge(seqs: list[list[str]]) -> list[str]:
            result: list[str] = []
            seqs = [list(s) for s in seqs]
            
            while True:
                nonempty = [seq for seq in seqs if seq]
                if not nonempty:
                    return result

                candidate = None
                for seq in nonempty:
                    head = seq[0]
                    in_tail = any(head in s[1:] for s in nonempty if s)
                    if not in_tail:
                        candidate = head
                        break

                if candidate is None:
                    return result

                result.append(candidate)
                for seq in seqs:
                    if seq and seq[0] == candidate:
                        seq.pop(0)

        def mro(cls: str) -> list[str]:
            if cls not in hierarchy:
                return [cls]

            parents = hierarchy.get(cls, [])
            if not parents:
                return [cls]

            parent_mros = [mro(p) for p in parents]
            return [cls] + merge(parent_mros + [list(parents)])

        try:
            return mro(class_name)
        except ValueError:
            return [class_name]
