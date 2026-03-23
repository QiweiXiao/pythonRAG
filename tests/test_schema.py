"""Tests for graph schema."""

import pytest

from pythonrag.core.graph.schema import (
    GraphSchema,
    NodeType,
    RelationType,
    NodeSchema,
    NodeProperty,
    RelationSchema,
    DEFAULT_SCHEMA,
)


class TestNodeType:
    """Tests for NodeType enum."""

    def test_node_type_values(self) -> None:
        assert NodeType.REPOSITORY.value == "Repository"
        assert NodeType.FILE.value == "File"
        assert NodeType.CLASS.value == "Class"
        assert NodeType.FUNCTION.value == "Function"
        assert NodeType.VARIABLE.value == "Variable"
        assert NodeType.IMPORT.value == "Import"
        assert NodeType.COMMUNITY.value == "Community"
        assert NodeType.PROCESS.value == "Process"
        assert NodeType.ISSUE.value == "Issue"


class TestRelationType:
    """Tests for RelationType enum."""

    def test_relation_type_values(self) -> None:
        assert RelationType.CONTAINS.value == "CONTAINS"
        assert RelationType.CALLS.value == "CALLS"
        assert RelationType.EXTENDS.value == "EXTENDS"
        assert RelationType.USES_METACLASS.value == "USES_METACLASS"
        assert RelationType.IMPLEMENTS.value == "IMPLEMENTS"


class TestNodeProperty:
    """Tests for NodeProperty."""

    def test_node_property_creation(self) -> None:
        prop = NodeProperty(
            name="test",
            type="string",
            required=True,
            indexed=True,
            unique=True,
            description="Test property",
        )

        assert prop.name == "test"
        assert prop.type == "string"
        assert prop.required is True
        assert prop.indexed is True
        assert prop.unique is True
        assert prop.description == "Test property"


class TestNodeSchema:
    """Tests for NodeSchema."""

    def test_get_create_statement(self) -> None:
        schema = NodeSchema(
            type=NodeType.CLASS,
            label="Class",
            properties=[
                NodeProperty("id", "string", required=True, unique=True),
                NodeProperty("name", "string", required=True, indexed=True),
            ],
        )

        statement = schema.get_create_statement()
        assert "CREATE CONSTRAINT" in statement
        assert "Class" in statement
        assert "id IS UNIQUE" in statement

    def test_get_index_statements(self) -> None:
        schema = NodeSchema(
            type=NodeType.CLASS,
            label="Class",
            properties=[
                NodeProperty("id", "string", unique=True),
                NodeProperty("name", "string", indexed=True),
                NodeProperty("docstring", "string", indexed=False),
            ],
        )

        statements = schema.get_index_statements()
        assert len(statements) == 1
        assert "name" in statements[0]


class TestGraphSchema:
    """Tests for GraphSchema."""

    def test_default_schema_initialization(self) -> None:
        schema = DEFAULT_SCHEMA

        assert NodeType.REPOSITORY in schema.nodes
        assert NodeType.FILE in schema.nodes
        assert NodeType.CLASS in schema.nodes
        assert NodeType.FUNCTION in schema.nodes

    def test_get_create_statements(self) -> None:
        schema = GraphSchema()
        statements = schema.get_create_statements()

        assert len(statements) > 0
        for stmt in statements:
            assert "CREATE CONSTRAINT" in stmt

    def test_get_index_statements(self) -> None:
        schema = GraphSchema()
        statements = schema.get_index_statements()

        assert len(statements) > 0
        for stmt in statements:
            assert "CREATE INDEX" in stmt

    def test_get_node_schema(self) -> None:
        schema = GraphSchema()
        node_schema = schema.get_node_schema(NodeType.CLASS)

        assert node_schema is not None
        assert node_schema.label == "Class"
        assert any(p.name == "name" for p in node_schema.properties)
        assert any(p.name == "metaclass" for p in node_schema.properties)

    def test_get_relation_schemas(self) -> None:
        schema = GraphSchema()

        all_relations = schema.get_relation_schemas()
        assert len(all_relations) > 0

        call_relations = schema.get_relation_schemas(from_type=NodeType.FUNCTION)
        assert all(r.from_type == NodeType.FUNCTION for r in call_relations)

        extends_relations = schema.get_relation_schemas(to_type=NodeType.CLASS)
        assert all(r.to_type == NodeType.CLASS for r in extends_relations)

    def test_class_has_metaclass_properties(self) -> None:
        schema = GraphSchema()
        class_schema = schema.get_node_schema(NodeType.CLASS)

        property_names = [p.name for p in class_schema.properties]
        assert "metaclass" in property_names
        assert "has_metaclass" in property_names

    def test_function_has_complexity(self) -> None:
        schema = GraphSchema()
        func_schema = schema.get_node_schema(NodeType.FUNCTION)

        property_names = [p.name for p in func_schema.properties]
        assert "complexity" in property_names

    def test_to_dict(self) -> None:
        schema = GraphSchema()
        data = schema.to_dict()

        assert "nodes" in data
        assert "relations" in data
        assert "Repository" in data["nodes"]
        assert len(data["relations"]) > 0

    def test_uses_metaclass_relation(self) -> None:
        schema = GraphSchema()
        metaclass_relations = [
            r for r in schema.relations
            if r.type == RelationType.USES_METACLASS
        ]

        assert len(metaclass_relations) == 1
        rel = metaclass_relations[0]
        assert rel.from_type == NodeType.CLASS
        assert rel.to_type == NodeType.CLASS
        assert rel.description == "Class uses metaclass"


class TestRelationSchema:
    """Tests for RelationSchema."""

    def test_relation_with_properties(self) -> None:
        schema = RelationSchema(
            type=RelationType.CALLS,
            from_type=NodeType.FUNCTION,
            to_type=NodeType.FUNCTION,
            properties=[
                NodeProperty("confidence", "float"),
                NodeProperty("line_number", "integer"),
            ],
            description="Function calls function",
        )

        assert schema.type == RelationType.CALLS
        assert len(schema.properties) == 2
        assert schema.properties[0].name == "confidence"
