"""
Integration tests for PythonRAG.

Tests the complete workflow from parsing to graph building and analysis.
"""
import os
import tempfile
from pathlib import Path

import pytest

from pythonrag.core.parser.version_detector import detect_version
from pythonrag.core.parser.ast_parser import ASTParser
from pythonrag.core.analysis.call_analyzer import CallAnalyzer
from pythonrag.core.analysis.heritage_analyzer import HeritageAnalyzer
from pythonrag.core.analysis.import_analyzer import ImportAnalyzer
from pythonrag.core.quality.analyzer import QualityAnalyzer
from pythonrag.core.quality.rules import (
    LongFunctionRule,
    MissingDocstringRule,
)


class TestParsingIntegration:
    """Test the complete parsing workflow."""

    def test_parse_python3_code_with_classes(self):
        """Test parsing Python 3 code with classes and methods."""
        code = '''
class Animal:
    """Base animal class."""
    
    def __init__(self, name: str):
        self.name = name
    
    def speak(self) -> str:
        raise NotImplementedError


class Dog(Animal):
    """Dog class."""
    
    def speak(self) -> str:
        return f"{self.name} says Woof!"
    
    def fetch(self, item: str) -> None:
        print(f"{self.name} fetches {item}")
'''
        version_info = detect_version(code)
        
        assert version_info.version.value.startswith("3")
        assert version_info.confidence > 0.5
        
        parser = ASTParser()
        result = parser.parse_content(code, "test")
        
        assert result is not None
        assert len(result.classes) == 2
        
        animal_class = next((c for c in result.classes if c.name == "Animal"), None)
        assert animal_class is not None
        assert len(animal_class.methods) == 2
        
        dog_class = next((c for c in result.classes if c.name == "Dog"), None)
        assert dog_class is not None
        assert "Animal" in dog_class.bases

    def test_parse_python2_code_with_metaclass(self):
        """Test parsing Python 2 code with metaclass."""
        code = '''
class Meta(type):
    def __new__(cls, name, bases, dct):
        dct['created_by_meta'] = True
        return super(Meta, cls).__new__(cls, name, bases, dct)


class Base:
    __metaclass__ = Meta
    
    def method(self):
        pass
'''
        version_info = detect_version(code)
        
        assert version_info.version.value.startswith("2")
        
        parser = ASTParser()
        result = parser.parse_content(code, "test")
        
        assert result is not None
        assert len(result.classes) == 2
        
        base_class = next((c for c in result.classes if c.name == "Base"), None)
        assert base_class is not None
        assert base_class.metaclass == "Meta"

    def test_parse_complex_imports(self):
        """Test parsing various import patterns."""
        code = '''
import os
import sys as system
from typing import List, Dict, Optional
from collections import defaultdict as dd
from . import local_module
from ..parent import something
'''
        parser = ASTParser()
        result = parser.parse_content(code, "test")
        
        assert result is not None
        assert len(result.imports) >= 5
        
        import_names = [imp.module for imp in result.imports]
        assert "os" in import_names
        assert "sys" in import_names
        assert "typing" in import_names


class TestAnalysisIntegration:
    """Test the analysis workflow."""

    def test_call_analysis_integration(self):
        """Test call analysis on parsed code."""
        code = '''
def helper():
    return 42

def process_data(data):
    result = helper()
    return result * 2

class Service:
    def __init__(self):
        self.data = []
    
    def add(self, item):
        self.data.append(item)
    
    def process(self):
        return process_data(self.data)
'''
        parser = ASTParser()
        result = parser.parse_content(code, "service")
        
        analyzer = CallAnalyzer()
        call_result = analyzer.analyze_parse_result(result)
        calls = call_result.calls
        
        assert len(calls) > 0
        
        process_calls = [c for c in calls if c.caller_name == "process"]
        assert len(process_calls) > 0
        
        call_targets = [c.callee_name for c in process_calls]
        assert "process_data" in call_targets

    def test_heritage_analysis_integration(self):
        """Test heritage analysis on parsed code."""
        code = '''
class Animal:
    def speak(self):
        pass

class Mammal(Animal):
    def nurse(self):
        pass

class Dog(Mammal):
    def speak(self):
        return "Woof!"

class Cat(Mammal):
    def speak(self):
        return "Meow!"
'''
        parser = ASTParser()
        result = parser.parse_content(code, "animals")
        
        analyzer = HeritageAnalyzer()
        heritage_result = analyzer.analyze_parse_result(result)
        heritage = heritage_result.relations
        
        assert len(heritage) > 0
        
        dog_heritage = next((h for h in heritage if h.child_name == "Dog"), None)
        assert dog_heritage is not None
        assert dog_heritage.parent_name == "Mammal"

    def test_import_analysis_integration(self):
        """Test import analysis on parsed code."""
        code = '''
import os
from typing import List, Dict
from collections import Counter

def process(items: List[str]) -> Dict[str, int]:
    return Counter(items)
'''
        parser = ASTParser()
        result = parser.parse_content(code, "processor")
        
        analyzer = ImportAnalyzer()
        import_result = analyzer.analyze_parse_result(result)
        imports = import_result.imports
        
        assert len(imports) > 0
        
        modules = [i.module for i in imports]
        assert "os" in modules
        assert "typing" in modules
        assert "collections" in modules


