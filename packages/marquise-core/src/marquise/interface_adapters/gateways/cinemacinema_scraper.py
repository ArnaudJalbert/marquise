"""Gateway protocol for the CinemaCinema scraper."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol


class CinemaCinemaScraper(Protocol):
    """Scrape CinemaCinema showtimes and movie details as plain dicts."""

    async def fetch_showtimes(
        self,
        cinema_name: str,
        start_date: datetime,
        end_date: datetime,
    ) -> list[dict[str, Any]]:
        """Fetch raw showtime rows.

        Args:
            cinema_name: Venue slug (``"beaubien"``, ``"du-parc"`` or ``"du-musee"``).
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
