"""Symbol table for tracking code symbols."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class SymbolType(Enum):
    """Type of a symbol."""

    MODULE = "module"
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    VARIABLE = "variable"
    PARAMETER = "parameter"
    IMPORT = "import"
    ATTRIBUTE = "attribute"


@dataclass
class Symbol:
    """A symbol in the code."""

    name: str
    qualified_name: str
    symbol_type: SymbolType
    line: int
    end_line: int | None = None
    docstring: str | None = None
    type_annotation: str | None = None
    scope: str = "module"
    parent: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __hash__(self) -> int:
        return hash(self.qualified_name)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Symbol):
            return False
        return self.qualified_name == other.qualified_name


@dataclass
class Scope:
    """A scope in the symbol table."""

    name: str
    parent: Scope | None = None
    symbols: dict[str, Symbol] = field(default_factory=dict)
    children: list[Scope] = field(default_factory=list)

    def add_symbol(self, symbol: Symbol) -> None:
        """Add a symbol to this scope."""
        self.symbols[symbol.name] = symbol

    def lookup(self, name: str) -> Symbol | None:
        """Look up a symbol in this scope or parent scopes."""
        if name in self.symbols:
            return self.symbols[name]
        if self.parent:
            return self.parent.lookup(name)
        return None

    def get_qualified_name(self) -> str:
        """Get the fully qualified name of this scope."""
        if self.parent:
            return f"{self.parent.get_qualified_name()}.{self.name}"
        return self.name


class SymbolTable:
    """Symbol table for tracking code symbols.

    Supports hierarchical scopes and symbol lookup.
    """

    def __init__(self, module_name: str = "<module>") -> None:
        self.module_name = module_name
        self.root_scope = Scope(name=module_name)
        self._current_scope = self.root_scope
        self._all_symbols: dict[str, Symbol] = {}

    @property
    def current_scope(self) -> Scope:
        """Get the current scope."""
        return self._current_scope

    def enter_scope(self, name: str) -> Scope:
        """Enter a new scope.

        Args:
            name: Name of the new scope

        Returns:
            The new scope
        """
        new_scope = Scope(name=name, parent=self._current_scope)
        self._current_scope.children.append(new_scope)
        self._current_scope = new_scope
        return new_scope

    def exit_scope(self) -> Scope | None:
        """Exit the current scope.

        Returns:
            The parent scope, or None if at root
        """
        if self._current_scope.parent:
            self._current_scope = self._current_scope.parent
        return self._current_scope

    def add_symbol(self, symbol: Symbol) -> None:
        """Add a symbol to the current scope.

        Args:
            symbol: The symbol to add
        """
        self._current_scope.add_symbol(symbol)
        self._all_symbols[symbol.qualified_name] = symbol

    def lookup(self, name: str) -> Symbol | None:
        """Look up a symbol by name.

        Args:
            name: Symbol name to look up

        Returns:
            The symbol if found, None otherwise
        """
        return self._current_scope.lookup(name)

    def lookup_qualified(self, qualified_name: str) -> Symbol | None:
        """Look up a symbol by qualified name.

        Args:
            qualified_name: Fully qualified symbol name

        Returns:
            The symbol if found, None otherwise
        """
        return self._all_symbols.get(qualified_name)

    def get_symbols_by_type(self, symbol_type: SymbolType) -> list[Symbol]:
        """Get all symbols of a specific type.

        Args:
            symbol_type: Type of symbols to retrieve

        Returns:
            List of symbols of the specified type
        """
        return [
            s for s in self._all_symbols.values() if s.symbol_type == symbol_type
        ]

    def get_all_symbols(self) -> list[Symbol]:
        """Get all symbols in the table.

        Returns:
            List of all symbols
        """
        return list(self._all_symbols.values())

    def get_classes(self) -> list[Symbol]:
        """Get all class symbols.

        Returns:
            List of class symbols
        """
        return self.get_symbols_by_type(SymbolType.CLASS)

    def get_functions(self) -> list[Symbol]:
        """Get all function symbols (excluding methods).

        Returns:
            List of function symbols
        """
        return [
            s
            for s in self._all_symbols.values()
            if s.symbol_type == SymbolType.FUNCTION
        ]

    def get_methods(self) -> list[Symbol]:
        """Get all method symbols.

        Returns:
            List of method symbols
        """
        return self.get_symbols_by_type(SymbolType.METHOD)

    def get_variables(self) -> list[Symbol]:
        """Get all variable symbols.

        Returns:
            List of variable symbols
        """
        return self.get_symbols_by_type(SymbolType.VARIABLE)

    def get_imports(self) -> list[Symbol]:
        """Get all import symbols.

        Returns:
            List of import symbols
        """
        return self.get_symbols_by_type(SymbolType.IMPORT)

    def resolve_name(self, name: str, context_scope: Scope | None = None) -> Symbol | None:
        """Resolve a name to a symbol.

        Args:
            name: Name to resolve
            context_scope: Scope context for resolution

        Returns:
            The resolved symbol, or None if not found
        """
        scope = context_scope or self._current_scope

        if "." in name:
            parts = name.split(".")
            current = scope.lookup(parts[0])
            if current is None:
                return None

            for part in parts[1:]:
                qualified = f"{current.qualified_name}.{part}"
                current = self._all_symbols.get(qualified)
                if current is None:
                    return None
            return current

        return scope.lookup(name)

    def to_dict(self) -> dict[str, Any]:
        """Convert symbol table to dictionary representation.

        Returns:
            Dictionary representation of the symbol table
        """
        return {
            "module_name": self.module_name,
            "symbols": {
                qname: {
                    "name": s.name,
                    "qualified_name": s.qualified_name,
                    "type": s.symbol_type.value,
                    "line": s.line,
                    "end_line": s.end_line,
                    "docstring": s.docstring,
                    "type_annotation": s.type_annotation,
                    "scope": s.scope,
                    "parent": s.parent,
                }
                for qname, s in self._all_symbols.items()
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SymbolTable:
        """Create a symbol table from dictionary representation.

        Args:
            data: Dictionary representation

        Returns:
            SymbolTable instance
        """
        table = cls(module_name=data["module_name"])

        for qname, symbol_data in data["symbols"].items():
            symbol = Symbol(
                name=symbol_data["name"],
                qualified_name=qname,
                symbol_type=SymbolType(symbol_data["type"]),
                line=symbol_data["line"],
                end_line=symbol_data.get("end_line"),
                docstring=symbol_data.get("docstring"),
                type_annotation=symbol_data.get("type_annotation"),
                scope=symbol_data.get("scope", "module"),
                parent=symbol_data.get("parent"),
            )
            table._all_symbols[qname] = symbol

        return table
