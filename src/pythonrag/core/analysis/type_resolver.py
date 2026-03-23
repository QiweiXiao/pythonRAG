"""Type-aware call resolver for Python code."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set


@dataclass
class TypeHint:
    """A type hint for a variable or parameter."""
    name: str
    type_name: str
    module: str | None = None
    line: int = 0


@dataclass
class ImportInfo:
    """Import information for name resolution."""
    name: str
    module: str
    alias: str | None = None
    is_from_import: bool = False


@dataclass
class TypeContext:
    """Type context for a code scope."""
    imports: Dict[str, ImportInfo] = field(default_factory=dict)
    type_hints: Dict[str, TypeHint] = field(default_factory=dict)
    variable_types: Dict[str, str] = field(default_factory=dict)
    class_context: str | None = None


class TypeAwareResolver:
    """Resolves function/method calls using type information."""

    def __init__(self):
        self.contexts: Dict[str, TypeContext] = {}
        self._current_file: str = ""
        self._current_context: TypeContext | None = None

    def analyze_file(self, tree: ast.AST, file_path: str) -> TypeContext:
        """Analyze a file and extract type information."""
        context = TypeContext()
        self._current_file = file_path
        self._current_context = context

        # First pass: collect imports
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self._process_import(node, context)
            elif isinstance(node, ast.ImportFrom):
                self._process_from_import(node, context)

        # Second pass: collect type hints
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                self._process_function(node, context)
            elif isinstance(node, ast.ClassDef):
                self._process_class(node, context)
            elif isinstance(node, ast.AnnAssign):
                self._process_annotated_assignment(node, context)

        self.contexts[file_path] = context
        return context

    def _process_import(self, node: ast.Import, context: TypeContext):
        """Process import statement."""
        for alias in node.names:
            name = alias.asname or alias.name
            context.imports[name] = ImportInfo(
                name=alias.name,
                module=alias.name,
                alias=alias.asname,
                is_from_import=False,
            )

    def _process_from_import(self, node: ast.ImportFrom, context: TypeContext):
        """Process from ... import statement."""
        module = node.module or ""
        for alias in node.names:
            name = alias.asname or alias.name
            context.imports[name] = ImportInfo(
                name=alias.name,
                module=module,
                alias=alias.asname,
                is_from_import=True,
            )

    def _process_function(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, context: TypeContext
    ):
        """Process function definition and extract parameter types."""
        for arg in node.args.args:
            if arg.annotation:
                type_name = self._get_type_name(arg.annotation)
                if type_name:
                    context.type_hints[arg.arg] = TypeHint(
                        name=arg.arg,
                        type_name=type_name,
                        line=node.lineno,
                    )

        # Process return type
        if node.returns:
            return_type = self._get_type_name(node.returns)
            if return_type:
                context.type_hints[f"__return__{node.name}"] = TypeHint(
                    name=node.name,
                    type_name=return_type,
                    line=node.lineno,
                )

    def _process_class(self, node: ast.ClassDef, context: TypeContext):
        """Process class definition."""
        for item in node.body:
            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                for arg in item.args.args:
                    if arg.arg == "self" and arg.annotation is None:
                        context.type_hints["self"] = TypeHint(
                            name="self",
                            type_name=node.name,
                            line=item.lineno,
                        )

    def _process_annotated_assignment(
        self, node: ast.AnnAssign, context: TypeContext
    ):
        """Process annotated assignment (x: int = 1)."""
        if isinstance(node.target, ast.Name) and node.annotation:
            type_name = self._get_type_name(node.annotation)
            if type_name:
                context.variable_types[node.target.id] = type_name

    def _get_type_name(self, annotation: ast.AST) -> str | None:
        """Extract type name from annotation."""
        if isinstance(annotation, ast.Name):
            return annotation.id
        elif isinstance(annotation, ast.Attribute):
            return f"{self._get_type_name(annotation.value)}.{annotation.attr}"
        elif isinstance(annotation, ast.Subscript):
            base = self._get_type_name(annotation.value)
            return base
        elif isinstance(annotation, ast.Constant):
            return str(annotation.value)
        return None

    def resolve_call(
        self,
        call_node: ast.Call,
        context: TypeContext,
    ) -> List[str]:
        """Resolve a call to possible targets using type information."""
        candidates = []

        if isinstance(call_node.func, ast.Name):
            # Direct function call: func()
            func_name = call_node.func.id
            if func_name in context.imports:
                imp = context.imports[func_name]
                if imp.is_from_import:
                    candidates.append(f"{imp.module}.{imp.name}")
                else:
                    candidates.append(func_name)
            else:
                candidates.append(func_name)

        elif isinstance(call_node.func, ast.Attribute):
            # Method call: obj.method() or module.func()
            attr_name = call_node.func.attr
            
            if isinstance(call_node.func.value, ast.Name):
                obj_name = call_node.func.value.id
                
                # Check if it's a known type
                if obj_name in context.type_hints:
                    type_hint = context.type_hints[obj_name]
                    candidates.append(f"{type_hint.type_name}.{attr_name}")
                
                # Check if it's a variable with known type
                elif obj_name in context.variable_types:
                    type_name = context.variable_types[obj_name]
                    candidates.append(f"{type_name}.{attr_name}")
                
                # Check if it's an imported module
                elif obj_name in context.imports:
                    imp = context.imports[obj_name]
                    candidates.append(f"{imp.name}.{attr_name}")
                
                # Check if it's 'self' in a class method
                elif obj_name == "self" and context.class_context:
                    candidates.append(f"{context.class_context}.{attr_name}")
                
                else:
                    candidates.append(f"{obj_name}.{attr_name}")
            
            elif isinstance(call_node.func.value, ast.Attribute):
                # Chained call: obj.attr.method()
                parent = self._get_attribute_chain(call_node.func.value)
                candidates.append(f"{parent}.{attr_name}")

        return candidates

    def _get_attribute_chain(self, node: ast.Attribute) -> str:
        """Get full attribute chain (a.b.c)."""
        if isinstance(node.value, ast.Name):
            return f"{node.value.id}.{node.attr}"
        elif isinstance(node.value, ast.Attribute):
            return f"{self._get_attribute_chain(node.value)}.{node.attr}"
        return node.attr

    def resolve_getattr_pattern(
        self,
        node: ast.Call,
        context: TypeContext,
    ) -> List[str]:
        """Resolve getattr(obj, 'method_name') pattern."""
        if not isinstance(node.func, ast.Name) or node.func.id != "getattr":
            return []

        if len(node.args) < 2:
            return []

        obj_node = node.args[0]
        attr_node = node.args[1]

        if not isinstance(attr_node, ast.Constant):
            return []  # Dynamic attribute name, can't resolve

        attr_name = attr_node.value
        candidates = []

        if isinstance(obj_node, ast.Name):
            obj_name = obj_node.id
            
            if obj_name in context.type_hints:
                type_hint = context.type_hints[obj_name]
                candidates.append(f"{type_hint.type_name}.{attr_name}")
            elif obj_name in context.variable_types:
                type_name = context.variable_types[obj_name]
                candidates.append(f"{type_name}.{attr_name}")

        return candidates

    def resolve_dict_dispatcher(
        self,
        node: ast.Dict,
        context: TypeContext,
    ) -> Dict[str, List[str]]:
        """Resolve dictionary-based dispatch pattern.

        handlers = {
            "create": create_user,
            "delete": delete_user,
        }
        """
        dispatch_map = {}

        for key, value in zip(node.keys, node.values):
            if not isinstance(key, ast.Constant):
                continue

            key_name = key.value
            targets = []

            if isinstance(value, ast.Name):
                targets.append(value.id)
            elif isinstance(value, ast.Attribute):
                targets.append(self._get_attribute_chain(value))

            if targets:
                dispatch_map[key_name] = targets

        return dispatch_map


def enhance_call_analysis():
    """Example of how to integrate type-aware resolution."""
    code = '''
from services import UserService
from typing import Optional

def process_user(service: UserService, action: str) -> Optional[str]:
    """Process a user action."""
    result = service.handle(action)
    return result

def main():
    service = UserService()
    process_user(service, "create")
'''
    
    tree = ast.parse(code)
    resolver = TypeAwareResolver()
    context = resolver.analyze_file(tree, "example.py")
    
    print("Imports:", {k: f"{v.module}.{v.name}" for k, v in context.imports.items()})
    print("Type hints:", {k: v.type_name for k, v in context.type_hints.items()})
    
    # Find all calls and resolve them
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            candidates = resolver.resolve_call(node, context)
            print(f"Call at line {node.lineno}: {candidates}")


if __name__ == "__main__":
    enhance_call_analysis()
