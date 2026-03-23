"""
PythonRAG - A Python code knowledge graph tool for AI coding assistants.

This package provides code analysis capabilities through MCP protocol,
supporting Python 2.7 and Python 3 code analysis.
"""

__version__ = "0.1.0"
__author__ = "PythonRAG Team"

from pythonrag.core.parser.ast_parser import ASTParser
from pythonrag.core.parser.version_detector import PythonVersion, detect_version
from pythonrag.core.graph.schema import GraphSchema
from pythonrag.storage.neo4j_client import Neo4jClient

__all__ = [
    "ASTParser",
    "PythonVersion",
    "detect_version",
    "GraphSchema",
    "Neo4jClient",
]
