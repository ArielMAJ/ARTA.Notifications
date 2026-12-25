"""What the check found, for the email about it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Spike:
    kind: str
    """traffic or errors"""
    project: str
    requests: int
    errors: int
    usual: float | None
    """Requests in 15 minutes. Nothing while it isn't known"""
    places: tuple[tuple[str, int], ...] = ()
