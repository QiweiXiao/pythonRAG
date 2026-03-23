"""Mixin pattern analyzer for PythonRAG.

Analyzes dynamic class extension patterns:
1. Metaclass-based mixins (setattr in __init__)
2. Explicit mixin classes (multiple inheritance)
3. Module-based mixins (imp*.py pattern)
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple


@dataclass
class MixinRelation:
    """A mixin relationship."""
    target_class: str
    mixin_class: str
    mixin_module: str | None = None
    mixin_type: str = "explicit"  # "explicit", "metaclass", "module_pattern"
    methods_copied: List[str] = field(default_factory=list)
    attributes_copied: List[str] = field(default_factory=list)
    confidence: float = 1.0
    source_line: int = 0
    source_file: str = ""


@dataclass
class MixinAnalysisResult:
    """Result of mixin analysis."""
    file_path: Path
    mixins: List[MixinRelation] = field(default_factory=list)
    metaclass_mixins: Dict[str, List[str]] = field(default_factory=dict)
    module_mixins: Dict[str, List[str]] = field(default_factory=dict)


class MixinPatternAnalyzer:
    """Analyze mixin patterns in Python code."""

    # Common mixin module patterns
    MIXIN_MODULE_PATTERNS = [
        r"^imp([A-Z][a-zA-Z]+)$",  # impSpireBoxC, impAvatar, etc.
        r"^([A-Z][a-zA-Z]+)Mixin$",
        r"^([A-Z][a-zA-Z]+)Mixin$",
        r"^([a-z]+)_mixin$",
    ]

    # Common mixin variable patterns
    MIXIN_VAR_PATTERNS = [
        r"^(.*)_inherits(_\w+)?$",
        r"^(.*)_mixins$",
        r"^mixin(.*)$",
    ]

    def __init__(self):
        self._class_methods: Dict[str, List[str]] = {}
        self._metaclass_targets: Dict[str, List[str]] = {}

    def analyze_file(self, tree: ast.AST, file_path: str) -> MixinAnalysisResult:
        """Analyze a file for mixin patterns."""
        result = MixinAnalysisResult(file_path=Path(file_path))

        # Step 1: Collect all classes and their methods
        self._collect_class_info(tree)

        # Step 2: Find explicit mixins (multiple inheritance)
        self._find_explicit_mixins(tree, file_path, result)

        # Step 3: Find metaclass-based mixins
        self._find_metaclass_mixins(tree, file_path, result)

        # Step 4: Find module-based mixins
        self._find_module_mixins(tree, file_path, result)

        return result

    def _collect_class_info(self, tree: ast.AST):
        """Collect class names and their methods."""
        self._class_methods.clear()

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                methods = []
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        methods.append(item.name)
                self._class_methods[node.name] = methods

    def _find_explicit_mixins(
        self, 
        tree: ast.AST, 
        file_path: str, 
        result: MixinAnalysisResult
    ):
        """Find explicit mixin inheritance."""
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for base in node.bases:
                    if isinstance(base, ast.Name):
                        base_name = base.id
                        # Check if base name suggests it's a mixin
                        if self._is_mixin_name(base_name):
                            result.mixins.append(MixinRelation(
                                target_class=node.name,
                                mixin_class=base_name,
                                mixin_type="explicit",
                                confidence=1.0,
                                source_line=node.lineno,
                                source_file=file_path,
                            ))

    def _find_metaclass_mixins(
        self, 
        tree: ast.AST, 
        file_path: str, 
        result: MixinAnalysisResult
    ):
        """Find metaclass-based mixins.

        Pattern:
            class SomeMeta(type):
                def __init__(cls, name, bases, dic):
                    for inherit in mixin_list:
                        for name, memb in inherit.__dict__.items():
                            setattr(cls, name, memb)
        """
        metaclass_mixins: Dict[str, List[str]] = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                # Check if this is a metaclass
                if self._is_metaclass(node):
                    mixin_list_name = self._find_mixin_list_in_metaclass(node)
                    if mixin_list_name:
                        metaclass_mixins[node.name] = mixin_list_name

        # Find classes using these metaclasses
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                metaclass = self._get_metaclass(node)
                if metaclass and metaclass in metaclass_mixins:
                    mixin_list_name = metaclass_mixins[metaclass]
                    # Find the actual mixin classes
                    mixin_classes = self._resolve_mixin_list(tree, mixin_list_name)
                    
                    for mixin_class in mixin_classes:
                        methods = self._class_methods.get(mixin_class, [])
                        result.mixins.append(MixinRelation(
                            target_class=node.name,
                            mixin_class=mixin_class,
                            mixin_type="metaclass",
                            methods_copied=methods,
                            confidence=0.9,
                            source_line=node.lineno,
                            source_file=file_path,
                        ))

        result.metaclass_mixins = metaclass_mixins

    def _find_module_mixins(
        self, 
        tree: ast.AST, 
        file_path: str, 
        result: MixinAnalysisResult
    ):
        """Find module-based mixin patterns.

        Pattern:
            avatar_fix_inherits_base = (
                impSpireBoxC,
                impOtherC,
            )
        """
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        var_name = target.id
                        if self._is_mixin_list_var(var_name):
                            mixin_classes = self._extract_classes_from_tuple(node.value)
                            result.module_mixins[var_name] = mixin_classes

    def _is_metaclass(self, node: ast.ClassDef) -> bool:
        """Check if a class is a metaclass."""
        for base in node.bases:
            if isinstance(base, ast.Name) and base.id == "type":
                return True
        return False

    def _get_metaclass(self, node: ast.ClassDef) -> Optional[str]:
        """Get the metaclass of a class (Python 2 style)."""
        for item in node.body:
            if isinstance(item, ast.Assign):
                for target in item.targets:
                    if isinstance(target, ast.Name) and target.id == "__metaclass__":
                        if isinstance(item.value, ast.Name):
                            return item.value.id
        return None

    def _find_mixin_list_in_metaclass(self, node: ast.ClassDef) -> Optional[str]:
        """Find the mixin list variable name used in a metaclass."""
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name == "__init__":
                for stmt in ast.walk(item):
                    # Look for: for inherit in mixin_list:
                    if isinstance(stmt, ast.For):
                        if isinstance(stmt.iter, ast.Name):
                            return stmt.iter.id
        return None

    def _resolve_mixin_list(self, tree: ast.AST, var_name: str) -> List[str]:
        """Resolve a mixin list variable to class names."""
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == var_name:
                        return self._extract_classes_from_tuple(node.value)
        return []

    def _extract_classes_from_tuple(self, node: ast.AST) -> List[str]:
        """Extract class names from a tuple."""
        classes = []
        if isinstance(node, ast.Tuple):
            for elt in node.elts:
                if isinstance(elt, ast.Name):
                    classes.append(elt.id)
        elif isinstance(node, ast.Name):
            classes.append(node.id)
        return classes

    def _is_mixin_name(self, name: str) -> bool:
        """Check if a name suggests it's a mixin."""
        for pattern in self.MIXIN_MODULE_PATTERNS:
            if re.match(pattern, name):
                return True
        return "Mixin" in name or "mixin" in name

    def _is_mixin_list_var(self, name: str) -> bool:
        """Check if a variable name suggests it's a mixin list."""
        for pattern in self.MIXIN_VAR_PATTERNS:
            if re.match(pattern, name):
                return True
        return "inherits" in name.lower() or "mixin" in name.lower()

    def get_effective_methods(
        self, 
        class_name: str, 
        mixins: List[MixinRelation]
    ) -> Dict[str, Tuple[str, float]]:
        """Get all effective methods for a class including mixins.

        Returns:
            Dict mapping method_name -> (source_class, confidence)
        """
        methods: Dict[str, Tuple[str, float]] = {}

        # Methods from the class itself
        if class_name in self._class_methods:
            for method in self._class_methods[class_name]:
                methods[method] = (class_name, 1.0)

        # Methods from mixins
        for mixin in mixins:
            if mixin.target_class == class_name:
                for method in mixin.methods_copied:
                    if method not in methods:
                        methods[method] = (mixin.mixin_class, mixin.confidence)

        return methods


