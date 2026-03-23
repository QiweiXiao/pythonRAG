"""
Tests for code quality rules and analyzer.
"""
import ast
from pathlib import Path

import pytest

from pythonrag.core.quality.rules import (
    Issue,
    IssueType,
    Severity,
    Rule,
    LongFunctionRule,
    ComplexFunctionRule,
    UnusedVariableRule,
    HardcodedSecretRule,
    MissingDocstringRule,
    NamingConventionRule,
    LongClassRule,
    TooManyParametersRule,
    DEFAULT_RULES,
)
from pythonrag.core.quality.analyzer import (
    QualityAnalyzer,
    QualityAnalysisResult,
)


class TestSeverity:
    """Tests for Severity enum."""

    def test_severity_values(self):
        assert Severity.ERROR.value == "error"
        assert Severity.WARNING.value == "warning"
        assert Severity.INFO.value == "info"
        assert Severity.HINT.value == "hint"


class TestIssueType:
    """Tests for IssueType enum."""

    def test_issue_type_values(self):
        assert IssueType.COMPLEXITY.value == "complexity"
        assert IssueType.LONG_FUNCTION.value == "long_function"
        assert IssueType.MISSING_DOCSTRING.value == "missing_docstring"


class TestIssue:
    """Tests for Issue dataclass."""

    def test_issue_creation(self):
        issue = Issue(
            rule_id="test_rule",
            issue_type=IssueType.COMPLEXITY,
            severity=Severity.WARNING,
            message="Test issue",
            line=10,
            file_path="test.py",
        )
        
        assert issue.rule_id == "test_rule"
        assert issue.issue_type == IssueType.COMPLEXITY
        assert issue.severity == Severity.WARNING
        assert issue.message == "Test issue"
        assert issue.line == 10
        assert issue.file_path == "test.py"
        assert issue.end_line is None
        assert issue.function_name is None
        assert issue.class_name is None
        assert issue.metadata == {}

    def test_issue_with_all_fields(self):
        issue = Issue(
            rule_id="test_rule",
            issue_type=IssueType.LONG_FUNCTION,
            severity=Severity.ERROR,
            message="Function too long",
            line=10,
            file_path="test.py",
            end_line=50,
            function_name="my_function",
            class_name="MyClass",
            metadata={"lines": 40},
        )
        
        assert issue.end_line == 50
        assert issue.function_name == "my_function"
        assert issue.class_name == "MyClass"
        assert issue.metadata["lines"] == 40


class TestRules:
    """Tests for individual quality rules."""

    def test_long_function_rule(self):
        code = '''
def short_function():
    pass

def long_function():
    """A long function."""
    a = 1
    b = 2
    c = 3
    d = 4
    e = 5
    f = 6
    g = 7
    h = 8
    i = 9
    j = 10
    k = 11
    l = 12
    m = 13
    n = 14
    o = 15
    p = 16
    q = 17
    r = 18
    s = 19
    t = 20
    return a
'''
        tree = ast.parse(code)
        rule = LongFunctionRule(max_lines=10)
        issues = rule.check(tree, "test.py")
        
        long_func_issues = [i for i in issues if "long_function" in i.rule_id]
        assert len(long_func_issues) >= 1

    def test_complex_function_rule(self):
        code = '''
def simple_function():
    return 1

def complex_function(x):
    if x > 0:
        if x > 10:
            if x > 20:
                return 3
            return 2
        return 1
    return 0
'''
        tree = ast.parse(code)
        rule = ComplexFunctionRule(max_complexity=3)
        issues = rule.check(tree, "test.py")
        
        assert len(issues) >= 1

    def test_missing_docstring_rule(self):
        code = '''
def documented_function():
    """This has a docstring."""
    pass

def undocumented_function():
    pass
'''
        tree = ast.parse(code)
        rule = MissingDocstringRule()
        issues = rule.check(tree, "test.py")
        
        assert len(issues) >= 1
        assert any("undocumented_function" in i.message for i in issues)

    def test_too_many_parameters_rule(self):
        code = '''
def few_params(a, b, c):
    pass

def many_params(a, b, c, d, e, f, g, h, i, j):
    pass
'''
        tree = ast.parse(code)
        rule = TooManyParametersRule(max_params=5)
        issues = rule.check(tree, "test.py")
        
        assert len(issues) >= 1

    def test_long_class_rule(self):
        code = '''
class ShortClass:
    pass

class LongClass:
    def method1(self): pass
    def method2(self): pass
    def method3(self): pass
    def method4(self): pass
    def method5(self): pass
    def method6(self): pass
    def method7(self): pass
    def method8(self): pass
    def method9(self): pass
    def method10(self): pass
    def method11(self): pass
    def method12(self): pass
    def method13(self): pass
    def method14(self): pass
    def method15(self): pass
'''
        tree = ast.parse(code)
        rule = LongClassRule(max_lines=10)
        issues = rule.check(tree, "test.py")
        
        assert len(issues) >= 1


class TestQualityAnalyzer:
    """Tests for QualityAnalyzer."""

    def test_analyze_code_with_issues(self):
        code = '''
def undocumented():
    password = "secret123"
    return password
'''
        analyzer = QualityAnalyzer()
        result = analyzer.analyze_content(code)
        
        assert isinstance(result, QualityAnalysisResult)
        assert len(result.issues) >= 1

    def test_analyze_clean_code(self):
        code = '''
"""A clean module."""

def documented_function(x: int) -> int:
    """A documented function.
    
    Args:
        x: Input value
        
    Returns:
        Doubled value
    """
    return x * 2
'''
        analyzer = QualityAnalyzer()
        analyzer.rules = [MissingDocstringRule()]
        result = analyzer.analyze_content(code)
        
        assert result.score == 100.0

    def test_score_decreases_with_issues(self):
        code = '''
def bad():
    pass
'''
        analyzer = QualityAnalyzer()
        analyzer.rules = [MissingDocstringRule()]
        result = analyzer.analyze_content(code)
        
        assert result.score < 100.0

    def test_severity_filtering(self):
        code = '''
def undocumented():
    pass
'''
        analyzer = QualityAnalyzer(enabled_severities={Severity.ERROR})
        analyzer.rules = [MissingDocstringRule()]
        result = analyzer.analyze_content(code)
        
        assert len(result.issues) == 0

    def test_custom_rules(self):
        code = '''
def test():
    pass
'''
        custom_rule = MissingDocstringRule()
        analyzer = QualityAnalyzer(rules=[custom_rule])
        result = analyzer.analyze_content(code)
        
        assert len(result.issues) >= 1

    def test_default_rules(self):
        assert len(DEFAULT_RULES) == 8
        rule_ids = [r.rule_id for r in DEFAULT_RULES]
        assert "long_function" in rule_ids
        assert "complexity" in rule_ids
        assert "missing_docstring" in rule_ids


class TestQualityAnalysisResult:
    """Tests for QualityAnalysisResult."""

    def test_result_creation(self):
        result = QualityAnalysisResult(file_path=Path("test.py"))
        
        assert result.file_path == Path("test.py")
        assert result.issues == []
        assert result.score == 100.0
        assert result.error_count == 0
        assert result.warning_count == 0

    def test_result_with_issues(self):
        issues = [
            Issue(
                rule_id="test",
                issue_type=IssueType.COMPLEXITY,
                severity=Severity.WARNING,
                message="Test",
                line=1,
                file_path="test.py",
            )
        ]
        result = QualityAnalysisResult(
            file_path=Path("test.py"),
            issues=issues,
            warning_count=1,
        )
        
        assert len(result.issues) == 1
        assert result.warning_count == 1
