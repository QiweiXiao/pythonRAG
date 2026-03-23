"""Runtime data mapping analyzer for PythonRAG.

Handles cases where type information depends on runtime data:
- Data tables (SD.data, sphereDict)
- Configuration files
- Database lookups
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class DataTableMapping:
    """Mapping from data table key to type/module name."""
    table_name: str
    key: str
    value: str
    source: str  # "code", "config", "user"


@dataclass
class FactoryReturnMapping:
    """Mapping from factory function to return types."""
    factory_name: str
    param_name: str  # Parameter that determines return type
    data_table: str  # Data table to lookup
    key_field: str   # Field in data table that contains type name
    confidence: float = 0.7


@dataclass
class RuntimeMappingConfig:
    """Configuration for runtime mapping."""
    factory_returns: Dict[str, str] = field(default_factory=dict)
    data_tables: Dict[str, Dict[str, str]] = field(default_factory=dict)
    naming_patterns: Dict[str, str] = field(default_factory=dict)
    module_paths: Dict[str, List[str]] = field(default_factory=dict)


class RuntimeMappingAnalyzer:
    """Analyze runtime data dependencies."""

    def __init__(self, config: RuntimeMappingConfig | None = None):
        self.config = config or RuntimeMappingConfig()
        self.data_tables: Dict[str, Dict[str, Any]] = {}
        self.factory_chains: Dict[str, List[str]] = {}

    def load_data_table_from_code(
        self, 
        tree: ast.AST, 
        table_name: str
    ) -> Dict[str, Any]:
        """Extract data table values from code.

        Example:
            sphereDict = {
                "1001": {"name": "SpaceSphere"},
                "1002": {"name": "EarthSphere"},
            }
        """
        result = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        if target.id == table_name or table_name.endswith(f".{target.id}"):
                            if isinstance(node.value, ast.Dict):
                                result = self._extract_dict(node.value)

        return result

    def _extract_dict(self, dict_node: ast.Dict) -> Dict[str, Any]:
        """Extract dictionary values from AST."""
        result = {}
        for key, value in zip(dict_node.keys, dict_node.values):
            if isinstance(key, ast.Constant):
                key_str = str(key.value)
                result[key_str] = self._extract_value(value)
        return result

    def _extract_value(self, node: ast.AST) -> Any:
        """Extract value from AST node."""
        if isinstance(node, ast.Constant):
            return node.value
        elif isinstance(node, ast.Dict):
            return self._extract_dict(node)
        elif isinstance(node, ast.List):
            return [self._extract_value(elt) for elt in node.elts]
        elif isinstance(node, ast.Name):
            return node.id
        return None

    def analyze_factory_chain(
        self,
        tree: ast.AST,
        factory_name: str
    ) -> Tuple[str, str, str] | None:
        """Analyze factory function to find data dependency.

        Returns:
            Tuple of (param_name, data_table, key_field) or None

        Example:
            def getSphereBaseBySphereNo(sphereNo):
                sphereName = formula.whatSphereName(sphereNo)
                return getGlobalBase(sphereName)

            # Returns: ("sphereNo", "formula.whatSphereName", "name")
        """
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == factory_name:
                return self._analyze_factory_body(node)

        return None

    def _analyze_factory_body(
        self, 
        func_node: ast.FunctionDef
    ) -> Tuple[str, str, str] | None:
        """Analyze factory function body."""
        param_name = None
        data_source = None
        key_field = None

        # Get first parameter
        if func_node.args.args:
            param_name = func_node.args.args[0].arg

        # Analyze function body
        for stmt in func_node.body:
            if isinstance(stmt, ast.Assign):
                # sphereName = formula.whatSphereName(sphereNo)
                if isinstance(stmt.value, ast.Call):
                    if isinstance(stmt.value.func, ast.Attribute):
                        data_source = f"{self._get_attr_chain(stmt.value.func)}"
                        if stmt.value.args:
                            key_field = stmt.targets[0].id if isinstance(stmt.targets[0], ast.Name) else None

        if param_name and data_source:
            return (param_name, data_source, key_field or "name")

        return None

    def trace_data_dependency(
        self,
        tree: ast.AST,
        data_source: str
    ) -> Tuple[str, str] | None:
        """Trace data source to find the actual data table.

        Example:
            formula.whatSphereName -> SD.data or sphereDict
        """
        # Parse data_source: "formula.whatSphereName"
        parts = data_source.split(".")
        if len(parts) < 2:
            return None

        module_name = parts[0]
        func_name = parts[1]

        # Find the function definition
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == func_name:
                return self._find_data_table_access(node)

        return None

    def _find_data_table_access(
        self, 
        func_node: ast.FunctionDef
    ) -> Tuple[str, str] | None:
        """Find data table access in function.

        Example:
            def whatSphereName(sphereNo):
                sd = SD.data[sphereNo]
                return sd['name'] or const.sphereDict[sphereNo]['name']

            # Returns: ("SD.data", "name") or ("const.sphereDict", "name")
        """
        for node in ast.walk(func_node):
            # SD.data[sphereNo]
            if isinstance(node, ast.Subscript):
                if isinstance(node.value, ast.Attribute):
                    table_name = self._get_attr_chain(node.value)
                    # Check what field is accessed
                    if isinstance(node.slice, ast.Constant):
                        return (table_name, str(node.slice.value))
                    return (table_name, "unknown")

            # sd['name']
            if isinstance(node, ast.Subscript):
                if isinstance(node.value, ast.Name) and isinstance(node.slice, ast.Constant):
                    field_name = str(node.slice.value)
                    # Try to trace back to the data table
                    # This is simplified - real implementation would need data flow analysis

        return None

    def _get_attr_chain(self, node: ast.Attribute) -> str:
        """Get full attribute chain."""
        if isinstance(node.value, ast.Name):
            return f"{node.value.id}.{node.attr}"
        elif isinstance(node.value, ast.Attribute):
            return f"{self._get_attr_chain(node.value)}.{node.attr}"
        return node.attr

    def resolve_factory_call(
        self,
        factory_name: str,
        param_value: str | None = None
    ) -> List[Tuple[str, float]]:
        """Resolve a factory call to possible return types.

        Returns:
            List of (type_name, confidence) tuples
        """
        results = []

        # Check config for explicit mapping
        if factory_name in self.config.factory_returns:
            return_type = self.config.factory_returns[factory_name]
            results.append((return_type, 0.9))

        # Check data tables
        for table_name, table_data in self.data_tables.items():
            if param_value and param_value in table_data:
                entry = table_data[param_value]
                if isinstance(entry, dict) and "name" in entry:
                    results.append((entry["name"], 0.7))
                elif isinstance(entry, str):
                    results.append((entry, 0.7))

        # Check config data tables
        for table_name, table_data in self.config.data_tables.items():
            if param_value and param_value in table_data:
                results.append((table_data[param_value], 0.8))

        return results

    def find_module_by_name(
        self,
        type_name: str,
        search_paths: List[str] | None = None
    ) -> List[Path]:
        """Find Python module file by type name.

        Example:
            type_name = "SpaceSphere"
            search_paths = ["game/spheres/", "entities/spheres/"]

            Returns: ["game/spheres/SpaceSphere.py"]
        """
        results = []
        paths = search_paths or list(self.config.module_paths.get("default", ["."]))

        for base_path in paths:
            module_file = Path(base_path) / f"{type_name}.py"
            if module_file.exists():
                results.append(module_file)

        return results


def create_mapping_from_user_input(
    factory_name: str,
    data_table: Dict[str, str],
    key_field: str = "name"
) -> RuntimeMappingConfig:
    """Create mapping config from user-provided data table.

    Usage:
        config = create_mapping_from_user_input(
            factory_name="getSphereBaseBySphereNo",
            data_table={
                "1001": "SpaceSphere",
                "1002": "EarthSphere",
                "1003": "WaterSphere",
            }
        )
    """
    return RuntimeMappingConfig(
        factory_returns={factory_name: "SphereBase"},
        data_tables={f"{factory_name}_mapping": data_table},
    )


def analyze_runtime_example():
    """Example of analyzing runtime data dependencies."""
    code = '''
# Data tables defined in code
sphereDict = {
    "1001": {"name": "SpaceSphere", "module": "game.spheres.space"},
    "1002": {"name": "EarthSphere", "module": "game.spheres.earth"},
    "1003": {"name": "WaterSphere", "module": "game.spheres.water"},
}

SD_DATA = {
    "1001": {"name": "SpaceSphere"},
    "1002": {"name": "EarthSphere"},
}

def whatSphereName(sphereNo):
    """Get sphere name from sphere number."""
    if sphereNo not in SD_DATA:
        return ""
    
    sd = SD_DATA[sphereNo]
    if sd['name'] == '':
        return sphereDict[sphereNo]['name']
    else:
        return sd['name']

def getSphereBaseBySphereNo(sphereNo):
    """Get sphere base by sphere number."""
    sphereName = whatSphereName(sphereNo)
    return getGlobalBase(sphereName)

def getGlobalBase(name):
    """Get global base by name."""
    # Dynamic import based on name
    module = __import__(f"game.spheres.{name.lower()}")
    return getattr(module, name)()
'''

    tree = ast.parse(code)
    analyzer = RuntimeMappingAnalyzer()

    # Extract data tables from code
    sphere_dict = analyzer.load_data_table_from_code(tree, "sphereDict")
    print("Extracted sphereDict:")
    for key, value in sphere_dict.items():
        print(f"  {key}: {value}")

    # Analyze factory chain
    chain = analyzer.analyze_factory_chain(tree, "getSphereBaseBySphereNo")
    if chain:
        print(f"\nFactory chain for getSphereBaseBySphereNo:")
        print(f"  Parameter: {chain[0]}")
        print(f"  Data source: {chain[1]}")
        print(f"  Key field: {chain[2]}")

    # Resolve a factory call
    analyzer.data_tables["sphereDict"] = sphere_dict
    results = analyzer.resolve_factory_call("getSphereBaseBySphereNo", "1001")
    print(f"\nResolved getSphereBaseBySphereNo('1001'):")
    for type_name, confidence in results:
        print(f"  {type_name} (confidence: {confidence})")


if __name__ == "__main__":
    analyze_runtime_example()
