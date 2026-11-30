"""Gateway protocol for the Cinema Public scraper."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol


class CinemaPublicScraper(Protocol):
    """Scrape Cinema Public showtimes and movie details as plain dicts."""

    async def fetch_showtimes(
        self,
        cinema_name: str,
        start_date: datetime,
        end_date: datetime,
    ) -> list[dict[str, Any]]:
        """Fetch raw showtime rows.

        Args:
            cinema_name: Venue slug (``"casa-d-italia"`` or ``"livart"``).
            start_date: Earliest showtime to include (inclusive).
            end_date: Latest showtime to include (inclusive).

        Returns:
            One plain dict per listed showtime.
        """
        ...

    async def fetch_movie_detail(self, movie_url: str) -> dict[str, Any] | None:
        """Fetch a raw movie detail.

        Args:
            movie_url: Film detail page URL.

        Returns:
            A plain dict of movie metadata, or ``None`` when none is found.
        """
        ...
