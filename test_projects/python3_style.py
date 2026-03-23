"""Python 3 style code for testing."""

from __future__ import annotations
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from enum import Enum, auto


class Status(Enum):
    """Status enumeration."""
    PENDING = auto()
    ACTIVE = auto()
    COMPLETED = auto()


@dataclass
class User:
    """User data class."""
    name: str
    email: str
    age: int = 0
    
    def get_display_name(self) -> str:
        return f"{self.name} <{self.email}>"


class Animal:
    """Base animal class."""
    
    def __init__(self, name: str) -> None:
        self.name = name
    
    def speak(self) -> str:
        raise NotImplementedError("Subclasses must implement speak()")
    
    def move(self) -> str:
        return f"{self.name} moves"


class Dog(Animal):
    """Dog class."""
    
    def __init__(self, name: str, breed: str) -> None:
        super().__init__(name)
        self.breed = breed
    
    def speak(self) -> str:
        return f"{self.name} says Woof!"
    
    def fetch(self, item: str) -> str:
        return f"{self.name} fetches {item}"


class Cat(Animal):
    """Cat class."""
    
    def speak(self) -> str:
        return f"{self.name} says Meow!"


class ServiceMeta(type):
    """Metaclass for services."""
    
    def __new__(mcs, name: str, bases: tuple, namespace: dict) -> type:
        namespace['_service_id'] = name.lower()
        return super().__new__(mcs, name, bases, namespace)


class BaseService(metaclass=ServiceMeta):
    """Base service with metaclass."""
    
    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
    
    def get_service_id(self) -> str:
        return self._service_id


class UserService(BaseService):
    """User service."""
    
    def __init__(self, config: Dict[str, Any], db_url: str) -> None:
        super().__init__(config)
        self.db_url = db_url
        self._users: List[User] = []
    
    def create_user(self, name: str, email: str, age: int = 0) -> User:
        user = User(name=name, email=email, age=age)
        self._users.append(user)
        return user
    
    def find_user_by_email(self, email: str) -> Optional[User]:
        for user in self._users:
            if user.email == email:
                return user
        return None
    
    def get_all_users(self) -> List[User]:
        return self._users.copy()


async def fetch_data(url: str) -> Dict[str, Any]:
    """Async function example."""
    import asyncio
    await asyncio.sleep(0.1)
    return {"url": url, "data": "sample"}


def process_items(items: List[int]) -> List[int]:
    """Process a list of items."""
    return [x * 2 for x in items if x > 0]


def main() -> None:
    """Main entry point."""
    dog = Dog("Buddy", "Golden Retriever")
    print(dog.speak())
    print(dog.fetch("ball"))
    
    cat = Cat("Whiskers")
    print(cat.speak())
    
    config = {"debug": True}
    user_service = UserService(config, "postgresql://localhost/db")
    
    user = user_service.create_user("Alice", "alice@example.com", 25)
    print(user.get_display_name())
    
    found = user_service.find_user_by_email("alice@example.com")
    if found:
        print(f"Found: {found.name}")


if __name__ == "__main__":
    main()
