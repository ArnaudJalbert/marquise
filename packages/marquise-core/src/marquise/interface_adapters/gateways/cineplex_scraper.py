"""Gateway protocol for the Cineplex scraper."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol


class CineplexScraper(Protocol):
    """Scrape Cineplex showtimes and movie details as plain dicts."""

    async def fetch_showtimes(
        self,
        location_id: int,
        start_date: datetime,
        end_date: datetime,
    ) -> list[dict[str, Any]]:
        """Fetch raw showtime rows.

        Args:
            location_id: Cineplex theatre ID.
            start_date: Earliest showtime to include (inclusive).
            end_date: Latest showtime to include (inclusive).

        Returns:
            One plain dict per listed showtime.
        """
        ...

    async def fetch_movie_detail(self, slug: str) -> dict[str, Any] | None:
        """Fetch a raw movie detail.

        Args:
            slug: Film slug.

        Returns:
            A plain dict of movie metadata, or ``None`` when none is found.
        """
        ...
