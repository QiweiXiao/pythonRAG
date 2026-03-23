"""Tests for AST parser."""

import ast
from pathlib import Path

import pytest

from pythonrag.core.parser.ast_parser import (
    ASTParser,
    ClassInfo,
    FunctionInfo,
    ImportInfo,
    ParseResult,
)
from pythonrag.core.parser.version_detector import PythonVersion


class TestASTParser:
    """Tests for ASTParser."""

    def test_parse_simple_function(self) -> None:
        content = """
def hello(name: str) -> str:
    '''Say hello.'''
    return f"Hello, {name}!"
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.functions) == 1
        assert result.functions[0].name == "hello"
        assert result.functions[0].is_async is False
        assert result.functions[0].docstring == "Say hello."
        assert result.functions[0].returns == "str"

    def test_parse_async_function(self) -> None:
        content = """
async def fetch_data(url: str):
    await something()
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.functions) == 1
        assert result.functions[0].is_async is True

    def test_parse_class(self) -> None:
        content = """
class Person:
    '''A person class.'''
    
    def __init__(self, name: str):
        self.name = name
    
    def greet(self) -> str:
        return f"Hello, {self.name}"
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.classes) == 1
        cls = result.classes[0]
        assert cls.name == "Person"
        assert cls.docstring == "A person class."
        assert len(cls.methods) == 2
        assert cls.methods[0].name == "__init__"
        assert cls.methods[1].name == "greet"

    def test_parse_class_with_bases(self) -> None:
        content = """
class Child(Parent, Mixin):
    pass
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.classes) == 1
        cls = result.classes[0]
        assert "Parent" in cls.bases
        assert "Mixin" in cls.bases

    def test_parse_class_with_metaclass_py3(self) -> None:
        content = """
class Foo(metaclass=MyMeta):
    pass
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.classes) == 1
        cls = result.classes[0]
        assert cls.has_metaclass is True
        assert cls.metaclass == "MyMeta"

    def test_parse_class_with_metaclass_py2(self) -> None:
        content = """
class Foo:
    __metaclass__ = MyMeta
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.classes) == 1
        cls = result.classes[0]
        assert cls.has_metaclass is True
        assert cls.metaclass == "MyMeta"

    def test_parse_decorators(self) -> None:
        content = """
@decorator1
@decorator2(arg)
def decorated_function():
    pass

@classmethod_decorator
class DecoratedClass:
    @property
    def prop(self):
        return 1
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.functions) == 1
        assert "decorator1" in result.functions[0].decorators
        assert "decorator2" in result.functions[0].decorators

        assert len(result.classes) == 1
        assert "classmethod_decorator" in result.classes[0].decorators

    def test_parse_imports(self) -> None:
        content = """
import os
import sys as system
from typing import List, Dict
from . import local_module
from ..parent import something
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.imports) == 5

        imp_os = next(i for i in result.imports if i.module == "os")
        assert imp_os.is_from_import is False
        assert imp_os.alias is None

        imp_sys = next(i for i in result.imports if i.module == "sys")
        assert imp_sys.alias == "system"

        imp_typing = next(i for i in result.imports if i.module == "typing")
        assert imp_typing.is_from_import is True
        assert "List" in imp_typing.names
        assert "Dict" in imp_typing.names

        imp_local = next(i for i in result.imports if i.module == "")
        assert imp_local.is_from_import is True
        assert imp_local.level == 1

    def test_parse_module_docstring(self) -> None:
        content = '''
"""This is a module docstring."""

def func():
    pass
'''
        parser = ASTParser()
        result = parser.parse_content(content)

        assert result.module_docstring == "This is a module docstring."

    def test_parse_variables(self) -> None:
        content = """
MODULE_VAR = 42
TYPED_VAR: int = 100
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.variables) == 2
        assert any(v.name == "MODULE_VAR" for v in result.variables)
        typed_var = next(v for v in result.variables if v.name == "TYPED_VAR")
        assert typed_var.inferred_type == "int"

    def test_parse_syntax_error(self) -> None:
        content = """
def broken(
    # Missing closing paren
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.syntax_errors) > 0

    def test_parse_function_parameters(self) -> None:
        content = """
def func(a: int, b: str = "default", *args, **kwargs):
    pass
"""
        parser = ASTParser()
        result = parser.parse_content(content)

        assert len(result.functions) == 1
        func = result.functions[0]
        param_names = [p["name"] for p in func.parameters]
        assert "a" in param_names
        assert "b" in param_names

    def test_get_function_calls(self) -> None:
        content = """
def outer():
    inner()
    obj.method()
    module.function()
"""
        parser = ASTParser()
        tree = ast.parse(content)
        calls = parser.get_function_calls(tree)

        assert len(calls) == 3
        assert any(c["function"] == "inner" for c in calls)
        assert any(c["function"] == "method" for c in calls)
        assert any(c["function"] == "function" for c in calls)

    def test_qualified_name(self) -> None:
        content = """
class MyClass:
    def method(self):
        def nested():
            pass
"""
        parser = ASTParser()
        result = parser.parse_content(content, module_name="mymodule")

        cls = result.classes[0]
        assert "mymodule.MyClass" in cls.qualified_name

        method = cls.methods[0]
        assert "MyClass.method" in method.qualified_name
