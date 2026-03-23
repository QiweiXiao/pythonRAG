"""Tests for import analyzer."""

from pathlib import Path
import tempfile

import pytest

from pythonrag.core.analysis.import_analyzer import (
    ImportAnalyzer,
    ImportRelation,
    ImportAnalysisResult,
)


class TestImportAnalyzer:
    """Tests for ImportAnalyzer."""

    def test_analyze_simple_import(self) -> None:
        content = """
import os
import sys
"""
        analyzer = ImportAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.imports) == 2
        modules = [i.module for i in result.imports]
        assert "os" in modules
        assert "sys" in modules

    def test_analyze_import_with_alias(self) -> None:
        content = """
import numpy as np
import pandas as pd
"""
        analyzer = ImportAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.imports) == 2
        np_import = next(i for i in result.imports if i.module == "numpy")
        assert np_import.alias == "np"

    def test_analyze_from_import(self) -> None:
        content = """
from typing import List, Dict, Optional
from os import path
"""
        analyzer = ImportAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.imports) == 2
        typing_import = next(i for i in result.imports if i.module == "typing")
        assert typing_import.is_from_import
        assert "List" in typing_import.imported_names
        assert "Dict" in typing_import.imported_names

    def test_analyze_relative_import(self) -> None:
        content = """
from . import module
from ..package import func
from .submodule import Class
"""
        analyzer = ImportAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.imports) == 3
        for imp in result.imports:
            assert imp.level > 0

    def test_detect_stdlib(self) -> None:
        content = """
import os
import sys
from typing import List
from collections import defaultdict
"""
        analyzer = ImportAnalyzer()
        result = analyzer.analyze_content(content)

        for imp in result.imports:
            assert imp.is_stdlib

    def test_detect_third_party(self) -> None:
        content = """
import numpy
import pandas
import requests
"""
        analyzer = ImportAnalyzer()
        result = analyzer.analyze_content(content)

        for imp in result.imports:
            assert imp.is_third_party
            assert not imp.is_stdlib
            assert not imp.is_local

    def test_resolve_relative_import(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            pkg = root / "mypackage"
            pkg.mkdir()
            (pkg / "__init__.py").write_text("")

            sub = pkg / "submodule"
            sub.mkdir()
            (sub / "__init__.py").write_text("")
            (sub / "helper.py").write_text("# helper")

            content = """
from . import helper
from .. import something
"""
            analyzer = ImportAnalyzer(project_root=root)
            result = analyzer.analyze_content(content)

            assert len(result.imports) == 2

    def test_build_import_graph(self) -> None:
        content1 = """
import os
from typing import List
"""
        content2 = """
import sys
from typing import Dict
"""
        analyzer = ImportAnalyzer()

        result1 = analyzer.analyze_content(content1, "module1")
        result2 = analyzer.analyze_content(content2, "module2")

        graph = analyzer.build_import_graph([result1, result2])

        assert "<string>" in graph

    def test_detect_circular_imports(self) -> None:
        import_graph = {
            "a.py": {"b.py"},
            "b.py": {"c.py"},
            "c.py": {"a.py"},
        }

        analyzer = ImportAnalyzer()
        circular = analyzer.detect_circular_imports(import_graph)

        assert len(circular) >= 1

    def test_import_order(self) -> None:
        import_graph = {
            "a.py": set(),
            "b.py": {"a.py"},
            "c.py": {"b.py"},
        }

        analyzer = ImportAnalyzer()
        order = analyzer.get_import_order(import_graph)

        assert order.index("a.py") < order.index("b.py")
        assert order.index("b.py") < order.index("c.py")

    def test_get_module_dependencies(self) -> None:
        import_graph = {
            "main.py": {"utils.py", "config.py"},
            "utils.py": {"helpers.py"},
            "helpers.py": set(),
            "config.py": set(),
        }

        analyzer = ImportAnalyzer()
        deps = analyzer.get_module_dependencies("main.py", import_graph)

        assert "utils.py" in deps
        assert "config.py" in deps
        assert "helpers.py" in deps

    def test_confidence_scores(self) -> None:
        content = """
import os
import unknown_module
from . import local_module
"""
        analyzer = ImportAnalyzer()
        result = analyzer.analyze_content(content)

        os_import = next(i for i in result.imports if i.module == "os")
        assert os_import.confidence == 1.0

        unknown_import = next(i for i in result.imports if i.module == "unknown_module")
        assert unknown_import.confidence < 1.0

    def test_multiline_import(self) -> None:
        content = """
from typing import (
    List,
    Dict,
    Optional,
    Union,
)
"""
        analyzer = ImportAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.imports) == 1
        imp = result.imports[0]
        assert "List" in imp.imported_names
        assert "Dict" in imp.imported_names
        assert "Optional" in imp.imported_names
        assert "Union" in imp.imported_names

    def test_star_import(self) -> None:
        content = """
from module import *
"""
        analyzer = ImportAnalyzer()
        result = analyzer.analyze_content(content)

        assert len(result.imports) == 1
        imp = result.imports[0]
        assert imp.is_from_import
        assert "*" in imp.imported_names
