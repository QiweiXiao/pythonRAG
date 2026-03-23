"""Tests for heritage analyzer."""

from pathlib import Path

import pytest

from pythonrag.core.analysis.heritage_analyzer import (
    HeritageAnalyzer,
    HeritageRelation,
    HeritageAnalysisResult,
    HeritageType,
)


class TestHeritageAnalyzer:
    """Tests for HeritageAnalyzer."""

    def test_analyze_simple_inheritance(self) -> None:
        content = """
class Parent:
    pass

class Child(Parent):
    pass
"""
        analyzer = HeritageAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.relations) == 1
        rel = result.relations[0]
        assert rel.child_name == "Child"
        assert rel.parent_name == "Parent"
        assert rel.heritage_type == HeritageType.EXTENDS

    def test_analyze_multiple_inheritance(self) -> None:
        content = """
class A:
    pass

class B:
    pass

class C(A, B):
    pass
"""
        analyzer = HeritageAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.relations) == 2
        parents = [r.parent_name for r in result.relations]
        assert "A" in parents
        assert "B" in parents

    def test_analyze_metaclass_py3(self) -> None:
        content = """
class MyMeta(type):
    pass

class Foo(metaclass=MyMeta):
    pass
"""
        analyzer = HeritageAnalyzer()
        result = analyzer.analyze_content(content)

        metaclass_rels = [r for r in result.relations if r.heritage_type == HeritageType.USES_METACLASS]
        assert len(metaclass_rels) == 1
        assert metaclass_rels[0].parent_name == "MyMeta"

    def test_analyze_interface_detection(self) -> None:
        content = """
from abc import ABC

class MyInterface(ABC):
    pass

class Implementation(MyInterface):
    pass
"""
        analyzer = HeritageAnalyzer()
        result = analyzer.analyze_content(content)

        impl_rel = next(r for r in result.relations if r.child_name == "Implementation")
        assert impl_rel.heritage_type == HeritageType.IMPLEMENTS

    def test_analyze_deep_inheritance(self) -> None:
        content = """
class A:
    pass

class B(A):
    pass

class C(B):
    pass
"""
        analyzer = HeritageAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.relations) == 2
        b_rel = next(r for r in result.relations if r.child_name == "B")
        c_rel = next(r for r in result.relations if r.child_name == "C")
        assert b_rel.parent_name == "A"
        assert c_rel.parent_name == "B"

    def test_build_class_hierarchy(self) -> None:
        content = """
class A:
    pass

class B(A):
    pass

class C(A):
    pass

class D(B):
    pass
"""
        analyzer = HeritageAnalyzer()
        result = analyzer.analyze_content(content)

        hierarchy = result.class_hierarchy
        assert "<module>.B" in hierarchy
        assert "<module>.A" in hierarchy["<module>.B"]
        assert "<module>.C" in hierarchy
        assert "<module>.A" in hierarchy["<module>.C"]

    def test_get_all_ancestors(self) -> None:
        hierarchy = {
            "C": ["B"],
            "B": ["A"],
            "A": [],
        }

        analyzer = HeritageAnalyzer()
        ancestors = analyzer.get_all_ancestors("C", hierarchy)

        assert "B" in ancestors
        assert "A" in ancestors

    def test_get_all_descendants(self) -> None:
        hierarchy = {
            "C": ["B"],
            "B": ["A"],
            "A": [],
        }

        analyzer = HeritageAnalyzer()
        descendants = analyzer.get_all_descendants("A", hierarchy)

        assert "B" in descendants
        assert "C" in descendants

    def test_mro_calculation(self) -> None:
        hierarchy = {
            "C": ["B"],
            "B": ["A"],
            "A": [],
        }

        analyzer = HeritageAnalyzer()
        mro = analyzer.get_method_resolution_order("C", hierarchy)

        assert mro[0] == "C"
        assert "A" in mro
        assert "B" in mro

    def test_builtin_base_ignored(self) -> None:
        content = """
class MyClass(object):
    pass
"""
        analyzer = HeritageAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.relations) == 0

    def test_confidence_scores(self) -> None:
        content = """
class KnownParent:
    pass

class Child(KnownParent):
    pass
"""
        analyzer = HeritageAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.relations) == 1
        rel = result.relations[0]
        assert rel.confidence >= 0.9

    def test_qualified_names(self) -> None:
        content = """
class Outer:
    class Inner:
        pass
"""
        analyzer = HeritageAnalyzer()
        result = analyzer.analyze_content(content)

        for rel in result.relations:
            assert "." in rel.child_qualified_name or rel.child_name == "Outer"
