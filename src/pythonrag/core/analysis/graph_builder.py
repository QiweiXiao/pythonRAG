"""Graph builder for constructing the knowledge graph in Neo4j."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from pythonrag.core.analysis.call_analyzer import CallAnalyzer, CallRelation
from pythonrag.core.analysis.heritage_analyzer import HeritageAnalyzer, HeritageRelation, HeritageType
from pythonrag.core.analysis.import_analyzer import ImportAnalyzer, ImportRelation
from pythonrag.core.graph.schema import NodeType, RelationType
from pythonrag.core.parser.ast_parser import ASTParser, ParseResult, ClassInfo, FunctionInfo, VariableInfo
from pythonrag.storage.neo4j_client import Neo4jClient
from pythonrag.utils.file_walker import FileWalker, FileInfo, ScanResult

logger = logging.getLogger(__name__)


@dataclass
class BuildResult:
    """Result of building the knowledge graph."""

    repository_id: str
    total_files: int = 0
    total_classes: int = 0
    total_functions: int = 0
    total_variables: int = 0
    total_calls: int = 0
    total_inheritance: int = 0
    total_imports: int = 0
    errors: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0


@dataclass
class NodeBatch:
    """Batch of nodes to create."""

    node_type: NodeType
    properties_list: list[dict[str, Any]]


@dataclass
class RelationBatch:
    """Batch of relationships to create."""

    relation_type: RelationType
    relations: list[dict[str, Any]]


class GraphBuilder:
    """Builds the knowledge graph in Neo4j from analyzed Python code.

    This class orchestrates the entire graph building process:
    1. Scan files
    2. Parse code
    3. Analyze relationships
    4. Create nodes and relationships in Neo4j
    """

    def __init__(
        self,
        neo4j_client: Neo4jClient,
        batch_size: int = 1000,
    ) -> None:
        self._client = neo4j_client
        self._batch_size = batch_size
        self._parser = ASTParser()
        self._call_analyzer = CallAnalyzer()
        self._heritage_analyzer = HeritageAnalyzer()
        self._import_analyzer = ImportAnalyzer()
        self._file_walker = FileWalker()

        self._node_id_map: dict[str, str] = {}
        self._function_map: dict[str, FunctionInfo] = {}
        self._class_map: dict[str, ClassInfo] = {}

    def build_from_directory(
        self,
        root_path: Path,
        repo_name: str | None = None,
    ) -> BuildResult:
        """Build the knowledge graph from a directory.

        Args:
            root_path: Root directory of the Python project
            repo_name: Optional repository name

        Returns:
            BuildResult with statistics
        """
        start_time = datetime.now()
        result = BuildResult(repository_id=str(uuid4()))

        logger.info(f"Building knowledge graph for: {root_path}")

        scan_result = self._file_walker.scan_directory(root_path)
        result.total_files = scan_result.python_files

        repo_id = self._create_repository_node(
            name=repo_name or root_path.name,
            path=str(root_path),
            file_count=scan_result.python_files,
        )
        result.repository_id = repo_id

        for file_info in scan_result.files:
            if file_info.is_python:
                try:
                    self._process_file(file_info, repo_id, result)
                except Exception as e:
                    error_msg = f"Error processing {file_info.path}: {e}"
                    logger.error(error_msg)
                    result.errors.append(error_msg)

        self._create_relationships(result)

        result.duration_seconds = (datetime.now() - start_time).total_seconds()
        logger.info(f"Graph build completed in {result.duration_seconds:.2f}s")

        return result

    def _create_repository_node(
        self,
        name: str,
        path: str,
        file_count: int,
    ) -> str:
        """Create a repository node."""
        node_id = str(uuid4())
        self._client.create_node(
            NodeType.REPOSITORY,
            {
                "id": node_id,
                "name": name,
                "path": path,
                "file_count": file_count,
                "created_at": datetime.now().isoformat(),
            },
        )
        return node_id

    def _process_file(
        self,
        file_info: FileInfo,
        repo_id: str,
        result: BuildResult,
    ) -> None:
        """Process a single Python file."""
        parse_result = self._parser.parse_file(file_info.path)

        if parse_result.syntax_errors:
            for error in parse_result.syntax_errors:
                result.errors.append(f"{file_info.path}: {error}")
            return

        file_id = self._create_file_node(file_info, parse_result, repo_id)

        for cls in parse_result.classes:
            class_id = self._create_class_node(cls, file_id)
            self._class_map[cls.qualified_name] = cls
            result.total_classes += 1

        for func in parse_result.functions:
            func_id = self._create_function_node(func, file_id)
            self._function_map[func.qualified_name] = func
            result.total_functions += 1

        for var in parse_result.variables:
            self._create_variable_node(var, file_id)
            result.total_variables += 1

        call_result = self._call_analyzer.analyze_parse_result(parse_result)
        for call in call_result.calls:
            self._store_call_relation(call)
            result.total_calls += 1

        heritage_result = self._heritage_analyzer.analyze_parse_result(parse_result)
        for rel in heritage_result.relations:
            self._store_heritage_relation(rel)
            result.total_inheritance += 1

        import_result = self._import_analyzer.analyze_parse_result(parse_result)
        for imp in import_result.imports:
            self._store_import_relation(imp, file_id)
            result.total_imports += 1

    def _create_file_node(
        self,
        file_info: FileInfo,
        parse_result: ParseResult,
        repo_id: str,
    ) -> str:
        """Create a file node."""
        node_id = str(uuid4())

        self._client.create_node(
            NodeType.FILE,
            {
                "id": node_id,
                "path": str(file_info.path),
                "name": file_info.path.name,
                "module_name": file_info.module_name,
                "lines_count": len(file_info.read_content().splitlines()),
                "hash": file_info.hash,
                "python_version": parse_result.version_info.version.value,
                "docstring": parse_result.module_docstring,
            },
        )

        self._client.create_relation(
            RelationType.CONTAINS,
            repo_id,
            node_id,
        )

        self._node_id_map[f"file:{file_info.path}"] = node_id
        return node_id

    def _create_class_node(
        self,
        cls: ClassInfo,
        file_id: str,
    ) -> str:
        """Create a class node."""
        node_id = str(uuid4())

        self._client.create_node(
            NodeType.CLASS,
            {
                "id": node_id,
                "name": cls.name,
                "qualified_name": cls.qualified_name,
                "docstring": cls.docstring,
                "line_start": cls.line_start,
                "line_end": cls.line_end,
                "bases": cls.bases,
                "decorators": cls.decorators,
                "metaclass": cls.metaclass,
                "has_metaclass": cls.has_metaclass,
            },
        )

        self._client.create_relation(
            RelationType.DEFINES,
            file_id,
            node_id,
        )

        for method in cls.methods:
            method_id = self._create_function_node(method, file_id, is_method=True)
            self._client.create_relation(
                RelationType.HAS_METHOD,
                node_id,
                method_id,
            )

        self._node_id_map[f"class:{cls.qualified_name}"] = node_id
        return node_id

    def _create_function_node(
        self,
        func: FunctionInfo,
        file_id: str,
        is_method: bool = False,
    ) -> str:
        """Create a function node."""
        node_id = str(uuid4())

        self._client.create_node(
            NodeType.FUNCTION,
            {
                "id": node_id,
                "name": func.name,
                "qualified_name": func.qualified_name,
                "docstring": func.docstring,
                "line_start": func.line_start,
                "line_end": func.line_end,
                "is_async": func.is_async,
                "is_method": is_method,
                "decorators": func.decorators,
                "parameters": func.parameters,
                "returns": func.returns,
            },
        )

        if not is_method:
            self._client.create_relation(
                RelationType.DEFINES,
                file_id,
                node_id,
            )

        self._node_id_map[f"function:{func.qualified_name}"] = node_id
        return node_id

    def _create_variable_node(
        self,
        var: VariableInfo,
        file_id: str,
    ) -> str:
        """Create a variable node."""
        node_id = str(uuid4())

        self._client.create_node(
            NodeType.VARIABLE,
            {
                "id": node_id,
                "name": var.name,
                "qualified_name": var.qualified_name,
                "line": var.line,
                "inferred_type": var.inferred_type,
                "scope": var.scope,
            },
        )

        self._client.create_relation(
            RelationType.DEFINES,
            file_id,
            node_id,
        )

        self._node_id_map[f"variable:{var.qualified_name}"] = node_id
        return node_id

    def _store_call_relation(self, call: CallRelation) -> None:
        """Store a call relationship for later creation."""
        key = f"call:{call.caller_qualified_name}:{call.callee_name}"
        self._node_id_map[key] = call

    def _store_heritage_relation(self, rel: HeritageRelation) -> None:
        """Store a heritage relationship for later creation."""
        key = f"heritage:{rel.child_qualified_name}:{rel.parent_name}"
        self._node_id_map[key] = rel

    def _store_import_relation(self, imp: ImportRelation, file_id: str) -> None:
        """Store an import relationship for later creation."""
        key = f"import:{file_id}:{imp.module}"
        self._node_id_map[key] = imp

    def _create_relationships(self, result: BuildResult) -> None:
        """Create all stored relationships in Neo4j."""
        for key, value in self._node_id_map.items():
            if key.startswith("call:"):
                self._create_call_relationship(value)
            elif key.startswith("heritage:"):
                self._create_heritage_relationship(value)
            elif key.startswith("import:"):
                self._create_import_relationship(value)

    def _create_call_relationship(self, call: CallRelation) -> None:
        """Create a CALLS relationship in Neo4j."""
        caller_id = self._node_id_map.get(f"function:{call.caller_qualified_name}")
        if not caller_id:
            return

        callee_id = self._node_id_map.get(f"function:{call.callee_qualified_name}")
        if not callee_id:
            callee_id = self._node_id_map.get(f"function:{call.callee_name}")

        if not callee_id:
            return

        self._client.create_relation(
            RelationType.CALLS,
            caller_id,
            callee_id,
            {
                "confidence": call.confidence,
                "line_number": call.line_number,
                "call_type": call.call_type,
            },
        )

    def _create_heritage_relationship(self, rel: HeritageRelation) -> None:
        """Create an EXTENDS/IMPLEMENTS/USES_METACLASS relationship."""
        child_id = self._node_id_map.get(f"class:{rel.child_qualified_name}")
        if not child_id:
            return

        parent_id = self._node_id_map.get(f"class:{rel.parent_qualified_name}")
        if not parent_id:
            parent_id = self._node_id_map.get(f"class:{rel.parent_name}")

        if not parent_id:
            return

        if rel.heritage_type == HeritageType.EXTENDS:
            relation_type = RelationType.EXTENDS
        elif rel.heritage_type == HeritageType.IMPLEMENTS:
            relation_type = RelationType.IMPLEMENTS
        else:
            relation_type = RelationType.USES_METACLASS

        self._client.create_relation(
            relation_type,
            child_id,
            parent_id,
            {
                "confidence": rel.confidence,
                "line_number": rel.line_number,
            },
        )

    def _create_import_relationship(self, imp: ImportRelation) -> None:
        """Create an IMPORTS relationship."""
        file_id = self._node_id_map.get(f"file:{imp.source_file}")
        if not file_id:
            return

        import_id = str(uuid4())
        self._client.create_node(
            NodeType.IMPORT,
            {
                "id": import_id,
                "module": imp.module,
                "alias": imp.alias,
                "names": imp.imported_names,
                "is_from_import": imp.is_from_import,
                "level": imp.level,
                "line": imp.line_number,
            },
        )

        self._client.create_relation(
            RelationType.IMPORTS,
            file_id,
            import_id,
        )

        if imp.resolved_path:
            target_file_id = self._node_id_map.get(f"file:{imp.resolved_path}")
            if target_file_id:
                self._client.create_relation(
                    RelationType.RESOLVES_TO,
                    import_id,
                    target_file_id,
                )

    def get_statistics(self) -> dict[str, Any]:
        """Get statistics about the built graph."""
        if not self._client.is_connected():
            return {}

        stats = {}

        for node_type in NodeType:
            nodes = self._client.find_nodes(node_type, limit=1)
            query = f"MATCH (n:{node_type.value}) RETURN count(n) as count"
            result = self._client.run_query_single(query)
            stats[f"{node_type.value.lower()}_count"] = result["count"] if result else 0

        for rel_type in RelationType:
            query = f"MATCH ()-[r:{rel_type.value}]->() RETURN count(r) as count"
            result = self._client.run_query_single(query)
            stats[f"{rel_type.value.lower()}_count"] = result["count"] if result else 0

        return stats
