"""Neo4j client for knowledge graph storage."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from neo4j import GraphDatabase, Session, Driver
from neo4j.exceptions import ServiceUnavailable, AuthError

from pythonrag.core.graph.schema import GraphSchema, NodeType, RelationType, DEFAULT_SCHEMA
from pythonrag.utils.config import Config, get_config

logger = logging.getLogger(__name__)


@dataclass
class ConnectionInfo:
    """Neo4j connection information."""

    uri: str
    user: str
    database: str
    connected: bool = False
    server_version: str | None = None


class Neo4jClient:
    """Neo4j client for knowledge graph operations.

    Provides connection management, query execution, and graph operations.
    """

    def __init__(
        self,
        uri: str | None = None,
        user: str | None = None,
        password: str | None = None,
        database: str | None = None,
        config: Config | None = None,
    ) -> None:
        """Initialize the Neo4j client.

        Args:
            uri: Neo4j connection URI
            user: Neo4j username
            password: Neo4j password
            database: Neo4j database name
            config: Configuration object
        """
        self._config = config or get_config()

        self._uri = uri or self._config.neo4j_uri
        self._user = user or self._config.neo4j_user
        self._password = password or self._config.neo4j_password
        self._database = database or self._config.neo4j_database

        self._driver: Driver | None = None
        self._schema = DEFAULT_SCHEMA

    def connect(self) -> bool:
        """Establish connection to Neo4j.

        Returns:
            True if connection successful, False otherwise
        """
        try:
            self._driver = GraphDatabase.driver(
                self._uri,
                auth=(self._user, self._password),
                max_connection_pool_size=self._config.neo4j_max_connection_pool_size,
                connection_timeout=self._config.neo4j_connection_timeout,
            )

            with self._driver.session(database=self._database) as session:
                result = session.run("RETURN 1")
                result.single()

            logger.info(f"Connected to Neo4j at {self._uri}")
            return True

        except ServiceUnavailable as e:
            logger.error(f"Neo4j service unavailable: {e}")
            return False
        except AuthError as e:
            logger.error(f"Neo4j authentication failed: {e}")
            return False
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j: {e}")
            return False

    def close(self) -> None:
        """Close the Neo4j connection."""
        if self._driver:
            self._driver.close()
            self._driver = None
            logger.info("Neo4j connection closed")

    def is_connected(self) -> bool:
        """Check if connected to Neo4j."""
        if not self._driver:
            return False
        try:
            with self._driver.session(database=self._database) as session:
                session.run("RETURN 1").single()
            return True
        except Exception:
            return False

    def get_connection_info(self) -> ConnectionInfo:
        """Get connection information."""
        connected = self.is_connected()
        version = None

        if connected:
            try:
                with self._driver.session(database=self._database) as session:
                    result = session.run("CALL dbms.components() YIELD versions RETURN versions[0] as version")
                    record = result.single()
                    if record:
                        version = record["version"]
            except Exception:
                pass

        return ConnectionInfo(
            uri=self._uri,
            user=self._user,
            database=self._database,
            connected=connected,
            server_version=version,
        )

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Get a Neo4j session context manager.

        Yields:
            Neo4j session
        """
        if not self._driver:
            raise RuntimeError("Not connected to Neo4j")

        session = self._driver.session(database=self._database)
        try:
            yield session
        finally:
            session.close()

    def run_query(
        self,
        query: str,
        parameters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Run a Cypher query.

        Args:
            query: Cypher query string
            parameters: Query parameters

        Returns:
            List of result records
        """
        with self.session() as session:
            result = session.run(query, parameters or {})
            return [dict(record) for record in result]

    def run_query_single(
        self,
        query: str,
        parameters: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Run a Cypher query and return a single result.

        Args:
            query: Cypher query string
            parameters: Query parameters

        Returns:
            Single result record or None
        """
        with self.session() as session:
            result = session.run(query, parameters or {})
            record = result.single()
            return dict(record) if record else None

    def initialize_schema(self) -> None:
        """Initialize the graph schema (constraints and indexes)."""
        with self.session() as session:
            for statement in self._schema.get_create_statements():
                session.run(statement)
                logger.debug(f"Executed: {statement}")

            for statement in self._schema.get_index_statements():
                session.run(statement)
                logger.debug(f"Executed: {statement}")

        logger.info("Graph schema initialized")

    def clear_database(self) -> None:
        """Clear all data from the database."""
        with self.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
        logger.warning("Database cleared")

    def create_node(
        self,
        node_type: NodeType,
        properties: dict[str, Any],
    ) -> str:
        """Create a node.

        Args:
            node_type: Type of the node
            properties: Node properties

        Returns:
            Node ID
        """
        if "id" not in properties:
            properties["id"] = self._generate_id()

        label = node_type.value
        query = f"CREATE (n:{label} $props) RETURN n.id as id"

        result = self.run_query_single(query, {"props": properties})
        return result["id"] if result else ""

    def create_nodes_batch(
        self,
        node_type: NodeType,
        properties_list: list[dict[str, Any]],
    ) -> list[str]:
        """Create multiple nodes in batch.

        Args:
            node_type: Type of the nodes
            properties_list: List of node properties

        Returns:
            List of node IDs
        """
        if not properties_list:
            return []

        for props in properties_list:
            if "id" not in props:
                props["id"] = self._generate_id()

        label = node_type.value
        query = f"""
        UNWIND $props_list as props
        CREATE (n:{label})
        SET n = props
        RETURN n.id as id
        """

        results = self.run_query(query, {"props_list": properties_list})
        return [r["id"] for r in results]

    def create_relation(
        self,
        relation_type: RelationType,
        from_id: str,
        to_id: str,
        properties: dict[str, Any] | None = None,
    ) -> bool:
        """Create a relationship between two nodes.

        Args:
            relation_type: Type of the relationship
            from_id: Source node ID
            to_id: Target node ID
            properties: Relationship properties

        Returns:
            True if successful
        """
        rel_name = relation_type.value
        query = f"""
        MATCH (a {{id: $from_id}}), (b {{id: $to_id}})
        CREATE (a)-[r:{rel_name}]->(b)
        SET r = $props
        RETURN r
        """

        result = self.run_query_single(query, {
            "from_id": from_id,
            "to_id": to_id,
            "props": properties or {},
        })
        return result is not None

    def create_relations_batch(
        self,
        relations: list[dict[str, Any]],
    ) -> int:
        """Create multiple relationships in batch.

        Args:
            relations: List of relation data with from_id, to_id, type, properties

        Returns:
            Number of relationships created
        """
        if not relations:
            return 0

        count = 0
        for rel in relations:
            if self.create_relation(
                relation_type=rel["type"],
                from_id=rel["from_id"],
                to_id=rel["to_id"],
                properties=rel.get("properties"),
            ):
                count += 1
        return count

    def find_node(
        self,
        node_type: NodeType,
        properties: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Find a node by properties.

        Args:
            node_type: Type of the node
            properties: Properties to match

        Returns:
            Node data or None
        """
        label = node_type.value
        conditions = " AND ".join(f"n.{k} = ${k}" for k in properties)
        query = f"MATCH (n:{label}) WHERE {conditions} RETURN n"

        result = self.run_query_single(query, properties)
        if result and "n" in result:
            return dict(result["n"])
        return None

    def find_nodes(
        self,
        node_type: NodeType,
        properties: dict[str, Any] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Find nodes by properties.

        Args:
            node_type: Type of the nodes
            properties: Properties to match (optional)
            limit: Maximum number of results

        Returns:
            List of node data
        """
        label = node_type.value

        if properties:
            conditions = " AND ".join(f"n.{k} = ${k}" for k in properties)
            query = f"MATCH (n:{label}) WHERE {conditions} RETURN n LIMIT $limit"
        else:
            query = f"MATCH (n:{label}) RETURN n LIMIT $limit"

        results = self.run_query(query, {**(properties or {}), "limit": limit})
        return [dict(r["n"]) for r in results if "n" in r]

    def get_node_by_id(self, node_id: str) -> dict[str, Any] | None:
        """Get a node by ID.

        Args:
            node_id: Node ID

        Returns:
            Node data or None
        """
        query = "MATCH (n {id: $id}) RETURN n"
        result = self.run_query_single(query, {"id": node_id})
        if result and "n" in result:
            return dict(result["n"])
        return None

    def update_node(
        self,
        node_id: str,
        properties: dict[str, Any],
    ) -> bool:
        """Update a node's properties.

        Args:
            node_id: Node ID
            properties: Properties to update

        Returns:
            True if successful
        """
        query = "MATCH (n {id: $id}) SET n += $props RETURN n"
        result = self.run_query_single(query, {"id": node_id, "props": properties})
        return result is not None

    def delete_node(self, node_id: str) -> bool:
        """Delete a node and its relationships.

        Args:
            node_id: Node ID

        Returns:
            True if successful
        """
        query = "MATCH (n {id: $id}) DETACH DELETE n"
        self.run_query(query, {"id": node_id})
        return True

    def get_outgoing_relations(
        self,
        node_id: str,
        relation_type: RelationType | None = None,
    ) -> list[dict[str, Any]]:
        """Get outgoing relationships from a node.

        Args:
            node_id: Node ID
            relation_type: Filter by relation type (optional)

        Returns:
            List of relationships with target nodes
        """
        if relation_type:
            query = f"""
            MATCH (n {{id: $id}})-[r:{relation_type.value}]->(target)
            RETURN type(r) as type, properties(r) as props, target
            """
        else:
            query = """
            MATCH (n {id: $id})-[r]->(target)
            RETURN type(r) as type, properties(r) as props, target
            """

        results = self.run_query(query, {"id": node_id})
        return [
            {
                "type": r["type"],
                "properties": dict(r["props"]) if r["props"] else {},
                "target": dict(r["target"]) if r["target"] else None,
            }
            for r in results
        ]

    def get_incoming_relations(
        self,
        node_id: str,
        relation_type: RelationType | None = None,
    ) -> list[dict[str, Any]]:
        """Get incoming relationships to a node.

        Args:
            node_id: Node ID
            relation_type: Filter by relation type (optional)

        Returns:
            List of relationships with source nodes
        """
        if relation_type:
            query = f"""
            MATCH (source)-[r:{relation_type.value}]->(n {{id: $id}})
            RETURN type(r) as type, properties(r) as props, source
            """
        else:
            query = """
            MATCH (source)-[r]->(n {id: $id})
            RETURN type(r) as type, properties(r) as props, source
            """

        results = self.run_query(query, {"id": node_id})
        return [
            {
                "type": r["type"],
                "properties": dict(r["props"]) if r["props"] else {},
                "source": dict(r["source"]) if r["source"] else None,
            }
            for r in results
        ]

    def get_call_graph(
        self,
        function_id: str,
        depth: int = 3,
    ) -> dict[str, Any]:
        """Get the call graph for a function.

        Args:
            function_id: Function node ID
            depth: Maximum depth to traverse

        Returns:
            Call graph data
        """
        query = f"""
        MATCH path = (start {{id: $id}})-[:CALLS*1..{depth}]->(target)
        RETURN
            start.id as start_id,
            start.name as start_name,
            target.id as target_id,
            target.name as target_name,
            [r in relationships(path) | {{line: r.line_number, confidence: r.confidence}}] as edges
        """

        results = self.run_query(query, {"id": function_id})

        nodes = {}
        edges = []

        nodes[function_id] = {"id": function_id}

        for r in results:
            nodes[r["start_id"]] = {"id": r["start_id"], "name": r["start_name"]}
            nodes[r["target_id"]] = {"id": r["target_id"], "name": r["target_name"]}
            edges.append({
                "from": r["start_id"],
                "to": r["target_id"],
            })

        return {
            "nodes": list(nodes.values()),
            "edges": edges,
        }

    def get_class_hierarchy(
        self,
        class_id: str,
    ) -> dict[str, Any]:
        """Get the class hierarchy (inheritance tree).

        Args:
            class_id: Class node ID

        Returns:
            Hierarchy data
        """
        query = """
        MATCH (c {id: $id})
        OPTIONAL MATCH (c)-[:EXTENDS]->(parent)
        OPTIONAL MATCH (child)-[:EXTENDS]->(c)
        OPTIONAL MATCH (c)-[:USES_METACLASS]->(meta)
        RETURN
            c.id as id,
            c.name as name,
            parent.id as parent_id,
            parent.name as parent_name,
            collect(DISTINCT child.id) as child_ids,
            collect(DISTINCT child.name) as child_names,
            meta.id as metaclass_id,
            meta.name as metaclass_name
        """

        result = self.run_query_single(query, {"id": class_id})
        if not result:
            return {"id": class_id, "children": []}

        return {
            "id": result["id"],
            "name": result["name"],
            "parent": {
                "id": result["parent_id"],
                "name": result["parent_name"],
            } if result["parent_id"] else None,
            "children": [
                {"id": cid, "name": name}
                for cid, name in zip(result["child_ids"], result["child_names"])
                if cid
            ],
            "metaclass": {
                "id": result["metaclass_id"],
                "name": result["metaclass_name"],
            } if result["metaclass_id"] else None,
        }

    def _generate_id(self) -> str:
        """Generate a unique ID for a node."""
        import uuid
        return str(uuid.uuid4())

    def __enter__(self) -> Neo4jClient:
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit."""
        self.close()
