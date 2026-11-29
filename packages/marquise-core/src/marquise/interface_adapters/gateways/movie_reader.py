"""Gateway contract for movie display projections."""

from __future__ import annotations

from typing import Protocol


class MovieReadGateway(Protocol):
    """Read plain movie projections without hydrating domain entities."""

    async def find_by_id(self, movie_id: str) -> dict | None:
        """Return the display row for an exact ID, or None when missing."""
        ...
