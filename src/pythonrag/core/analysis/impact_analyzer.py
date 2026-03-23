"""Impact analyzer for change impact analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pythonrag.core.graph.schema import NodeType, RelationType
from pythonrag.storage.neo4j_client import Neo4jClient


@dataclass
class ImpactReport:
    """Report of impact analysis for a code change."""

    changed_functions: list[str]
    affected_callers: list[str] = field(default_factory=list)
    affected_callees: list[str] = field(default_factory=list)
    impact_score: float = 0.0
    test_suggestions: list[str] = field(default_factory=list)
    risk_level: str = "low"
    summary: str = ""


class ImpactAnalyzer:
    """Analyzes the impact of code changes.

    This analyzer determines what functions are affected by changes to
    specific functions, providing:
    - Forward impact: who calls the the changed functions
    - Backward impact: what the changed functions call
    - Risk assessment: severity of potential issues
    - Test suggestions: functions that should be tested
    """

    def __init__(self, neo4j_client: Neo4jClient) -> None:
        self._client = neo4j_client

    def analyze_change_impact(
        self,
        changed_function_ids: list[str],
    ) -> ImpactReport:
        """Analyze the impact of changes to specific functions.

        Args:
            changed_function_ids: List of function IDs that have been changed

        Returns:
            ImpactReport with impact analysis
        """
        callers = self._trace_callers(changed_function_ids)
        callees = self._trace_callees(changed_function_ids)

        impact_score = self._calculate_impact_score(callers, callees)
        risk_level = self._assess_risk(callers, callees)
        test_suggestions = self._generate_test_suggestions(callers, callees)

        return ImpactReport(
            changed_functions=changed_function_ids,
            affected_callers=callers,
            affected_callees=callees,
            impact_score=impact_score,
            risk_level=risk_level,
            test_suggestions=test_suggestions,
            summary=self._generate_summary(callers, callees),
        )

    def _trace_callers(self, function_ids: list[str]) -> list[str]:
        """Get all functions that call the changed functions."""
        query = """
        MATCH (caller:Function)-[:CALLS]->(target:Function)
        WHERE target.id IN $function_ids
        RETURN DISTINCT caller.id as id, caller.name as name, caller.qualified_name as qualified_name
        ORDER BY caller.name
        """
        results = self._client.run_query(query, {"function_ids": function_ids})
        return [r["id"] for r in results]

    def _trace_callees(self, function_ids: list[str]) -> list[str]:
        """Get all functions called by changed functions."""
        query = """
        MATCH (source:Function)-[:CALLS]->(target:Function)
        WHERE source.id IN $function_ids
        RETURN DISTINCT target.id as id, target.name as name, target.qualified_name as qualified_name
        ORDER BY target.name
        """
        results = self._client.run_query(query, {"function_ids": function_ids})
        return [r["id"] for r in results]

    def _calculate_impact_score(
        self,
        callers: list[str],
        callees: list[str],
    ) -> float:
        """Calculate impact score based on affected functions."""
        if not callers and not callees:
            return 0.0

        caller_weight = 1.0 / len(callers) if callers else 0.0
        callee_weight = 1.0 / len(callees) if callees else 0.0

        return min(1.0, caller_weight + callee_weight)

    def _assess_risk(self, callers: list[str], callees: list[str]) -> str:
        """Assess risk level based on impact."""
        if len(callers) >= 10:
            return "high"
        elif len(callers) >= 5:
            return "medium"
        elif len(callers) >= 1:
            return "low"
        return "minimal"

    def _generate_test_suggestions(self, callers: list[str], callees: list[str]) -> list[str]:
        """Generate test suggestions based on affected functions."""
        suggestions = []

        for caller in callers:
            suggestions.append(f"Test caller: {caller}")

        for callee in callees:
            suggestions.append(f"Test callee: {callee}")

        return list(set(suggestions))

    def _generate_summary(self, callers: list[str], callees: list[str]) -> str:
        """Generate a summary of the impact."""
        if not callers and not callees:
            return "No impact detected"

        caller_names = ", ".join(callers[:5])
        callee_names = ", ".join(callees[:5])

        return f"Affects {len(callers)} callers, {len(callees)} callees"

    def get_function_details(self, function_id: str) -> dict[str, Any] | None:
        """Get details of a function by ID."""
        query = """
        MATCH (f:Function {id: $function_id})
        OPTIONAL MATCH (f)<-[:DEFINED_IN]-(file:File)
        RETURN f.id as id, f.name as name, f.qualified_name as qualified_name,
               f.docstring as docstring, file.path as file_path
        """
        result = self._client.run_query_single(query, {"function_id": function_id})
        if result:
            return dict(result)
        return None
