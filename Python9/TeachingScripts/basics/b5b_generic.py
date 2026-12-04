"""Warm-up 5b: Generic and TypeVar. One box class that can hold ANY one kind of thing."""

from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")  # a placeholder for "some type, decided by whoever uses the class"


@dataclass(frozen=True)
class Box(Generic[T]):
    key: str
    value: T | None = None


numbers: Box[int] = Box("count", 42)  # here T is int
flags: Box[bool] = Box("is_even", True)  # here T is bool
print(numbers, flags)
# A type checker (mypy) now knows numbers.value is an int and flags.value is a bool.
# At run time Python does not check it: Generic is a note for tools and for readers.
