"""Python 2.7 compatible type inference."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple


@dataclass
class InferredType:
    """An inferred type with confidence."""
    type_name: str
    confidence: float
    source: str  # "docstring", "assignment", "naming", "return"


@dataclass
class DocstringType:
    """Type information extracted from docstring."""
    param_name: str
    type_name: str
    style: str  # "epydoc", "sphinx", "google", "numpy"


class Python2TypeInferencer:
    """Infer types for Python 2.7 code without type annotations."""

    # Naming convention patterns
    TYPE_PATTERNS = {
        # service -> Service
        r"^([a-z]+)_(service|handler|manager|controller|factory|client|repo|repository)$": 
            lambda m: f"{m.group(2).title()}{m.group(1).title()}",
        # user_service -> UserService
        r"^([a-z]+)_([a-z]+)$": 
            lambda m: f"{m.group(1).title()}{m.group(2).title()}",
        # db -> Database
        r"^(db|conn|ctx|cfg|config)$": 
            lambda m: {"db": "Database", "conn": "Connection", 
                       "ctx": "Context", "cfg": "Config", "config": "Config"}.get(m.group(1), m.group(1).title()),
    }

    def __init__(self):
        self.assignment_types: Dict[str, InferredType] = {}
        self.return_types: Dict[str, List[str]] = {}
        self.method_map: Dict[str, List[str]] = {}  # method_name -> [class_names]

    def infer_from_docstring(
        self, 
        docstring: str, 
        func_name: str = ""
    ) -> List[DocstringType]:
        """Extract type information from docstring."""
        if not docstring:
            return []

        types = []

        # Epydoc style: @type param: Type
        epydoc_pattern = r"@type\s+(\w+):\s*([\w.]+)"
        for match in re.finditer(epydoc_pattern, docstring):
            types.append(DocstringType(
                param_name=match.group(1),
                type_name=match.group(2),
                style="epydoc"
            ))

        # Epydoc style: @param param: Description @type param: Type
        epydoc_param_pattern = r"@param\s+(\w+):[^@]*@type\s+\1:\s*([\w.]+)"
        for match in re.finditer(epydoc_param_pattern, docstring):
            types.append(DocstringType(
                param_name=match.group(1),
                type_name=match.group(2),
                style="epydoc"
            ))

        # Sphinx/Google style: Args:\n    param (Type): Description
        sphinx_pattern = r":param\s+(\w+)\s+\(([\w.]+)\)"
        for match in re.finditer(sphinx_pattern, docstring):
            types.append(DocstringType(
                param_name=match.group(1),
                type_name=match.group(2),
                style="sphinx"
            ))

        # Google style: Args:\n    param (Type): Description
        google_pattern = r"Args:\s*\n(?:\s+\w+\s+\([\w.]+\):[^\n]*\n)*\s+(\w+)\s+\(([\w.]+)\)"
        for match in re.finditer(google_pattern, docstring):
            types.append(DocstringType(
                param_name=match.group(1),
                type_name=match.group(2),
                style="google"
            ))

        # Simple pattern: param (Type) anywhere
        simple_pattern = r"\b(\w+)\s*\(([\w.]+)\):"
        for match in re.finditer(simple_pattern, docstring):
            types.append(DocstringType(
                param_name=match.group(1),
                type_name=match.group(2),
                style="simple"
            ))

        # Return type: @rtype: Type or :returns: Type or Returns:\n    Type:
        rtype_patterns = [
            r"@rtype:\s*([\w.]+)",
            r":rtype:\s*([\w.]+)",
            r":returns?:\s*([\w.]+)",
            r"Returns:\s*\n\s+([\w.]+):",
        ]
        for pattern in rtype_patterns:
            match = re.search(pattern, docstring)
            if match:
                types.append(DocstringType(
                    param_name="__return__",
                    type_name=match.group(1),
                    style="return"
                ))
                break

        return types

    def infer_from_assignment(
        self, 
        target_name: str, 
        value_node: ast.AST
    ) -> Optional[InferredType]:
        """Infer type from assignment statement."""
        
        # x = ClassName()
        if isinstance(value_node, ast.Call):
            if isinstance(value_node.func, ast.Name):
                return InferredType(
                    type_name=value_node.func.id,
                    confidence=0.9,
                    source="assignment"
                )
            elif isinstance(value_node.func, ast.Attribute):
                return InferredType(
                    type_name=f"{self._get_attr_chain(value_node.func)}",
                    confidence=0.85,
                    source="assignment"
                )

        # x = ClassName  (alias)
        if isinstance(value_node, ast.Name):
            return InferredType(
                type_name=value_node.id,
                confidence=0.7,
                source="assignment"
            )

        # x = other_var  (propagate)
        if isinstance(value_node, ast.Name):
            if value_node.id in self.assignment_types:
                existing = self.assignment_types[value_node.id]
                return InferredType(
                    type_name=existing.type_name,
                    confidence=existing.confidence * 0.9,
                    source="propagation"
                )

        return None

    def infer_from_naming(self, name: str) -> Optional[InferredType]:
        """Infer type from variable naming convention."""
        for pattern, converter in self.TYPE_PATTERNS.items():
            match = re.match(pattern, name)
            if match:
                type_name = converter(match)
                return InferredType(
                    type_name=type_name,
                    confidence=0.3,
                    source="naming"
                )
        return None

    def infer_from_return(
        self, 
        func_name: str,
        return_node: ast.Return,
        known_types: Dict[str, InferredType]
    ) -> Optional[str]:
        """Infer return type from return statement."""
        if return_node.value is None:
            return "None"

        value = return_node.value

        # return ClassName()
        if isinstance(value, ast.Call):
            if isinstance(value.func, ast.Name):
                return value.func.id
            elif isinstance(value.func, ast.Attribute):
                return self._get_attr_chain(value.func)

        # return variable
        if isinstance(value, ast.Name):
            if value.id in known_types:
                return known_types[value.id].type_name
            return value.id  # Might be a type alias

        # return self
        if isinstance(value, ast.Name) and value.id == "self":
            return "__self__"

        return None

    def analyze_method_implementations(
        self, 
        tree: ast.AST
    ) -> Dict[str, List[str]]:
        """Find all classes that implement a method.

        Returns:
            Dict mapping method_name -> list of class names
        """
        method_map: Dict[str, List[str]] = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                class_name = node.name
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        method_name = item.name
                        if method_name not in method_map:
                            method_map[method_name] = []
                        method_map[method_name].append(class_name)

        return method_map

    def _get_attr_chain(self, node: ast.Attribute) -> str:
        """Get full attribute chain (a.b.c)."""
        if isinstance(node.value, ast.Name):
            return f"{node.value.id}.{node.attr}"
        elif isinstance(node.value, ast.Attribute):
            return f"{self._get_attr_chain(node.value)}.{node.attr}"
        return node.attr


class FactoryPatternAnalyzer:
    """Analyze factory and registry patterns."""

    def __init__(self):
        self.registry: Dict[str, List[str]] = {}  # factory_name -> registered_types
        self.method_implementors: Dict[str, List[str]] = {}  # method -> classes

    def analyze_factory_function(
        self, 
        func_node: ast.FunctionDef,
        inferencer: Python2TypeInferencer
    ) -> Optional[str]:
        """Analyze a factory function to determine return type.

        Example:
            def getSphereBaseBySpaceNo(spaceNo):
                return sphere_registry[spaceNo]
        """
        # Check docstring for return type
        docstring = ast.get_docstring(func_node)
        if docstring:
            types = inferencer.infer_from_docstring(docstring)
            for t in types:
                if t.param_name == "__return__":
                    return t.type_name

        # Analyze return statements
        for node in ast.walk(func_node):
            if isinstance(node, ast.Return):
                return_type = inferencer.infer_from_return(
                    func_node.name, node, {}
                )
                if return_type:
                    return return_type

        return None

    def analyze_registry_pattern(
        self, 
        tree: ast.AST
    ) -> Dict[str, Dict[str, str]]:
        """Analyze registry patterns.

        Example:
            sphere_registry = {
                "space1": SpaceSphere,
                "space2": EarthSphere,
            }
        """
        registries: Dict[str, Dict[str, str]] = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        var_name = target.id
                        if "registry" in var_name.lower() or "map" in var_name.lower():
                            if isinstance(node.value, ast.Dict):
                                registries[var_name] = {}
                                for key, value in zip(node.value.keys, node.value.values):
                                    if isinstance(key, ast.Constant):
                                        key_str = str(key.value)
                                        if isinstance(value, ast.Name):
                                            registries[var_name][key_str] = value.id

        return registries

    def analyze_factory_calls(
        self,
        call_node: ast.Call,
        factory_return_types: Dict[str, str],
        method_implementors: Dict[str, List[str]]
    ) -> Tuple[str, List[str], float]:
        """Analyze a chained factory call.

        getSphereBaseBySpaceNo(spaceNo).callSpaceBaseMethod(args)

        Returns:
            Tuple of (factory_name, possible_classes, confidence)
        """
        if not isinstance(call_node.func, ast.Attribute):
            return ("", [], 0.0)

        method_name = call_node.func.attr
        factory_call = call_node.func.value

        if not isinstance(factory_call, ast.Call):
            return ("", [], 0.0)

        if not isinstance(factory_call.func, ast.Name):
            return ("", [], 0.0)

        factory_name = factory_call.func.id

        # Check if we know the factory's return type
        if factory_name in factory_return_types:
            return_type = factory_return_types[factory_name]
            return (factory_name, [return_type], 0.8)

        # Check if we know which classes implement this method
        if method_name in method_implementors:
            implementors = method_implementors[method_name]
            return (factory_name, implementors, 0.5)

        return (factory_name, [], 0.1)


def analyze_python2_code():
    """Example of analyzing Python 2.7 code."""
    code = '''
class SpaceSphere:
    """Space sphere entity."""
    
    def callSpaceBaseMethod(self, args):
        """Handle space method."""
        return "space"

class EarthSphere:
    """Earth sphere entity."""
    
    def callSpaceBaseMethod(self, args):
        """Handle earth method."""
        return "earth"

class WaterSphere:
    """Water sphere entity."""
    
    def callSpaceBaseMethod(self, args):
        """Handle water method."""
        return "water"

# Registry pattern
sphere_registry = {
    "space": SpaceSphere,
    "earth": EarthSphere,
    "water": WaterSphere,
}

def getSphereBaseBySpaceNo(spaceNo):
    """Get sphere base by space number.
    
    @param spaceNo: The space number
    @type spaceNo: str
    @rtype: SpaceSphere
    @return: The sphere instance
    """
    return sphere_registry.get(spaceNo)()

def process_request(spaceNo, args):
    """Process a request.
    
    @type spaceNo: str
    @type args: dict
    @rtype: str
    """
    result = getSphereBaseBySpaceNo(spaceNo).callSpaceBaseMethod(args)
    return result

def main():
    """Main entry point."""
    user_service = UserService()  # Naming convention
    db = Database()  # Naming convention
    result = process_request("space", {"action": "test"})
'''
    
    tree = ast.parse(code)
    inferencer = Python2TypeInferencer()
    factory_analyzer = FactoryPatternAnalyzer()

    # Analyze method implementations
    method_map = inferencer.analyze_method_implementations(tree)
    print("Method implementations:")
    for method, classes in method_map.items():
        print(f"  {method}: {classes}")

    # Analyze registries
    registries = factory_analyzer.analyze_registry_pattern(tree)
    print("\nRegistries found:")
    for name, mapping in registries.items():
        print(f"  {name}: {mapping}")

    # Analyze factory functions
    print("\nFactory analysis:")
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            return_type = factory_analyzer.analyze_factory_function(node, inferencer)
            if return_type:
                print(f"  {node.name} returns: {return_type}")

    # Analyze docstrings
    print("\nDocstring type extraction:")
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            docstring = ast.get_docstring(node)
            if docstring:
                types = inferencer.infer_from_docstring(docstring)
                if types:
                    print(f"  {node.name}:")
                    for t in types:
                        print(f"    {t.param_name}: {t.type_name} ({t.style})")


if __name__ == "__main__":
    analyze_python2_code()