class TestQualityAnalysisIntegration:
    """Test quality analysis integration."""

    def test_full_quality_analysis(self):
        """Test complete quality analysis on code."""
        code = '''
class DataProcessor:
    """Process data efficiently."""
    
    def __init__(self, config):
        self.config = config
    
    def process(self, data):
        return data


def bad_function(a, b, c, d, e, f, g, h):
    x = 1
    y = 2
    z = 3
    unused = 42
    return a + b


def undocumented_function():
    return "no docs"
'''
        analyzer = QualityAnalyzer()
        result = analyzer.analyze_content(code)
        
        assert len(result.issues) > 0
        
        docstring_issues = [i for i in result.issues if i.rule_id == "missing_docstring"]
        assert len(docstring_issues) > 0

    def test_quality_score_calculation(self):
        """Test quality score calculation."""
        good_code = '''
"""Module docstring."""

def well_documented_function(x: int) -> int:
    """A well documented function.
    
    Args:
        x: Input value
        
    Returns:
        Doubled value
    """
    return x * 2


class GoodClass:
    """A good class."""
    
    def method(self):
        """A method."""
        pass
'''
        bad_code = '''
def bad():
    pass
    
def another_bad(a,b,c,d,e,f,g,h,i,j):
    return a
'''
        analyzer = QualityAnalyzer()
        analyzer.rules = [MissingDocstringRule()]
        
        good_result = analyzer.analyze_content(good_code)
        bad_result = analyzer.analyze_content(bad_code)
        
        assert good_result.score >= bad_result.score


class TestEndToEndWorkflow:
    """Test complete end-to-end workflows."""

    def test_analyze_sample_project(self):
        """Test analyzing a sample project structure."""
        with tempfile.TemporaryDirectory() as temp_dir:
            project_path = Path(temp_dir)
            
            (project_path / "__init__.py").write_text("")
            
            (project_path / "models.py").write_text('''
"""Data models."""

class User:
    """User model."""
    
    def __init__(self, name: str, email: str):
        self.name = name
        self.email = email
    
    def get_display_name(self) -> str:
        return f"{self.name} <{self.email}>"


class Admin(User):
    """Admin user."""
    
    def get_display_name(self) -> str:
        return f"[Admin] {self.name}"
''')
            
            (project_path / "services.py").write_text('''
"""Business services."""

from models import User, Admin


class UserService:
    """User service."""
    
    def __init__(self):
        self.users = []
    
    def create_user(self, name: str, email: str) -> User:
        user = User(name, email)
        self.users.append(user)
        return user
    
    def find_by_email(self, email: str) -> User | None:
        for user in self.users:
            if user.email == email:
                return user
        return None
''')
            
            (project_path / "main.py").write_text('''
"""Main entry point."""

from services import UserService


def main():
    service = UserService()
    user = service.create_user("Alice", "alice@example.com")
    print(user.get_display_name())


if __name__ == "__main__":
    main()
''')
            
            all_results = {}
            py_files = list(project_path.glob("*.py"))
            
            for py_file in py_files:
                if py_file.name == "__init__.py":
                    continue
                    
                code = py_file.read_text()
                
                version = detect_version(code)
                
                parser = ASTParser()
                result = parser.parse_content(code, py_file.stem)
                
                if result:
                    all_results[py_file.name] = {
                        "version": version.version.value,
                        "classes": len(result.classes),
                        "functions": len(result.functions),
                        "imports": len(result.imports),
                    }
            
            assert "models.py" in all_results
            assert all_results["models.py"]["classes"] == 2
            
            assert "services.py" in all_results
            assert all_results["services.py"]["classes"] == 1
            
            assert "main.py" in all_results
            assert all_results["main.py"]["functions"] >= 1

    def test_cross_file_analysis(self):
        """Test analysis that spans multiple files."""
        with tempfile.TemporaryDirectory() as temp_dir:
            project_path = Path(temp_dir)
            
            (project_path / "utils.py").write_text('''
def format_name(first: str, last: str) -> str:
    return f"{first} {last}"

def validate_email(email: str) -> bool:
    return "@" in email
''')
            
            (project_path / "handlers.py").write_text('''
from utils import format_name, validate_email

def handle_user(first: str, last: str, email: str) -> dict:
    name = format_name(first, last)
    if not validate_email(email):
        raise ValueError("Invalid email")
    return {"name": name, "email": email}
''')
            
            utils_code = (project_path / "utils.py").read_text()
            handlers_code = (project_path / "handlers.py").read_text()
            
            parser = ASTParser()
            
            utils_result = parser.parse_content(utils_code, "utils")
            handlers_result = parser.parse_content(handlers_code, "handlers")
            
            import_analyzer = ImportAnalyzer()
            import_result = import_analyzer.analyze_parse_result(handlers_result)
            handlers_imports = import_result.imports
            
            imported_modules = [i.module for i in handlers_imports]
            assert "utils" in imported_modules
            
            call_analyzer = CallAnalyzer()
            call_result = call_analyzer.analyze_parse_result(handlers_result)
            handlers_calls = call_result.calls
            
            call_targets = [c.callee_name for c in handlers_calls]
            assert "format_name" in call_targets
            assert "validate_email" in call_targets


