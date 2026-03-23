"""Sample Python 3 code for testing."""

from __future__ import annotations
from typing import List, Dict, Optional, Any
from dataclasses import dataclass
from enum import Enum


class Status(Enum):
    """Status enumeration."""
    PENDING = "pending"
    ACTIVE = "active"
    COMPLETED = "completed"


@dataclass
class Person:
    """A person dataclass."""
    name: str
    age: int
    email: Optional[str] = None


class MetaClass(type):
    """A metaclass for Python 3."""
    
    def __new__(
        cls,
        name: str,
        bases: tuple[type, ...],
        namespace: dict[str, Any],
        **kwargs: Any,
    ) -> MetaClass:
        return super().__new__(cls, name, bases, namespace)


class BaseClass:
    """A base class."""
    
    def __init__(self, value: int) -> None:
        self.value = value
    
    def process(self) -> int:
        return self.value * 2


class DerivedClass(BaseClass):
    """A derived class with metaclass."""
    
    def __init__(self, value: int, name: str) -> None:
        super().__init__(value)
        self.name = name
    
    def process(self) -> int:
        base_result = super().process()
        return base_result + len(self.name)


class WithMetaclass(metaclass=MetaClass):
    """Class using metaclass keyword."""
    
    attr: str = "default"


async def async_function(url: str) -> Dict[str, Any]:
    """An async function example."""
    import aiohttp
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            return await response.json()


def type_annotated_function(
    items: List[str],
    mapping: Dict[str, int],
    optional: Optional[str] = None,
) -> List[int]:
    """Function with type annotations."""
    result: List[int] = []
    for item in items:
        if item in mapping:
            result.append(mapping[item])
    return result


def f_string_example(name: str, count: int) -> str:
    """Function using f-strings."""
    return f"Hello, {name}! Count: {count}"


def match_example(value: Any) -> str:
    """Function using match statement (Python 3.10+)."""
    match value:
        case 0:
            return "zero"
        case 1 | 2:
            return "one or two"
        case int() if value > 10:
            return f"large number: {value}"
        case str():
            return f"string: {value}"
        case _:
            return "unknown"


def yield_from_example(nested: List[List[int]]) -> int:
    """Function using yield from."""
    for item in nested:
        yield from item


class ContextManager:
    """A context manager example."""
    
    def __enter__(self) -> ContextManager:
        print("Entering context")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        print("Exiting context")


def decorator_example(func):
    """A decorator example."""
    def wrapper(*args, **kwargs):
        print(f"Calling {func.__name__}")
        return func(*args, **kwargs)
    return wrapper


@decorator_example
def decorated_function(x: int) -> int:
    """A decorated function."""
    return x * 2


LAMBDA_EXAMPLE = lambda x: x ** 2

MODULE_VAR: int = 42
TYPED_VAR: List[str] = ["a", "b", "c"]
