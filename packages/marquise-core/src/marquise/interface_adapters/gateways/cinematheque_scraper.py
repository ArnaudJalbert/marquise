"""Gateway protocol for the Cinémathèque québécoise scraper."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol


class CinemathequeScraper(Protocol):
    """Scrape Cinémathèque québécoise showtimes and movie details as plain dicts."""

    async def fetch_showtimes(
        self,
        start_date: datetime,
        end_date: datetime,
    ) -> list[dict[str, Any]]:
        """Fetch raw showtime rows.

        Args:
            start_date: Earliest showtime to include (inclusive).
            end_date: Latest showtime to include (inclusive).

        Returns:
            One plain dict per listed showtime.
        """
        ...

    async def fetch_movie_detail(self, identifier: str) -> dict[str, Any] | None:
        """Fetch a raw movie detail.

        Args:
            identifier: ``"YYYY-MM-DD|<film code>"`` from a showtime row.

        Returns:
            A plain dict of movie metadata, or ``None`` when none is found.
        """
        ...
