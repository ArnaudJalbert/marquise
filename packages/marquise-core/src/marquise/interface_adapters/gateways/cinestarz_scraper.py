"""Gateway protocol for the Ciné Starz scraper."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol


class CineStarzScraper(Protocol):
    """Scrape Ciné Starz showtimes and movie details as plain dicts."""

    async def fetch_showtimes(
        self,
        venue_key: str,
        start_date: datetime,
        end_date: datetime,
    ) -> list[dict[str, Any]]:
        """Fetch raw showtime rows.

        Args:
            venue_key: Venue key (``"CotedesNeiges"`` or ``"DeluxeCavendish"``).
            start_date: Earliest showtime to include (inclusive).
            end_date: Latest showtime to include (inclusive).

        Returns:
            One plain dict per listed showtime.
        """
        ...

    async def fetch_movie_detail(self, identifier: str) -> dict[str, Any] | None:
        """Fetch a raw movie detail.

        Args:
            identifier: Absolute movie page URL.

        Returns:
            A plain dict of movie metadata, or ``None`` when none is found.
        """
        ...
