"""Execution flow tracer for tracing code execution paths."""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from pythonrag.core.graph.schema import NodeType, RelationType
from pythonrag.storage.neo4j_client import Neo4jClient

logger = logging.getLogger(__name__)


@dataclass
class FlowStep:
    """A single step in an execution flow."""

    function_id: str
    function_name: str
    qualified_name: str
    depth: int
    line_number: int | None = None
    call_type: str = "direct"
    confidence: float = 1.0


@dataclass
class ExecutionFlow:
    """A complete execution flow from entry point."""

    id: str
    name: str
    entry_point: str
    description: str = ""
    steps: list[FlowStep] = field(default_factory=list)
    total_depth: int = 0
    total_functions: int = 0


@dataclass
class EntryPoint:
    """A detected entry point in the codebase."""

    function_id: str
    function_name: str
    qualified_name: str
    entry_type: str  # "main", "test", "api", "handler", "cli"
    score: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)


class FlowTracer:
    """Traces execution flows from entry points.

    This class identifies entry points and traces the execution
    flow through the call graph, building a complete picture
    of how code executes.
    """

    ENTRY_POINT_PATTERNS = {
        "main": ["main", "__main__", "run", "start", "execute"],
        "test": ["test_", "_test", "setUp", "tearDown", "testMain"],
        "api": ["handler", "endpoint", "route", "view", "controller"],
        "cli": ["cli", "command", "argparse", "click"],
        "async": ["async_main", "async_run", "start_server"],
    }

    MAX_DEPTH = 20
    MAX_FUNCTIONS = 100

    def __init__(self, neo4j_client: Neo4jClient) -> None:
        self._client = neo4j_client

    def detect_entry_points(self) -> list[EntryPoint]:
        """Detect potential entry points in the codebase.

        Returns:
            List of detected entry points
        """
        entry_points: list[EntryPoint] = []

        main_entries = self._find_main_functions()
        entry_points.extend(main_entries)

        test_entries = self._find_test_functions()
        entry_points.extend(test_entries)

        api_entries = self._find_api_handlers()
        entry_points.extend(api_entries)

        cli_entries = self._find_cli_commands()
        entry_points.extend(cli_entries)

        entry_points.sort(key=lambda x: x.score, reverse=True)

        return entry_points

    def _find_main_functions(self) -> list[EntryPoint]:
        """Find main entry point functions."""
        query = """
        MATCH (f:Function)
        WHERE f.name IN ['main', '__main__', 'run', 'start', 'execute']
        OPTIONAL MATCH (f)-[:DEFINED_IN]->(file:File)
        RETURN f.id as id, f.name as name, f.qualified_name as qualified_name,
               file.path as file_path
        """

        results = self._client.run_query(query)
        entries: list[EntryPoint] = []

        for r in results:
            score = 1.0
            if r["name"] == "main":
                score = 1.0
            elif r["name"] in ["run", "start"]:
                score = 0.8
            else:
                score = 0.6

            if r["file_path"] and "__main__" in str(r["file_path"]):
                score += 0.2

            entries.append(EntryPoint(
                function_id=r["id"],
                function_name=r["name"],
                qualified_name=r["qualified_name"],
                entry_type="main",
                score=score,
                metadata={"file_path": r["file_path"]},
            ))

        return entries

    def _find_test_functions(self) -> list[EntryPoint]:
        """Find test entry points."""
        query = """
        MATCH (f:Function)
        WHERE f.name STARTS WITH 'test_' OR f.name ENDS WITH '_test'
           OR f.name IN ['setUp', 'tearDown', 'setUpClass', 'tearDownClass']
        OPTIONAL MATCH (f)-[:DEFINED_IN]->(file:File)
        RETURN f.id as id, f.name as name, f.qualified_name as qualified_name,
               file.path as file_path
        """

        results = self._client.run_query(query)
        entries: list[EntryPoint] = []

        for r in results:
            entries.append(EntryPoint(
                function_id=r["id"],
                function_name=r["name"],
                qualified_name=r["qualified_name"],
                entry_type="test",
                score=0.7,
                metadata={"file_path": r["file_path"]},
            ))

        return entries

    def _find_api_handlers(self) -> list[EntryPoint]:
        """Find API handler entry points."""
        query = """
        MATCH (f:Function)
        WHERE f.name CONTAINS 'handler' OR f.name CONTAINS 'endpoint'
           OR f.name CONTAINS 'view' OR f.name CONTAINS 'controller'
        OPTIONAL MATCH (f)-[:DEFINED_IN]->(file:File)
        RETURN f.id as id, f.name as name, f.qualified_name as qualified_name,
               file.path as file_path
        """

        results = self._client.run_query(query)
        entries: list[EntryPoint] = []

        for r in results:
            entries.append(EntryPoint(
                function_id=r["id"],
                function_name=r["name"],
                qualified_name=r["qualified_name"],
                entry_type="api",
                score=0.6,
                metadata={"file_path": r["file_path"]},
            ))

        return entries

    def _find_cli_commands(self) -> list[EntryPoint]:
        """Find CLI command entry points."""
        query = """
        MATCH (f:Function)
        WHERE f.name CONTAINS 'cli' OR f.name CONTAINS 'command'
           OR any(decorator IN f.decorators WHERE decorator CONTAINS 'click')
        OPTIONAL MATCH (f)-[:DEFINED_IN]->(file:File)
        RETURN f.id as id, f.name as name, f.qualified_name as qualified_name,
               file.path as file_path, f.decorators as decorators
        """

        results = self._client.run_query(query)
        entries: list[EntryPoint] = []

        for r in results:
            score = 0.6
            decorators = r.get("decorators") or []
            if any("click" in str(d) for d in decorators):
                score = 0.8

            entries.append(EntryPoint(
                function_id=r["id"],
                function_name=r["name"],
                qualified_name=r["qualified_name"],
                entry_type="cli",
                score=score,
                metadata={"file_path": r["file_path"]},
            ))

        return entries

    def trace_flow(
        self,
        entry_point: EntryPoint,
        max_depth: int | None = None,
        max_functions: int | None = None,
    ) -> ExecutionFlow:
        """Trace execution flow from an entry point.

        Args:
            entry_point: Entry point to trace from
            max_depth: Maximum depth to trace
            max_functions: Maximum functions to include

        Returns:
            ExecutionFlow with traced path
        """
        max_depth = max_depth or self.MAX_DEPTH
        max_functions = max_functions or self.MAX_FUNCTIONS

        flow_id = f"flow_{entry_point.function_id}"
        steps: list[FlowStep] = []
        visited: set[str] = set()

        queue: deque[tuple[str, int]] = deque([(entry_point.function_id, 0)])
        visited.add(entry_point.function_id)

        steps.append(FlowStep(
            function_id=entry_point.function_id,
            function_name=entry_point.function_name,
            qualified_name=entry_point.qualified_name,
            depth=0,
        ))

        while queue and len(steps) < max_functions:
            current_id, depth = queue.popleft()

            if depth >= max_depth:
                continue

            calls = self._get_outgoing_calls(current_id)

            for call in calls:
                target_id = call["target_id"]
                if target_id in visited:
                    continue

                visited.add(target_id)

                steps.append(FlowStep(
                    function_id=target_id,
                    function_name=call["target_name"],
                    qualified_name=call["target_qualified"],
                    depth=depth + 1,
                    line_number=call.get("line_number"),
                    call_type=call.get("call_type", "direct"),
                    confidence=call.get("confidence", 1.0),
                ))

                queue.append((target_id, depth + 1))

        return ExecutionFlow(
            id=flow_id,
            name=f"Flow from {entry_point.function_name}",
            entry_point=entry_point.qualified_name,
            entry_type=entry_point.entry_type,
            steps=steps,
            total_depth=max(s.depth for s in steps) if steps else 0,
            total_functions=len(steps),
        )

    def _get_outgoing_calls(self, function_id: str) -> list[dict[str, Any]]:
        """Get outgoing calls from a function."""
        query = """
        MATCH (f:Function {id: $function_id})-[c:CALLS]->(target:Function)
        RETURN target.id as target_id, target.name as target_name,
               target.qualified_name as target_qualified,
               c.line_number as line_number, c.call_type as call_type,
               c.confidence as confidence
        ORDER BY c.confidence DESC
        """

        results = self._client.run_query(query, {"function_id": function_id})
        return [dict(r) for r in results]

    def trace_all_flows(
        self,
        max_flows: int = 10,
    ) -> list[ExecutionFlow]:
        """Trace flows from all detected entry points.

        Args:
            max_flows: Maximum number of flows to trace

        Returns:
            List of execution flows
        """
        entry_points = self.detect_entry_points()
        flows: list[ExecutionFlow] = []

        for entry in entry_points[:max_flows]:
            try:
                flow = self.trace_flow(entry)
                if flow.steps:
                    flows.append(flow)
            except Exception as e:
                logger.warning(f"Failed to trace flow from {entry.qualified_name}: {e}")

        return flows

    def get_callers(self, function_id: str, max_depth: int = 5) -> list[FlowStep]:
        """Get all callers of a function (reverse tracing).

        Args:
            function_id: Function to trace callers for
            max_depth: Maximum depth to trace

        Returns:
            List of caller steps
        """
        steps: list[FlowStep] = []
        visited: set[str] = set()

        queue: deque[tuple[str, int]] = deque([(function_id, 0)])
        visited.add(function_id)

        while queue:
            current_id, depth = queue.popleft()

            if depth >= max_depth:
                continue

            callers = self._get_incoming_calls(current_id)

            for caller in callers:
                caller_id = caller["caller_id"]
                if caller_id in visited:
                    continue

                visited.add(caller_id)

                steps.append(FlowStep(
                    function_id=caller_id,
                    function_name=caller["caller_name"],
                    qualified_name=caller["caller_qualified"],
                    depth=depth + 1,
                    line_number=caller.get("line_number"),
                ))

                queue.append((caller_id, depth + 1))

        return steps

    def _get_incoming_calls(self, function_id: str) -> list[dict[str, Any]]:
        """Get incoming calls to a function."""
        query = """
        MATCH (caller:Function)-[c:CALLS]->(f:Function {id: $function_id})
        RETURN caller.id as caller_id, caller.name as caller_name,
               caller.qualified_name as caller_qualified,
               c.line_number as line_number
        """

        results = self._client.run_query(query, {"function_id": function_id})
        return [dict(r) for r in results]

    def store_flow(self, flow: ExecutionFlow) -> None:
        """Store an execution flow in Neo4j."""
        self._client.create_node(
            NodeType.PROCESS,
            {
                "id": flow.id,
                "name": flow.name,
                "entry_point": flow.entry_point,
                "description": flow.description,
                "step_count": flow.total_functions,
            },
        )

        for i, step in enumerate(flow.steps):
            self._client.create_relation(
                RelationType.FLOWS_TO,
                step.function_id,
                flow.id,
                {
                    "order": i,
                    "depth": step.depth,
                    "call_type": step.call_type,
                },
            )

    def get_flow_summary(self, flow: ExecutionFlow) -> dict[str, Any]:
        """Get a summary of an execution flow.

        Args:
            flow: Execution flow to summarize

        Returns:
            Dictionary with flow summary
        """
        depth_counts: dict[int, int] = {}
        for step in flow.steps:
            depth_counts[step.depth] = depth_counts.get(step.depth, 0) + 1

        return {
            "id": flow.id,
            "name": flow.name,
            "entry_point": flow.entry_point,
            "total_functions": flow.total_functions,
            "max_depth": flow.total_depth,
            "depth_distribution": depth_counts,
            "top_functions": [
                {
                    "name": s.function_name,
                    "qualified_name": s.qualified_name,
                    "depth": s.depth,
                }
                for s in flow.steps[:10]
            ],
        }

    def to_mermaid(self, flow: ExecutionFlow) -> str:
        """Convert flow to Mermaid diagram format.

        Args:
            flow: Execution flow to convert

        Returns:
            Mermaid diagram string
        """
        lines = ["graph TD"]

        added_nodes: set[str] = set()

        for step in flow.steps:
            if step.function_id not in added_nodes:
                short_name = step.function_name[:20]
                lines.append(f"    {step.function_id}[\"{short_name}\"]")
                added_nodes.add(step.function_id)

        for i, step in enumerate(flow.steps[1:], 1):
            prev_step = flow.steps[i - 1] if i > 0 else None
            if prev_step and step.depth > prev_step.depth:
                lines.append(f"    {prev_step.function_id} --> {step.function_id}")

        return "\n".join(lines)
