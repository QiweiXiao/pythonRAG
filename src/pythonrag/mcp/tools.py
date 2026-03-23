"""MCP tools for PythonRAG."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from mcp.types import Tool, TextContent

from pythonrag.core.analysis import (
    AnalysisPipeline,
    CommunityDetector,
    FlowTracer,
    ImpactAnalyzer,
)
from pythonrag.core.quality import QualityAnalyzer
from pythonrag.core.search import HybridSearchEngine
from pythonrag.storage.neo4j_client import Neo4jClient
from pythonrag.storage.repo_manager import RepoManager

logger = logging.getLogger(__name__)


class MCPTools:
    """MCP tools for PythonRAG."""

    def __init__(
        self,
        neo4j_client: Neo4jClient,
        repo_manager: RepoManager,
    ) -> None:
        self._client = neo4j_client
        self._repo_manager = repo_manager
        self._search_engine: HybridSearchEngine | None = None
        self._quality_analyzer = QualityAnalyzer()

    def get_tool_definitions(self) -> list[Tool]:
        """Get all tool definitions."""
        return [
            Tool(
                name="list_repos",
                description="List all analyzed repositories",
                inputSchema={
                    "type": "object",
                    "properties": {},
                },
            ),
            Tool(
                name="analyze_repo",
                description="Analyze a Python repository and build the knowledge graph",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Path to the repository root",
                        },
                        "name": {
                            "type": "string",
                            "description": "Optional repository name",
                        },
                    },
                    "required": ["path"],
                },
            ),
            Tool(
                name="search_code",
                description="Search for code using hybrid search (keyword + semantic)",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query",
                        },
                        "top_k": {
                            "type": "integer",
                            "description": "Number of results to return",
                            "default": 10,
                        },
                    },
                    "required": ["query"],
                },
            ),
            Tool(
                name="get_call_graph",
                description="Get the call graph for a function",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "function_name": {
                            "type": "string",
                            "description": "Function name or qualified name",
                        },
                        "depth": {
                            "type": "integer",
                            "description": "Maximum depth to traverse",
                            "default": 3,
                        },
                    },
                    "required": ["function_name"],
                },
            ),
            Tool(
                name="get_class_hierarchy",
                description="Get the class hierarchy (inheritance tree) for a class",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "class_name": {
                            "type": "string",
                            "description": "Class name or qualified name",
                        },
                    },
                    "required": ["class_name"],
                },
            ),
            Tool(
                name="get_metaclass_info",
                description="Get metaclass information for a class",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "class_name": {
                            "type": "string",
                            "description": "Class name or qualified name",
                        },
                    },
                    "required": ["class_name"],
                },
            ),
            Tool(
                name="find_community",
                description="Find the community that a function or class belongs to",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Function or class name",
                        },
                    },
                    "required": ["name"],
                },
            ),
            Tool(
                name="trace_execution",
                description="Trace execution flow from an entry point",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "entry_point": {
                            "type": "string",
                            "description": "Entry point function name",
                        },
                        "max_depth": {
                            "type": "integer",
                            "description": "Maximum depth to trace",
                            "default": 10,
                        },
                    },
                    "required": ["entry_point"],
                },
            ),
            Tool(
                name="analyze_impact",
                description="Analyze the impact of changes to specific functions",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "function_names": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of function names that changed",
                        },
                    },
                    "required": ["function_names"],
                },
            ),
            Tool(
                name="check_quality",
                description="Check code quality for a file or directory",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Path to file or directory",
                        },
                    },
                    "required": ["path"],
                },
            ),
            Tool(
                name="get_context",
                description="Get code context for a query (for AI assistants)",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Query describing what context is needed",
                        },
                        "max_tokens": {
                            "type": "integer",
                            "description": "Maximum tokens in response",
                            "default": 4000,
                        },
                    },
                    "required": ["query"],
                },
            ),
        ]

    async def list_repos(self, arguments: dict[str, Any]) -> list[TextContent]:
        """List all analyzed repositories."""
        repos = self._repo_manager.list_repos()

        if not repos:
            return [TextContent(
                type="text",
                text="No repositories analyzed yet. Use 'analyze_repo' to analyze a repository.",
            )]

        lines = ["# Analyzed Repositories\n"]
        for repo in repos:
            lines.append(f"- **{repo['name']}** ({repo['path']})")
            lines.append(f"  - Files: {repo.get('file_count', 'N/A')}")
            lines.append(f"  - Classes: {repo.get('class_count', 'N/A')}")
            lines.append(f"  - Functions: {repo.get('function_count', 'N/A')}")

        return [TextContent(type="text", text="\n".join(lines))]

    async def analyze_repo(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Analyze a repository."""
        path = Path(arguments["path"])
        name = arguments.get("name", path.name)

        if not path.exists():
            return [TextContent(type="text", text=f"Error: Path does not exist: {path}")]

        pipeline = AnalysisPipeline(neo4j_client=self._client)
        result = pipeline.analyze_repository(path, name)

        self._repo_manager.register_repo(
            name=name,
            path=str(path),
            metadata={
                "file_count": result.total_files,
                "class_count": result.total_classes,
                "function_count": result.total_functions,
            },
        )

        lines = [
            f"# Analysis Complete: {name}",
            "",
            f"- **Files**: {result.total_files}",
            f"- **Classes**: {result.total_classes}",
            f"- **Functions**: {result.total_functions}",
            f"- **Variables**: {result.total_variables}",
            f"- **Calls**: {result.total_calls}",
            f"- **Inheritance**: {result.total_inheritance}",
            f"- **Imports**: {result.total_imports}",
        ]

        if result.errors:
            lines.append(f"\n## Errors ({len(result.errors)})")
            for error in result.errors[:5]:
                lines.append(f"- {error}")

        return [TextContent(type="text", text="\n".join(lines))]

    async def search_code(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Search for code."""
        query = arguments["query"]
        top_k = arguments.get("top_k", 10)

        if not self._search_engine:
            return [TextContent(type="text", text="Search engine not initialized. Please analyze a repository first.")]

        results = self._search_engine.search(query, top_k)

        if not results:
            return [TextContent(type="text", text="No results found.")]

        lines = [f"# Search Results for '{query}'\n"]
        for i, result in enumerate(results, 1):
            lines.append(f"## {i}. {result.doc_id}")
            lines.append(f"Score: {result.score:.3f}")
            lines.append(f"```python\n{result.content[:500]}...\n```")
            lines.append("")

        return [TextContent(type="text", text="\n".join(lines))]

    async def get_call_graph(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Get call graph for a function."""
        function_name = arguments["function_name"]
        depth = arguments.get("depth", 3)

        graph = self._client.get_call_graph(function_name, depth)

        lines = [f"# Call Graph for '{function_name}'\n"]
        lines.append("```mermaid")
        lines.append("graph TD")

        for node in graph.get("nodes", []):
            name = node.get("name", node.get("id"))
            lines.append(f"    {node['id']}[\"{name}\"]")

        for edge in graph.get("edges", []):
            lines.append(f"    {edge['from']} --> {edge['to']}")

        lines.append("```")

        return [TextContent(type="text", text="\n".join(lines))]

    async def get_class_hierarchy(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Get class hierarchy."""
        class_name = arguments["class_name"]

        hierarchy = self._client.get_class_hierarchy(class_name)

        lines = [f"# Class Hierarchy for '{class_name}'\n"]

        if hierarchy.get("parent"):
            lines.append(f"**Parent**: {hierarchy['parent']['name']}")

        if hierarchy.get("metaclass"):
            lines.append(f"**Metaclass**: {hierarchy['metaclass']['name']}")

        if hierarchy.get("children"):
            lines.append("\n**Children:**")
            for child in hierarchy["children"]:
                lines.append(f"- {child['name']}")

        return [TextContent(type="text", text="\n".join(lines))]

    async def get_metaclass_info(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Get metaclass information."""
        class_name = arguments["class_name"]

        query = """
        MATCH (c:Class)
        WHERE c.name = $name OR c.qualified_name = $name
        RETURN c.name as name, c.has_metaclass as has_metaclass, c.metaclass as metaclass
        """
        result = self._client.run_query_single(query, {"name": class_name})

        if not result:
            return [TextContent(type="text", text=f"Class '{class_name}' not found.")]

        lines = [f"# Metaclass Info for '{result['name']}'\n"]

        if result.get("has_metaclass"):
            lines.append(f"**Has Metaclass**: Yes")
            lines.append(f"**Metaclass**: {result.get('metaclass', 'Unknown')}")
        else:
            lines.append("**Has Metaclass**: No")

        return [TextContent(type="text", text="\n".join(lines))]

    async def find_community(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Find community for a code element."""
        name = arguments["name"]

        detector = CommunityDetector(self._client)
        query = """
        MATCH (n)
        WHERE n.name = $name OR n.qualified_name = $name
        RETURN n.id as id, labels(n)[0] as type
        LIMIT 1
        """
        node_result = self._client.run_query_single(query, {"name": name})

        if not node_result:
            return [TextContent(type="text", text=f"'{name}' not found.")]

        community = detector.get_community_for_node(node_result["id"])

        if not community:
            return [TextContent(type="text", text=f"'{name}' is not part of any community.")]

        lines = [
            f"# Community: {community.name}\n",
            f"**Description**: {community.description}",
            f"**Members**: {community.member_count}",
            f"**Cohesion**: {community.cohesion_score:.2f}",
        ]

        members = detector.get_community_members(community.id)
        lines.append("\n**Members:**")
        for member in members[:10]:
            lines.append(f"- {member['type']}: {member['name']}")

        return [TextContent(type="text", text="\n".join(lines))]

    async def trace_execution(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Trace execution flow."""
        entry_point = arguments["entry_point"]
        max_depth = arguments.get("max_depth", 10)

        tracer = FlowTracer(self._client)

        query = """
        MATCH (f:Function)
        WHERE f.name = $name OR f.qualified_name = $name
        RETURN f.id as id, f.name as name, f.qualified_name as qualified_name
        LIMIT 1
        """
        entry_result = self._client.run_query_single(query, {"name": entry_point})

        if not entry_result:
            return [TextContent(type="text", text=f"Entry point '{entry_point}' not found.")]

        from pythonrag.core.analysis.flow_tracer import EntryPoint
        entry = EntryPoint(
            function_id=entry_result["id"],
            function_name=entry_result["name"],
            qualified_name=entry_result["qualified_name"],
            entry_type="custom",
        )

        flow = tracer.trace_flow(entry, max_depth=max_depth)

        lines = [
            f"# Execution Flow from '{entry_point}'\n",
            f"**Total Functions**: {flow.total_functions}",
            f"**Max Depth**: {flow.total_depth}",
            "",
            "## Flow Steps\n",
        ]

        for step in flow.steps:
            indent = "  " * step.depth
            lines.append(f"{indent}- {step.qualified_name} (depth: {step.depth})")

        return [TextContent(type="text", text="\n".join(lines))]

    async def analyze_impact(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Analyze change impact."""
        function_names = arguments["function_names"]

        query = """
        MATCH (f:Function)
        WHERE f.name IN $names OR f.qualified_name IN $names
        RETURN f.id as id
        """
        results = self._client.run_query(query, {"names": function_names})
        function_ids = [r["id"] for r in results]

        if not function_ids:
            return [TextContent(type="text", text="No matching functions found.")]

        analyzer = ImpactAnalyzer(self._client)
        report = analyzer.analyze_change_impact(function_ids)

        lines = [
            "# Impact Analysis Report\n",
            f"**Risk Level**: {report.risk_level}",
            f"**Impact Score**: {report.impact_score:.2f}",
            "",
            f"## Affected Callers ({len(report.affected_callers)})",
        ]

        for caller in report.affected_callers[:10]:
            lines.append(f"- {caller}")

        lines.append(f"\n## Affected Callees ({len(report.affected_callees)})")
        for callee in report.affected_callees[:10]:
            lines.append(f"- {callee}")

        if report.test_suggestions:
            lines.append("\n## Test Suggestions")
            for suggestion in report.test_suggestions[:10]:
                lines.append(f"- {suggestion}")

        return [TextContent(type="text", text="\n".join(lines))]

    async def check_quality(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Check code quality."""
        path = Path(arguments["path"])

        if not path.exists():
            return [TextContent(type="text", text=f"Path does not exist: {path}")]

        if path.is_file():
            result = self._quality_analyzer.analyze_file(path)
            results = [result]
        else:
            results = self._quality_analyzer.analyze_directory(path)

        summary = self._quality_analyzer.get_summary(results)

        lines = [
            "# Quality Analysis Report\n",
            f"**Files Analyzed**: {summary['total_files']}",
            f"**Average Score**: {summary['average_score']:.1f}/100",
            "",
            f"## Issues Summary",
            f"- Errors: {summary['errors']}",
            f"- Warnings: {summary['warnings']}",
            f"- Info: {summary['infos']}",
            f"- Hints: {summary['hints']}",
        ]

        for result in results:
            if result.issues:
                lines.append(f"\n### {result.file_path}")
                for issue in result.issues[:5]:
                    lines.append(f"- [{issue.severity.value}] Line {issue.line}: {issue.message}")

        return [TextContent(type="text", text="\n".join(lines))]

    async def get_context(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Get code context for AI assistants."""
        query = arguments["query"]
        max_tokens = arguments.get("max_tokens", 4000)

        if not self._search_engine:
            return [TextContent(type="text", text="Search engine not initialized.")]

        results = self._search_engine.search(query, top_k=20)

        lines = [f"# Context for: {query}\n"]

        total_chars = 0
        max_chars = max_tokens * 4

        for result in results:
            content = f"\n## {result.doc_id}\n\n```python\n{result.content}\n```\n"
            if total_chars + len(content) > max_chars:
                break
            lines.append(content)
            total_chars += len(content)

        return [TextContent(type="text", text="\n".join(lines))]
