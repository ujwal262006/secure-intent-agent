"""Utility functions — refactored for clarity."""

from typing import List


def add(a: int, b: int) -> int:
    """Return the sum of a and b."""
    return a + b


def process_data(data: List[int]) -> List[int]:
    """Double each element in the list."""
    return [item * 2 for item in data]
