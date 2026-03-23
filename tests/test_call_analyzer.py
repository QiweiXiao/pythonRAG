"""Tests for call analyzer."""

from pathlib import Path

import pytest

from pythonrag.core.analysis.call_analyzer import (
    CallAnalyzer,
    CallRelation,
    CallAnalysisResult,
)


class TestCallAnalyzer:
    """Tests for CallAnalyzer."""

    def test_analyze_simple_function_call(self) -> None:
        content = """
def foo():
    bar()

def bar():
    pass
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.calls) == 1
        call = result.calls[0]
        assert call.caller_name == "foo"
        assert call.callee_name == "bar"
        assert call.call_type == "direct"

    def test_analyze_method_call(self) -> None:
        content = """
class MyClass:
    def method_a(self):
        self.method_b()
    
    def method_b(self):
        pass
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.calls) == 1
        call = result.calls[0]
        assert call.call_type == "method"
        assert call.callee_name == "method_b"

    def test_analyze_chained_call(self) -> None:
        content = """
def process():
    obj.attr.method()
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.calls) == 1
        call = result.calls[0]
        assert call.call_type == "attribute"
        assert call.callee_name == "method"

    def test_analyze_class_method_call(self) -> None:
        content = """
class Service:
    @staticmethod
    def static_method():
        pass

def caller():
    Service.static_method()
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.calls) == 1
        call = result.calls[0]
        assert call.call_type == "attribute"

    def test_analyze_imported_function_call(self) -> None:
        content = """
from utils import helper

def main():
    helper()
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.calls) == 1
        call = result.calls[0]
        assert call.callee_name == "helper"

    def test_analyze_multiple_calls(self) -> None:
        content = """
def func():
    a()
    b()
    c()
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.calls) == 3
        names = [c.callee_name for c in result.calls]
        assert "a" in names
        assert "b" in names
        assert "c" in names

    def test_analyze_nested_calls(self) -> None:
        content = """
def outer():
    inner()

def inner():
    deepest()

def deepest():
    pass
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.calls) == 2
        outer_calls = [c for c in result.calls if c.caller_name == "outer"]
        inner_calls = [c for c in result.calls if c.caller_name == "inner"]

        assert len(outer_calls) == 1
        assert outer_calls[0].callee_name == "inner"
        assert len(inner_calls) == 1
        assert inner_calls[0].callee_name == "deepest"

    def test_confidence_scores(self) -> None:
        content = """
def direct_call():
    foo()

def method_call():
    self.bar()

def dynamic_call():
    get_func()()
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)

        direct = next(c for c in result.calls if c.callee_name == "foo")
        method = next(c for c in result.calls if c.callee_name == "bar")

        assert direct.confidence > method.confidence

    def test_get_call_graph(self) -> None:
        content = """
def a():
    b()
    c()

def b():
    c()

def c():
    pass
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)
        graph = analyzer.get_call_graph(result.calls)

        assert "<module>.a" in graph
        assert "<module>.b" in graph["<module>.a"]
        assert "<module>.c" in graph["<module>.a"]

    def test_analyze_async_function(self) -> None:
        content = """
async def async_func():
    await other_async()

async def other_async():
    pass
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.calls) == 1
        call = result.calls[0]
        assert call.callee_name == "other_async"

    def test_builtin_call_ignored(self) -> None:
        content = """
def func():
    print("hello")
    len([1, 2, 3])
"""
        analyzer = CallAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.calls) == 2
        names = [c.callee_name for c in result.calls]
        assert "print" in names
        assert "len" in names
