"""Enhanced call analyzer with type inference and runtime mapping.

This module integrates:
- type_resolver.py: Python 3 type annotation resolution
- python2_inferencer.py: Python 2.7 type inference from docstrings
- runtime_mapper.py: Runtime data mapping for dynamic patterns

Usage:
    analyzer = EnhancedCallAnalyzer()
    result = analyzer.analyze_file(Path("example.py"))
    
    for call in result.calls:
        print(f"{call.caller_name} -> {call.callee_name} (confidence: {call.confidence})")
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pythonrag.core.parser.ast_parser import ASTParser, ParseResult, FunctionInfo, ClassInfo
from pythonrag.core.analysis.call_analyzer import CallAnalyzer, CallRelation, CallAnalysisResult


@dataclass
class EnhancedCallRelation(CallRelation):
    """Enhanced call relation with type information."""
    resolved_via: str = "direct"  # "direct", "type_annotation", "docstring", "inference", "runtime_mapping"
    type_context: Dict[str, str] = field(default_factory=dict)
    alternative_targets: List[Tuple[str, float]] = field(default_factory=list)


@dataclass
class EnhancedCallAnalysisResult(CallAnalysisResult):
    """Enhanced analysis result with type information."""
    calls: List[EnhancedCallRelation] = field(default_factory=list)
    type_hints_found: int = 0
    docstring_types_found: int = 0
    runtime_mappings_used: int = 0


class EnhancedCallAnalyzer:
    """Enhanced call analyzer with multi-source type resolution.
    
    Analysis flow:
    
    1. Parse AST
       ↓
    2. Collect type information:
       - Python 3 type annotations (type_resolver)
       - Python 2 docstrings (python2_inferencer)
       - Assignment inference
       ↓
    3. Analyze calls:
       - Direct calls: exact match
       - Method calls: type resolution
       - Dynamic calls: runtime mapping
       ↓
    4. Output: calls with confidence and alternatives
    """

    def __init__(self, enable_type_resolution: bool = True,
                 enable_docstring_inference: bool = True,
                 enable_runtime_mapping: bool = True):
        self._parser = ASTParser()
        self._base_analyzer = CallAnalyzer()
        
        self.enable_type_resolution = enable_type_resolution
        self.enable_docstring_inference = enable_docstring_inference
        self.enable_runtime_mapping = enable_runtime_mapping
        
        # Type resolvers (lazy import to avoid circular dependencies)
        self._type_resolver = None
        self._py2_inferencer = None
        self._runtime_mapper = None
        
        # Symbol tables
        self._symbol_table: Dict[str, FunctionInfo] = {}
        self._class_table: Dict[str, ClassInfo] = {}
        self._import_table: Dict[str, str] = {}
        self._type_context: Dict[str, Dict[str, str]] = {}
        self._method_implementors: Dict[str, List[str]] = {}

    def _get_type_resolver(self):
        """Lazy load type resolver."""
        if self._type_resolver is None:
            from pythonrag.core.analysis.type_resolver import TypeAwareResolver
            self._type_resolver = TypeAwareResolver()
        return self._type_resolver

    def _get_py2_inferencer(self):
        """Lazy load Python 2 inferencer."""
        if self._py2_inferencer is None:
            from pythonrag.core.analysis.python2_inferencer import Python2TypeInferencer
            self._py2_inferencer = Python2TypeInferencer()
        return self._py2_inferencer

    def _get_runtime_mapper(self):
        """Lazy load runtime mapper."""
        if self._runtime_mapper is None:
            from pythonrag.core.analysis.runtime_mapper import RuntimeMappingAnalyzer
            self._runtime_mapper = RuntimeMappingAnalyzer()
        return self._runtime_mapper

    def analyze_file(self, file_path: Path) -> EnhancedCallAnalysisResult:
        """Analyze a Python file with enhanced type resolution."""
        parse_result = self._parser.parse_file(file_path)
        return self._analyze(parse_result, str(file_path))

    def analyze_content(self, content: str, module_name: str = "<module>") -> EnhancedCallAnalysisResult:
        """Analyze Python code content with enhanced type resolution."""
        parse_result = self._parser.parse_content(content, module_name)
        return self._analyze(parse_result, module_name)

    def analyze_parse_result(self, parse_result: ParseResult) -> EnhancedCallAnalysisResult:
        """Analyze a parse result with enhanced type resolution.
        
        This is the main entry point used by CLI.
        """
        return self._analyze(parse_result, str(parse_result.file_path))

    def _analyze(self, parse_result: ParseResult, source: str) -> EnhancedCallAnalysisResult:
        """Perform enhanced analysis."""
        result = EnhancedCallAnalysisResult(file_path=Path(source))
        
        if parse_result.raw_ast is None:
            return result

        # Step 1: Build symbol tables
        self._build_symbol_tables(parse_result)
        
        # Step 2: Collect type information
        type_info = self._collect_type_information(parse_result)
        result.type_hints_found = len(type_info.get("annotations", {}))
        result.docstring_types_found = len(type_info.get("docstrings", {}))
        
        # Step 3: Build method implementors map
        self._build_method_implementors(parse_result)
        
        # Step 4: Analyze calls with type resolution
        calls = self._analyze_calls_with_resolution(parse_result, type_info)
        result.calls = calls
        
        return result

    def _build_symbol_tables(self, parse_result: ParseResult):
        """Build symbol tables for resolution."""
        self._symbol_table.clear()
        self._class_table.clear()
        self._import_table.clear()
        
        for func in parse_result.functions:
            self._symbol_table[func.name] = func
        
        for cls in parse_result.classes:
            self._class_table[cls.name] = cls
            for method in cls.methods:
                qualified_name = f"{cls.name}.{method.name}"
                self._symbol_table[qualified_name] = method
        
        for imp in parse_result.imports:
            if imp.alias:
                self._import_table[imp.alias] = imp.module
            else:
                # For "from X import Y", Y is the name
                for name in imp.names:
                    self._import_table[name] = imp.module

    def _collect_type_information(self, parse_result: ParseResult) -> Dict[str, Any]:
        """Collect type information from multiple sources."""
        type_info: Dict[str, Any] = {
            "annotations": {},
            "docstrings": {},
            "inferred": {},
        }
        
        if parse_result.raw_ast is None:
            return type_info

        # Python 3 type annotations
        if self.enable_type_resolution:
            resolver = self._get_type_resolver()
            context = resolver.analyze_file(parse_result.raw_ast, str(parse_result.file_path))
            type_info["annotations"] = context.type_hints
            type_info["imports"] = context.imports
            type_info["variable_types"] = context.variable_types
        
        # Python 2 docstring inference
        if self.enable_docstring_inference:
            inferencer = self._get_py2_inferencer()
            for node in ast.walk(parse_result.raw_ast):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    docstring = ast.get_docstring(node)
                    if docstring:
                        doc_types = inferencer.infer_from_docstring(docstring, node.name)
                        if doc_types:
                            type_info["docstrings"][node.name] = {
                                t.param_name: t.type_name for t in doc_types
                            }
        
        return type_info

    def _build_method_implementors(self, parse_result: ParseResult):
        """Build map of method -> implementing classes."""
        self._method_implementors.clear()
        
        for cls in parse_result.classes:
            for method in cls.methods:
                if method.name not in self._method_implementors:
                    self._method_implementors[method.name] = []
                self._method_implementors[method.name].append(cls.name)

    def _analyze_calls_with_resolution(
        self, 
        parse_result: ParseResult,
        type_info: Dict[str, Any]
    ) -> List[EnhancedCallRelation]:
        """Analyze calls with type resolution."""
        calls = []
        
        if parse_result.raw_ast is None:
            return calls

        current_function = ""
        current_class = ""
        
        for node in ast.walk(parse_result.raw_ast):
            # Track current context
            if isinstance(node, ast.FunctionDef):
                current_function = node.name
            elif isinstance(node, ast.ClassDef):
                current_class = node.name
            
            # Analyze call nodes
            if isinstance(node, ast.Call):
                call_relation = self._resolve_call(
                    node, 
                    current_function, 
                    current_class,
                    type_info,
                    parse_result
                )
                if call_relation:
                    calls.append(call_relation)
        
        return calls

    def _resolve_call(
        self,
        call_node: ast.Call,
        current_function: str,
        current_class: str,
        type_info: Dict[str, Any],
        parse_result: ParseResult
    ) -> Optional[EnhancedCallRelation]:
        """Resolve a call node to its target(s)."""
        
        # Direct function call: func()
        if isinstance(call_node.func, ast.Name):
            return self._resolve_direct_call(
                call_node, current_function, current_class, type_info
            )
        
        # Method call: obj.method() or module.func()
        elif isinstance(call_node.func, ast.Attribute):
            return self._resolve_method_call(
                call_node, current_function, current_class, type_info, parse_result
            )
        
        return None

    def _resolve_direct_call(
        self,
        call_node: ast.Call,
        current_function: str,
        current_class: str,
        type_info: Dict[str, Any]
    ) -> EnhancedCallRelation:
        """Resolve a direct function call."""
        func_name = call_node.func.id
        
        # Check if it's a class instantiation
        if func_name in self._class_table:
            return EnhancedCallRelation(
                caller_name=current_function,
                caller_qualified_name=f"{current_class}.{current_function}" if current_class else current_function,
                callee_name=func_name,
                callee_qualified_name=func_name,
                line_number=call_node.lineno,
                call_type="constructor",
                confidence=1.0,
                resolved_via="direct",
            )
        
        # Check if it's a known function
        if func_name in self._symbol_table:
            return EnhancedCallRelation(
                caller_name=current_function,
                caller_qualified_name=f"{current_class}.{current_function}" if current_class else current_function,
                callee_name=func_name,
                callee_qualified_name=func_name,
                line_number=call_node.lineno,
                call_type="direct",
                confidence=1.0,
                resolved_via="direct",
            )
        
        # Unknown function
        return EnhancedCallRelation(
            caller_name=current_function,
            caller_qualified_name=f"{current_class}.{current_function}" if current_class else current_function,
            callee_name=func_name,
            callee_qualified_name=None,
            line_number=call_node.lineno,
            call_type="direct",
            confidence=0.5,
            resolved_via="unknown",
        )

    def _resolve_method_call(
        self,
        call_node: ast.Call,
        current_function: str,
        current_class: str,
        type_info: Dict[str, Any],
        parse_result: ParseResult
    ) -> EnhancedCallRelation:
        """Resolve a method call with type information."""
        method_name = call_node.func.attr
        obj_node = call_node.func.value
        
        # self.method()
        if isinstance(obj_node, ast.Name) and obj_node.id == "self":
            return EnhancedCallRelation(
                caller_name=current_function,
                caller_qualified_name=f"{current_class}.{current_function}" if current_class else current_function,
                callee_name=method_name,
                callee_qualified_name=f"{current_class}.{method_name}",
                line_number=call_node.lineno,
                call_type="method",
                confidence=1.0,
                resolved_via="direct",
                type_context={"receiver": current_class},
            )
        
        # obj.method() - try to resolve obj type
        if isinstance(obj_node, ast.Name):
            obj_name = obj_node.id
            
            # Check type annotations
            annotations = type_info.get("annotations", {})
            if obj_name in annotations:
                type_hint = annotations[obj_name]
                type_name = type_hint.type_name if hasattr(type_hint, 'type_name') else str(type_hint)
                
                return EnhancedCallRelation(
                    caller_name=current_function,
                    caller_qualified_name=f"{current_class}.{current_function}" if current_class else current_function,
                    callee_name=method_name,
                    callee_qualified_name=f"{type_name}.{method_name}",
                    line_number=call_node.lineno,
                    call_type="method",
                    confidence=0.9,
                    resolved_via="type_annotation",
                    type_context={"receiver": type_name},
                )
            
            # Check docstring types
            docstrings = type_info.get("docstrings", {})
            if current_function in docstrings and obj_name in docstrings[current_function]:
                type_name = docstrings[current_function][obj_name]
                
                return EnhancedCallRelation(
                    caller_name=current_function,
                    caller_qualified_name=f"{current_class}.{current_function}" if current_class else current_function,
                    callee_name=method_name,
                    callee_qualified_name=f"{type_name}.{method_name}",
                    line_number=call_node.lineno,
                    call_type="method",
                    confidence=0.8,
                    resolved_via="docstring",
                    type_context={"receiver": type_name},
                )
            
            # Check variable types from assignment inference
            variable_types = type_info.get("variable_types", {})
            if obj_name in variable_types:
                type_name = variable_types[obj_name]
                
                return EnhancedCallRelation(
                    caller_name=current_function,
                    caller_qualified_name=f"{current_class}.{current_function}" if current_class else current_function,
                    callee_name=method_name,
                    callee_qualified_name=f"{type_name}.{method_name}",
                    line_number=call_node.lineno,
                    call_type="method",
                    confidence=0.7,
                    resolved_via="inference",
                    type_context={"receiver": type_name},
                )
        
        # Factory pattern: getSphereBaseBySphereNo(x).method()
        if isinstance(obj_node, ast.Call):
            factory_result = self._resolve_factory_call(
                obj_node, method_name, current_function, current_class, type_info
            )
            if factory_result:
                return factory_result
        
        # Unknown receiver - list all implementors
        if method_name in self._method_implementors:
            implementors = self._method_implementors[method_name]
            alternatives = [(f"{cls}.{method_name}", 0.3) for cls in implementors]
            
            return EnhancedCallRelation(
                caller_name=current_function,
                caller_qualified_name=f"{current_class}.{current_function}" if current_class else current_function,
                callee_name=method_name,
                callee_qualified_name=None,
                line_number=call_node.lineno,
                call_type="method",
                confidence=0.3,
                resolved_via="multi_candidate",
                alternative_targets=alternatives,
            )
        
        # Completely unknown
        return EnhancedCallRelation(
            caller_name=current_function,
            caller_qualified_name=f"{current_class}.{current_function}" if current_class else current_function,
            callee_name=method_name,
            callee_qualified_name=None,
            line_number=call_node.lineno,
            call_type="method",
            confidence=0.1,
            resolved_via="unknown",
        )

    def _resolve_factory_call(
        self,
        factory_call: ast.Call,
        method_name: str,
        current_function: str,
        current_class: str,
        type_info: Dict[str, Any]
    ) -> Optional[EnhancedCallRelation]:
        """Resolve factory pattern call.
        
        Example: getSphereBaseBySphereNo(x).callMethod()
        """
        if not isinstance(factory_call.func, ast.Name):
            return None
        
        factory_name = factory_call.func.id
        
        # Check if we have runtime mapping for this factory
        if self.enable_runtime_mapping:
            mapper = self._get_runtime_mapper()
            results = mapper.resolve_factory_call(factory_name)
            
            if results:
                # Use the highest confidence result
                best_type, confidence = results[0]
                
                # Build alternatives
                alternatives = [(f"{t}.{method_name}", c) for t, c in results[1:]]
                
                return EnhancedCallRelation(
                    caller_name=current_function,
                    caller_qualified_name=f"{current_class}.{current_function}" if current_class else current_function,
                    callee_name=method_name,
                    callee_qualified_name=f"{best_type}.{method_name}",
                    line_number=factory_call.lineno,
                    call_type="dynamic",
                    confidence=confidence,
                    resolved_via="runtime_mapping",
                    type_context={"factory": factory_name},
                    alternative_targets=alternatives,
                )
        
        return None

    def load_runtime_mapping(self, config_path: Path):
        """Load runtime mapping configuration.
        
        Args:
            config_path: Path to the runtime mapping config file (TOML)
        """
        if self.enable_runtime_mapping:
            mapper = self._get_runtime_mapper()
            # Load config and apply to mapper
            # Implementation depends on config format
            pass

    def add_data_table(self, table_name: str, mapping: Dict[str, str]):
        """Add a data table mapping for runtime resolution.
        
        Args:
            table_name: Name of the data table (e.g., "sphereDict")
            mapping: Dictionary mapping keys to type names
        """
        if self.enable_runtime_mapping:
            mapper = self._get_runtime_mapper()
            mapper.data_tables[table_name] = mapping


def analyze_with_enhanced_resolver():
    """Example of using the enhanced call analyzer."""
    code = '''
from services import UserService

def process_user(service: UserService, action: str):
    """Process a user action.
    
    Args:
        service (UserService): The user service
        action (str): The action to perform
    """
    result = service.handle(action)
    return result

def main():
    service = UserService()
    process_user(service, "create")
'''
    
    analyzer = EnhancedCallAnalyzer()
    result = analyzer.analyze_content(code, "example.py")
    
    print(f"Type hints found: {result.type_hints_found}")
    print(f"Docstring types found: {result.docstring_types_found}")
    print("\nCall relationships:")
    
    for call in result.calls:
        print(f"  {call.caller_name} -> {call.callee_qualified_name or call.callee_name}")
        print(f"    Line: {call.line_number}, Confidence: {call.confidence}")
        print(f"    Resolved via: {call.resolved_via}")
        if call.alternative_targets:
            print(f"    Alternatives: {call.alternative_targets}")


if __name__ == "__main__":
    analyze_with_enhanced_resolver()
