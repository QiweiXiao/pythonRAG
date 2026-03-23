"""Community detection for code knowledge graph."""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from pythonrag.core.graph.schema import NodeType, RelationType
from pythonrag.storage.neo4j_client import Neo4jClient

logger = logging.getLogger(__name__)


@dataclass
class Community:
    """A community of related code elements."""

    id: str
    name: str
    description: str = ""
    member_ids: list[str] = field(default_factory=list)
    member_count: int = 0
    cohesion_score: float = 0.0


@dataclass
class CommunityDetectionResult:
    """Result of community detection."""

    communities: list[Community] = field(default_factory=list)
    total_nodes: int = 0
    total_communities: int = 0
    modularity: float = 0.0
    algorithm: str = "louvain"


class CommunityDetector:
    """Detect communities in the code knowledge graph.

    Uses the Louvain algorithm for community detection,
    enhanced with semantic similarity for better clustering.
    """

    def __init__(self, neo4j_client: Neo4jClient) -> None:
        self._client = neo4j_client

    def detect_communities(
        self,
        min_community_size: int = 2,
        max_community_size: int | None = None,
        resolution: float = 1.0,
    ) -> CommunityDetectionResult:
        """Detect communities using Louvain algorithm.

        Args:
            min_community_size: Minimum members per community
            max_community_size: Maximum members per community
            resolution: Resolution parameter for Louvain

        Returns:
            CommunityDetectionResult with detected communities
        """
        try:
            return self._detect_with_gds(resolution, min_community_size)
        except Exception as e:
            logger.warning(f"GDS not available, using fallback: {e}")
            return self._detect_with_fallback(min_community_size)

    def _detect_with_gds(
        self,
        resolution: float,
        min_size: int,
    ) -> CommunityDetectionResult:
        """Detect communities using Neo4j GDS."""
        self._create_graph_projection()

        query = """
        CALL gds.louvain.stream('codeGraph', { resolution: $resolution })
        YIELD nodeId, communityId
        RETURN gds.util.asNode(nodeId).id as nodeId, communityId
        ORDER BY communityId, nodeId
        """

        results = self._client.run_query(query, {"resolution": resolution})

        communities_map: dict[int, list[str]] = defaultdict(list)
        for row in results:
            communities_map[row["communityId"]].append(row["nodeId"])

        communities: list[Community] = []
        for i, (comm_id, members) in enumerate(communities_map.items()):
            if len(members) < min_size:
                continue

            community = Community(
                id=f"community_{comm_id}",
                name=f"Community {i + 1}",
                member_ids=members,
                member_count=len(members),
            )
            communities.append(community)

        return CommunityDetectionResult(
            communities=communities,
            total_nodes=sum(len(c.member_ids) for c in communities),
            total_communities=len(communities),
            algorithm="louvain_gds",
        )

    def _detect_with_fallback(
        self,
        min_size: int,
    ) -> CommunityDetectionResult:
        """Fallback community detection using simple clustering."""
        query = """
        MATCH (f:Function)-[c:CALLS]->(f2:Function)
        RETURN f.id as source, f2.id as target, count(c) as weight
        """

        edges = self._client.run_query(query)

        if not edges:
            return CommunityDetectionResult()

        graph: dict[str, dict[str, float]] = defaultdict(dict)
        nodes: set[str] = set()

        for edge in edges:
            source = edge["source"]
            target = edge["target"]
            weight = float(edge["weight"])
            graph[source][target] = weight
            nodes.add(source)
            nodes.add(target)

        communities = self._louvain_clustering(graph, nodes)

        result_communities: list[Community] = []
        for i, members in enumerate(communities):
            if len(members) < min_size:
                continue

            result_communities.append(Community(
                id=f"community_{i}",
                name=f"Community {i + 1}",
                member_ids=list(members),
                member_count=len(members),
            ))

        return CommunityDetectionResult(
            communities=result_communities,
            total_nodes=len(nodes),
            total_communities=len(result_communities),
            algorithm="louvain_fallback",
        )

    def _louvain_clustering(
        self,
        graph: dict[str, dict[str, float]],
        nodes: set[str],
    ) -> list[set[str]]:
        """Simple Louvain algorithm implementation."""
        node_to_community: dict[str, int] = {n: i for i, n in enumerate(nodes)}
        community_to_nodes: dict[int, set[str]] = {i: {n} for i, n in enumerate(nodes)}

        improved = True
        iterations = 0
        max_iterations = 100

        while improved and iterations < max_iterations:
            improved = False
            iterations += 1

            for node in nodes:
                current_community = node_to_community[node]
                best_community = current_community
                best_gain = 0.0

                neighbor_communities: set[int] = set()
                for neighbor in graph.get(node, {}):
                    neighbor_communities.add(node_to_community[neighbor])

                for target_community in neighbor_communities:
                    if target_community == current_community:
                        continue

                    gain = self._calculate_modularity_gain(
                        node, current_community, target_community,
                        graph, community_to_nodes
                    )

                    if gain > best_gain:
                        best_gain = gain
                        best_community = target_community

                if best_community != current_community:
                    community_to_nodes[current_community].discard(node)
                    community_to_nodes[best_community].add(node)
                    node_to_community[node] = best_community
                    improved = True

        return [members for members in community_to_nodes.values() if members]

    def _calculate_modularity_gain(
        self,
        node: str,
        from_community: int,
        to_community: int,
        graph: dict[str, dict[str, float]],
        community_to_nodes: dict[int, set[str]],
    ) -> float:
        """Calculate modularity gain for moving a node."""
        from_members = community_to_nodes[from_community]
        to_members = community_to_nodes[to_community]

        edges_to_from = sum(
            graph.get(node, {}).get(m, 0) + graph.get(m, {}).get(node, 0)
            for m in from_members if m != node
        )

        edges_to_to = sum(
            graph.get(node, {}).get(m, 0) + graph.get(m, {}).get(node, 0)
            for m in to_members
        )

        return edges_to_to - edges_to_from

    def _create_graph_projection(self) -> None:
        """Create a named graph projection for GDS."""
        try:
            self._client.run_query("CALL gds.graph.drop('codeGraph', false)")
        except Exception:
            pass

        query = """
        CALL gds.graph.project(
            'codeGraph',
            ['Function', 'Class'],
            {
                CALLS: { orientation: 'NATURAL' },
                EXTENDS: { orientation: 'NATURAL' }
            }
        )
        """
        self._client.run_query(query)

    def generate_community_description(
        self,
        community: Community,
    ) -> str:
        """Generate a description for a community based on its members."""
        if not community.member_ids:
            return "Empty community"

        query = """
        MATCH (n) WHERE n.id IN $ids
        RETURN labels(n)[0] as type, n.name as name, n.docstring as docstring
        LIMIT 5
        """

        results = self._client.run_query(query, {"ids": community.member_ids[:10]})

        types: dict[str, int] = defaultdict(int)
        names: list[str] = []

        for r in results:
            types[r["type"]] += 1
            if r["name"]:
                names.append(r["name"])

        type_str = ", ".join(f"{t}: {c}" for t, c in types.items())
        name_str = ", ".join(names[:5])

        return f"Community with {type_str}. Key members: {name_str}"

    def calculate_cohesion(
        self,
        member_ids: list[str],
    ) -> float:
        """Calculate cohesion score for a community."""
        if len(member_ids) < 2:
            return 1.0

        query = """
        MATCH (f1:Function)-[c:CALLS]->(f2:Function)
        WHERE f1.id IN $members AND f2.id IN $members
        RETURN count(c) as internal_edges
        """

        result = self._client.run_query_single(query, {"members": member_ids})
        internal_edges = result["internal_edges"] if result else 0

        max_possible = len(member_ids) * (len(member_ids) - 1)

        return internal_edges / max_possible if max_possible > 0 else 0.0

    def store_communities(self, communities: list[Community]) -> int:
        """Store detected communities in Neo4j."""
        count = 0

        for community in communities:
            self._client.create_node(
                NodeType.COMMUNITY,
                {
                    "id": community.id,
                    "name": community.name,
                    "description": community.description,
                    "member_count": community.member_count,
                    "cohesion_score": community.cohesion_score,
                },
            )

            for member_id in community.member_ids:
                self._client.create_relation(
                    RelationType.BELONGS_TO,
                    member_id,
                    community.id,
                )

            count += 1

        return count

    def get_community_for_node(self, node_id: str) -> Community | None:
        """Get the community a node belongs to."""
        query = """
        MATCH (n {id: $node_id})-[:BELONGS_TO]->(c:Community)
        RETURN c.id as id, c.name as name, c.description as description,
               c.member_count as member_count, c.cohesion_score as cohesion_score
        """

        result = self._client.run_query_single(query, {"node_id": node_id})
        if result:
            return Community(
                id=result["id"],
                name=result["name"],
                description=result["description"],
                member_count=result["member_count"],
                cohesion_score=result["cohesion_score"],
            )

        return None

    def get_community_members(self, community_id: str) -> list[dict[str, Any]]:
        """Get all members of a community."""
        query = """
        MATCH (n)-[:BELONGS_TO]->(c:Community {id: $community_id})
        RETURN n.id as id, labels(n)[0] as type, n.name as name
        """

        results = self._client.run_query(query, {"community_id": community_id})
        return [dict(r) for r in results]
