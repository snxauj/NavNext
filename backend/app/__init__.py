"""NavNext backend application package."""
from __future__ import annotations

from pathlib import Path


def _read_version() -> str:
    """Read the canonical version from the root VERSION file.

    The file is the single source of truth for the whole project. Walk up from
    this package to find it so imports work regardless of the working directory.
    """
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "VERSION"
        if candidate.is_file():
            value = candidate.read_text(encoding="utf-8").strip()
            if value:
                return value
    return "0.0.0"


__version__ = _read_version()