def analyze_mixin_example():
    """Example of analyzing mixin patterns."""
    code = '''
# Mixin classes
class impSpireBoxC(object):
    def _spireBoxLogonC(self, event, args, kwargs):
        pass
    
    def querySpireBoxC(self):
        pass

class impOtherC(object):
    def otherMethod(self):
        pass

# Mixin list
avatar_fix_inherits_base = (
    impSpireBoxC,
    impOtherC,
)

# Metaclass that applies mixins
class AvatarBaseMeta(type):
    def __init__(cls, name, bases, dic):
        super(AvatarBaseMeta, cls).__init__(name, bases, dic)
        
        for inherit in avatar_fix_inherits_base:
            for attr_name, memb in inherit.__dict__.iteritems():
                if attr_name not in IGNORE_ATTRS:
                    setattr(cls, attr_name, memb)

# Target class using the metaclass
class Avatar(iProxyWithCell):
    __metaclass__ = AvatarBaseMeta
    
    def getAvatarInfo(self):
        pass

# Usage
avatar = Avatar()
avatar.querySpireBoxC()  # Method from impSpireBoxC mixin
avatar.otherMethod()     # Method from impOtherC mixin
'''

    tree = ast.parse(code)
    analyzer = MixinPatternAnalyzer()
    result = analyzer.analyze_file(tree, "example.py")

    print("Mixin Analysis Results:")
    print("=" * 50)

    print("\nMixin Relations:")
    for mixin in result.mixins:
        print(f"  {mixin.target_class} <- {mixin.mixin_class}")
        print(f"    Type: {mixin.mixin_type}")
        print(f"    Methods: {mixin.methods_copied}")
        print(f"    Confidence: {mixin.confidence}")

    print("\nModule Mixins:")
    for var_name, classes in result.module_mixins.items():
        print(f"  {var_name}: {classes}")

    print("\nEffective Methods for Avatar:")
    methods = analyzer.get_effective_methods("Avatar", result.mixins)
    for method, (source, conf) in methods.items():
        print(f"  {method}: from {source} (confidence: {conf})")


if __name__ == "__main__":
    analyze_mixin_example()
