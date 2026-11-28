from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Issue:
    """A problem at a location. Messages never repeat the values being checked."""

    location: str
    code: str
    message: str
    severity: Literal["error", "review"] = "error"
