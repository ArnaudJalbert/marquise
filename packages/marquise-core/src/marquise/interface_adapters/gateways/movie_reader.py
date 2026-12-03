"""Gateway contract for movie display projections."""

from __future__ import annotations

from typing import Protocol

from marquise.interface_adapters.gateways.base import GatewayPage


class MovieReadGateway(Protocol):
    """Read plain movie projections without hydrating domain entities."""

    async def find_by_id(self, movie_id: str) -> dict | None:
        """Return the display row for an exact ID, or None when missing."""
        ...

    async def find_by_ids(self, movie_ids: list[str]) -> list[dict]:
        """Return the display rows for the given IDs, omitting missing IDs."""
        ...

    async def search(
        self, title_filter: str | None, limit: int, offset: int
    ) -> GatewayPage:
        """Return one page of display rows ordered by title, plus the true total."""
        ...
