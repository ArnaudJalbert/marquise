"""Protocol for showtime adapters that the source registry looks up."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from marquise.application.sources import MovieEnrichmentData, ShowtimeRow
from marquise.domain.entities import Cinema


class SourceAdapter(Protocol):
    """Protocol for source adapter implementations.

    Each adapter wraps its own scraper gateway protocol (``<Name>Scraper``) and
    translates ``Cinema`` domain entities into the source-specific
    parameters, then parses the scraper output into typed rows.
    """

    async def fetch_showtimes(
        self,
        cinema: Cinema,
        start_date: datetime,
        end_date: datetime,
    ) -> list[ShowtimeRow]:
        """Fetch showtimes from the underlying source.

        Args:
            cinema: The cinema entity to fetch showtimes for.
            start_date: Start of the date range (inclusive).
            end_date: End of the date range (inclusive).

        Returns:
            The listed showtimes as ``ShowtimeRow``s.
        """
        ...

    async def fetch_movie_detail(
        self,
        identifier: str,
    ) -> MovieEnrichmentData | None:
        """Fetch enriched movie metadata from the underlying source.

        Args:
            identifier: A source-specific identifier for the film
                (e.g. a slug or a detail page URL).

        Returns:
            The movie enrichment if found, or ``None``.
        """
        ...
