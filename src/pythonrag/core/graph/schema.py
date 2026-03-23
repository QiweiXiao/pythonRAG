"""Graph schema definitions for Neo4j knowledge graph."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class NodeType(Enum):
    """Node types in the knowledge graph."""

    REPOSITORY = "Repository"
    FILE = "File"
    CLASS = "Class"
    FUNCTION = "Function"
    VARIABLE = "Variable"
    IMPORT = "Import"
    COMMUNITY = "Community"
    PROCESS = "Process"
    ISSUE = "Issue"


class RelationType(Enum):
    """Relationship types in the knowledge graph."""

    CONTAINS = "CONTAINS"
    DEFINES = "DEFINES"
    CALLS = "CALLS"
    IMPORTS = "IMPORTS"
    RESOLVES_TO = "RESOLVES_TO"
    EXTENDS = "EXTENDS"
    IMPLEMENTS = "IMPLEMENTS"
    USES_METACLASS = "USES_METACLASS"
    HAS_METHOD = "HAS_METHOD"
    REFERENCES = "REFERENCES"
    BELONGS_TO = "BELONGS_TO"
    FLOWS_TO = "FLOWS_TO"
    HAS_ISSUE = "HAS_ISSUE"
    AFFECTS = "AFFECTS"


@dataclass
class NodeProperty:
    """Property definition for a node type."""

    name: str
    type: str
    required: bool = False
    indexed: bool = False
    unique: bool = False
    description: str = ""


@dataclass
class NodeSchema:
    """Schema definition for a node type."""

    type: NodeType
    label: str
    properties: list[NodeProperty] = field(default_factory=list)
    description: str = ""

    def get_create_statement(self) -> str:
        """Generate Cypher CREATE statement for this node type."""
        return f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{self.label}) REQUIRE n.id IS UNIQUE"

    def get_index_statements(self) -> list[str]:
        """Generate Cypher index statements for indexed properties."""
        statements = []
        for prop in self.properties:
            if prop.indexed and not prop.unique:
                statements.append(
                    f"CREATE INDEX IF NOT EXISTS FOR (n:{self.label}) ON (n.{prop.name})"
                )
        return statements


@dataclass
class RelationSchema:
    """Schema definition for a relationship type."""

    type: RelationType
    from_type: NodeType
    to_type: NodeType
    properties: list[NodeProperty] = field(default_factory=list)
    description: str = ""


class GraphSchema:
    """Complete graph schema definition."""

    def __init__(self) -> None:
        self.nodes: dict[NodeType, NodeSchema] = {}
        self.relations: list[RelationSchema] = []
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        """Initialize the complete schema."""
        self._add_repository_schema()
        self._add_file_schema()
        self._add_class_schema()
        self._add_function_schema()
        self._add_variable_schema()
        self._add_import_schema()
        self._add_community_schema()
        self._add_process_schema()
        self._add_issue_schema()
        self._add_relations()

    def _add_repository_schema(self) -> None:
        """Add Repository node schema."""
        self.nodes[NodeType.REPOSITORY] = NodeSchema(
            type=NodeType.REPOSITORY,
            label="Repository",
            description="A code repository",
            properties=[
                NodeProperty("id", "string", required=True, unique=True),
                NodeProperty("name", "string", required=True, indexed=True),
                NodeProperty("path", "string", required=True, indexed=True),
                NodeProperty("python_version", "string"),
                NodeProperty("created_at", "datetime"),
                NodeProperty("updated_at", "datetime"),
                NodeProperty("file_count", "integer"),
                NodeProperty("line_count", "integer"),
            ],
        )

    def _add_file_schema(self) -> None:
        """Add File node schema."""
        self.nodes[NodeType.FILE] = NodeSchema(
            type=NodeType.FILE,
            label="File",
            description="A Python source file",
            properties=[
                NodeProperty("id", "string", required=True, unique=True),
                NodeProperty("path", "string", required=True, indexed=True),
                NodeProperty("name", "string", required=True),
                NodeProperty("module_name", "string", indexed=True),
                NodeProperty("lines_count", "integer"),
                NodeProperty("hash", "string"),
                NodeProperty("python_version", "string"),
                NodeProperty("docstring", "string"),
            ],
        )

    def _add_class_schema(self) -> None:
        """Add Class node schema."""
        self.nodes[NodeType.CLASS] = NodeSchema(
            type=NodeType.CLASS,
            label="Class",
            description="A Python class definition",
            properties=[
                NodeProperty("id", "string", required=True, unique=True),
                NodeProperty("name", "string", required=True, indexed=True),
                NodeProperty("qualified_name", "string", required=True, indexed=True),
                NodeProperty("docstring", "string"),
                NodeProperty("line_start", "integer"),
                NodeProperty("line_end", "integer"),
                NodeProperty("is_abstract", "boolean"),
                NodeProperty("decorators", "list"),
                NodeProperty("bases", "list"),
                NodeProperty("metaclass", "string"),
                NodeProperty("has_metaclass", "boolean"),
            ],
        )

    def _add_function_schema(self) -> None:
        """Add Function node schema."""
        self.nodes[NodeType.FUNCTION] = NodeSchema(
            type=NodeType.FUNCTION,
            label="Function",
            description="A Python function or method",
            properties=[
                NodeProperty("id", "string", required=True, unique=True),
                NodeProperty("name", "string", required=True, indexed=True),
                NodeProperty("qualified_name", "string", required=True, indexed=True),
                NodeProperty("docstring", "string"),
                NodeProperty("line_start", "integer"),
                NodeProperty("line_end", "integer"),
                NodeProperty("is_async", "boolean"),
                NodeProperty("is_method", "boolean"),
                NodeProperty("decorators", "list"),
                NodeProperty("parameters", "list"),
                NodeProperty("returns", "string"),
                NodeProperty("complexity", "integer"),
            ],
        )

    def _add_variable_schema(self) -> None:
        """Add Variable node schema."""
        self.nodes[NodeType.VARIABLE] = NodeSchema(
            type=NodeType.VARIABLE,
            label="Variable",
            description="A Python variable",
            properties=[
                NodeProperty("id", "string", required=True, unique=True),
                NodeProperty("name", "string", required=True, indexed=True),
                NodeProperty("qualified_name", "string", required=True),
                NodeProperty("line", "integer"),
                NodeProperty("inferred_type", "string"),
                NodeProperty("scope", "string"),
            ],
        )

    def _add_import_schema(self) -> None:
        """Add Import node schema."""
        self.nodes[NodeType.IMPORT] = NodeSchema(
            type=NodeType.IMPORT,
            label="Import",
            description="An import statement",
            properties=[
                NodeProperty("id", "string", required=True, unique=True),
                NodeProperty("module", "string", required=True, indexed=True),
                NodeProperty("alias", "string"),
                NodeProperty("names", "list"),
                NodeProperty("is_from_import", "boolean"),
                NodeProperty("level", "integer"),
                NodeProperty("line", "integer"),
            ],
        )

    def _add_community_schema(self) -> None:
        """Add Community node schema."""
        self.nodes[NodeType.COMMUNITY] = NodeSchema(
            type=NodeType.COMMUNITY,
            label="Community",
            description="A community of related code elements",
            properties=[
                NodeProperty("id", "string", required=True, unique=True),
                NodeProperty("name", "string", required=True),
                NodeProperty("description", "string"),
                NodeProperty("member_count", "integer"),
                NodeProperty("cohesion_score", "float"),
                NodeProperty("created_at", "datetime"),
            ],
        )

    def _add_process_schema(self) -> None:
        """Add Process node schema."""
        self.nodes[NodeType.PROCESS] = NodeSchema(
            type=NodeType.PROCESS,
            label="Process",
            description="An execution flow from an entry point",
            properties=[
                NodeProperty("id", "string", required=True, unique=True),
                NodeProperty("name", "string", required=True),
                NodeProperty("entry_point", "string"),
                NodeProperty("description", "string"),
                NodeProperty("step_count", "integer"),
                NodeProperty("created_at", "datetime"),
            ],
        )

    def _add_issue_schema(self) -> None:
        """Add Issue node schema."""
        self.nodes[NodeType.ISSUE] = NodeSchema(
            type=NodeType.ISSUE,
            label="Issue",
            description="A code quality issue",
            properties=[
                NodeProperty("id", "string", required=True, unique=True),
                NodeProperty("type", "string", required=True, indexed=True),
                NodeProperty("severity", "string", required=True),
                NodeProperty("message", "string"),
                NodeProperty("line", "integer"),
                NodeProperty("file_path", "string"),
                NodeProperty("rule_id", "string"),
                NodeProperty("created_at", "datetime"),
            ],
        )

    def _add_relations(self) -> None:
        """Add relationship schemas."""
        self.relations = [
            RelationSchema(
                type=RelationType.CONTAINS,
                from_type=NodeType.REPOSITORY,
                to_type=NodeType.FILE,
                description="Repository contains file",
            ),
            RelationSchema(
                type=RelationType.DEFINES,
                from_type=NodeType.FILE,
                to_type=NodeType.CLASS,
                description="File defines class",
            ),
            RelationSchema(
                type=RelationType.DEFINES,
                from_type=NodeType.FILE,
                to_type=NodeType.FUNCTION,
                description="File defines function",
            ),
            RelationSchema(
                type=RelationType.DEFINES,
                from_type=NodeType.FILE,
                to_type=NodeType.VARIABLE,
                description="File defines variable",
            ),
            RelationSchema(
                type=RelationType.CALLS,
                from_type=NodeType.FUNCTION,
                to_type=NodeType.FUNCTION,
                properties=[
                    NodeProperty("confidence", "float"),
                    NodeProperty("line_number", "integer"),
                    NodeProperty("call_type", "string"),
                ],
                description="Function calls function",
            ),
            RelationSchema(
                type=RelationType.IMPORTS,
                from_type=NodeType.FILE,
                to_type=NodeType.IMPORT,
                description="File has import",
            ),
            RelationSchema(
                type=RelationType.RESOLVES_TO,
                from_type=NodeType.IMPORT,
                to_type=NodeType.FILE,
                description="Import resolves to file",
            ),
            RelationSchema(
                type=RelationType.EXTENDS,
                from_type=NodeType.CLASS,
                to_type=NodeType.CLASS,
                description="Class extends class",
            ),
            RelationSchema(
                type=RelationType.IMPLEMENTS,
                from_type=NodeType.CLASS,
                to_type=NodeType.CLASS,
                description="Class implements interface",
            ),
            RelationSchema(
                type=RelationType.USES_METACLASS,
                from_type=NodeType.CLASS,
                to_type=NodeType.CLASS,
                description="Class uses metaclass",
            ),
            RelationSchema(
                type=RelationType.HAS_METHOD,
                from_type=NodeType.CLASS,
                to_type=NodeType.FUNCTION,
                description="Class has method",
            ),
            RelationSchema(
                type=RelationType.REFERENCES,
                from_type=NodeType.FUNCTION,
                to_type=NodeType.VARIABLE,
                description="Function references variable",
            ),
            RelationSchema(
                type=RelationType.BELONGS_TO,
                from_type=NodeType.CLASS,
                to_type=NodeType.COMMUNITY,
                description="Class belongs to community",
            ),
            RelationSchema(
                type=RelationType.BELONGS_TO,
                from_type=NodeType.FUNCTION,
                to_type=NodeType.COMMUNITY,
                description="Function belongs to community",
            ),
            RelationSchema(
                type=RelationType.FLOWS_TO,
                from_type=NodeType.PROCESS,
                to_type=NodeType.PROCESS,
                properties=[
                    NodeProperty("order", "integer"),
                    NodeProperty("call_type", "string"),
                ],
                description="Process flows to process",
            ),
            RelationSchema(
                type=RelationType.HAS_ISSUE,
                from_type=NodeType.FILE,
                to_type=NodeType.ISSUE,
                description="File has issue",
            ),
            RelationSchema(
                type=RelationType.HAS_ISSUE,
                from_type=NodeType.FUNCTION,
                to_type=NodeType.ISSUE,
                description="Function has issue",
            ),
            RelationSchema(
                type=RelationType.HAS_ISSUE,
                from_type=NodeType.CLASS,
                to_type=NodeType.ISSUE,
                description="Class has issue",
            ),
            RelationSchema(
                type=RelationType.AFFECTS,
                from_type=NodeType.FUNCTION,
                to_type=NodeType.FUNCTION,
                properties=[
                    NodeProperty("impact_type", "string"),
                    NodeProperty("impact_score", "float"),
                ],
                description="Function affects function",
            ),
        ]

    def get_create_statements(self) -> list[str]:
        """Get all CREATE statements for constraints."""
        statements = []
        for node_schema in self.nodes.values():
            statements.append(node_schema.get_create_statement())
        return statements

    def get_index_statements(self) -> list[str]:
        """Get all index statements."""
        statements = []
        for node_schema in self.nodes.values():
            statements.extend(node_schema.get_index_statements())
        return statements

    def get_node_schema(self, node_type: NodeType) -> NodeSchema | None:
        """Get schema for a node type."""
        return self.nodes.get(node_type)

    def get_relation_schemas(
        self,
        from_type: NodeType | None = None,
        to_type: NodeType | None = None,
    ) -> list[RelationSchema]:
        """Get relation schemas filtered by types."""
        result = []
        for rel in self.relations:
            if from_type and rel.from_type != from_type:
                continue
            if to_type and rel.to_type != to_type:
                continue
            result.append(rel)
        return result

    def to_dict(self) -> dict[str, Any]:
        """Convert schema to dictionary."""
        return {
            "nodes": {
                node_type.value: {
                    "label": schema.label,
                    "description": schema.description,
                    "properties": [
                        {
                            "name": p.name,
                            "type": p.type,
                            "required": p.required,
                            "indexed": p.indexed,
                            "unique": p.unique,
                            "description": p.description,
                        }
                        for p in schema.properties
                    ],
                }
                for node_type, schema in self.nodes.items()
            },
            "relations": [
                {
                    "type": rel.type.value,
                    "from": rel.from_type.value,
                    "to": rel.to_type.value,
                    "description": rel.description,
                    "properties": [
                        {
                            "name": p.name,
                            "type": p.type,
                            "required": p.required,
                        }
                        for p in rel.properties
                    ],
                }
                for rel in self.relations
            ],
        }


DEFAULT_SCHEMA = GraphSchema()