class TestVersionCompatibility:
    """Test Python 2 and Python 3 compatibility."""

    def test_python2_patterns(self):
        """Test detection of Python 2 patterns."""
        python2_codes = [
            "print 'Hello'",
            "raise Exception, 'error'",
            "class NewStyle(object):\n    __metaclass__ = MyMeta",
        ]
        
        for code in python2_codes:
            result = detect_version(code)
            assert result.version.value.startswith("2"), f"Failed for: {code[:30]}..."

    def test_python3_patterns(self):
        """Test detection of Python 3 patterns."""
        python3_codes = [
            "print('Hello')",
            "async def fetch():\n    await something()",
            "def greet(name: str) -> str:\n    return f'Hello {name}'",
            "class Meta(metaclass=ABCMeta):\n    pass",
            "values = [x for x in range(10)]",
        ]
        
        for code in python3_codes:
            result = detect_version(code)
            assert result.version.value.startswith("3"), f"Failed for: {code[:30]}..."

    def test_mixed_codebase(self):
        """Test handling of mixed Python 2/3 codebase."""
        files = {
            "legacy.py": '''
class OldClass:
    __metaclass__ = OldMeta
    
    def method(self):
        print "old style"
''',
            "modern.py": '''
class NewClass(metaclass=NewMeta):
    def method(self) -> str:
        return "new style"
''',
        }
        
        parser = ASTParser()
        
        results = {}
        for filename, code in files.items():
            version = detect_version(code)
            parse_result = parser.parse_content(code, filename)
            results[filename] = {
                "version": version.version.value,
                "parsed": parse_result is not None,
            }
        
        assert results["legacy.py"]["version"].startswith("2")
        assert results["modern.py"]["version"].startswith("3")
        assert results["legacy.py"]["parsed"]
        assert results["modern.py"]["parsed"]


class TestErrorHandling:
    """Test error handling in the analysis pipeline."""

    def test_invalid_syntax_handling(self):
        """Test handling of invalid Python syntax."""
        invalid_code = '''
def broken(
    # Missing closing paren
'''
        
        parser = ASTParser()
        result = parser.parse_content(invalid_code, "broken")
        
        assert len(result.syntax_errors) > 0

    def test_empty_file_handling(self):
        """Test handling of empty files."""
        parser = ASTParser()
        result = parser.parse_content("", "empty")
        
        assert result is not None
        assert len(result.classes) == 0
        assert len(result.functions) == 0

    def test_nonexistent_file_handling(self):
        """Test handling of nonexistent files."""
        analyzer = QualityAnalyzer()
        
        result = analyzer.analyze_file(Path("/nonexistent/path/file.py"))
        
        assert len(result.issues) == 0

    def test_encoding_handling(self):
        """Test handling of different file encodings."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
            f.write('# -*- coding: utf-8 -*-\nmessage = "你好世界"\n')
            temp_path = Path(f.name)
        
        try:
            parser = ASTParser()
            result = parser.parse_file(temp_path)
            
            assert result is not None
        finally:
            os.unlink(temp_path)
