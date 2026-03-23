"""Tests for version detector."""

import pytest

from pythonrag.core.parser.version_detector import (
    PythonVersion,
    VersionInfo,
    detect_version,
    get_minimum_version,
    max_version,
)


class TestDetectVersion:
    """Tests for detect_version function."""

    def test_detect_python2_print_statement(self) -> None:
        content = 'print "Hello, World!"'
        result = detect_version(content)
        assert result.version == PythonVersion.V2_7
        assert "print statement" in result.indicators

    def test_detect_python2_raw_input(self) -> None:
        content = "name = raw_input('Enter name: ')"
        result = detect_version(content)
        assert result.version == PythonVersion.V2_7

    def test_detect_python2_metaclass(self) -> None:
        content = """
class Foo:
    __metaclass__ = MyMeta
"""
        result = detect_version(content)
        assert result.version == PythonVersion.V2_7
        assert "__metaclass__ assignment" in result.indicators

    def test_detect_python3_print_function(self) -> None:
        content = 'print("Hello, World!")'
        result = detect_version(content)
        assert result.version == PythonVersion.V3_10
        assert "print function" in result.indicators

    def test_detect_python3_fstring(self) -> None:
        content = 'name = f"Hello, {user}"'
        result = detect_version(content)
        assert result.version == PythonVersion.V3_10
        assert "f-string" in result.indicators

    def test_detect_python3_async(self) -> None:
        content = """
async def fetch():
    await something()
"""
        result = detect_version(content)
        assert result.version == PythonVersion.V3_10
        assert "async function" in result.indicators

    def test_detect_python3_metaclass_keyword(self) -> None:
        content = """
class Foo(metaclass=MyMeta):
    pass
"""
        result = detect_version(content)
        assert result.version == PythonVersion.V3_10
        assert "metaclass keyword" in result.indicators

    def test_detect_no_indicators(self) -> None:
        content = """
def hello():
    return 42
"""
        result = detect_version(content)
        assert result.version == PythonVersion.V3_10
        assert result.confidence == 0.5

    def test_detect_python2_except_syntax(self) -> None:
        content = """
try:
    do_something()
except Exception, e:
    pass
"""
        result = detect_version(content)
        assert result.version == PythonVersion.V2_7

    def test_detect_python3_except_as(self) -> None:
        content = """
try:
    do_something()
except Exception as e:
    pass
"""
        result = detect_version(content)
        assert result.version == PythonVersion.V3_10
        assert "except as syntax" in result.indicators


class TestPythonVersion:
    """Tests for PythonVersion enum."""

    def test_is_python2(self) -> None:
        assert PythonVersion.V2_7.is_python2
        assert not PythonVersion.V3_10.is_python2

    def test_is_python3(self) -> None:
        assert PythonVersion.V3_10.is_python3
        assert not PythonVersion.V2_7.is_python3
        assert not PythonVersion.UNKNOWN.is_python3


class TestGetMinimumVersion:
    """Tests for get_minimum_version function."""

    def test_match_statement_requires_310(self) -> None:
        content = """
match value:
    case 1:
        print("one")
"""
        result = get_minimum_version(content)
        assert result == PythonVersion.V3_10

    def test_basic_code_requires_36(self) -> None:
        content = """
def hello():
    return 42
"""
        result = get_minimum_version(content)
        assert result == PythonVersion.V3_6


class TestMaxVersion:
    """Tests for max_version function."""

    def test_max_version(self) -> None:
        assert max_version(PythonVersion.V3_6, PythonVersion.V3_10) == PythonVersion.V3_10
        assert max_version(PythonVersion.V3_10, PythonVersion.V3_6) == PythonVersion.V3_10
