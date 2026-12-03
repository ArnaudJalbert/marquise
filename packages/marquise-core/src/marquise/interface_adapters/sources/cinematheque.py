"""Adapter for Cinémathèque québécoise source.

Cinémathèque québécoise is a single-venue source, so this adapter simply
delegates to the underlying ``CinemathequeSource`` without any per-cinema
parameter translation.
"""

from __future__ import annotations

from datetime import datetime

from marquise.application.sources import MovieEnrichmentData, ShowtimeRow
from marquise.domain.entities import Cinema
from marquise.interface_adapters.gateways.cinematheque_scraper import (
    CinemathequeScraper,
)
from marquise.interface_adapters.sources.showtime_parser import (
    to_movie_enrichment,
    to_showtime_rows,
)


class CinemathequeAdapter:
    """Adapter that delegates to CinemathequeSource (single venue, no mapping needed).

    Parameters
    ----------
    source:
        The ``CinemathequeSource`` instance to delegate to (injected).
    """

    def __init__(self, source: CinemathequeScraper) -> None:
        self._source = source

    async def fetch_showtimes(
        self,
        cinema: Cinema,
        start_date: datetime,
        end_date: datetime,
    ) -> list[ShowtimeRow]:
        """Fetch showtimes for Cinémathèque québécoise.

        Args:
            cinema: The cinema entity to fetch for (unused — single venue).
            start_date: Start of date range (inclusive).
            end_date: End of date range (inclusive).

        Returns:
            The listed showtimes as ``ShowtimeRow``s.
        """
        raw_rows = await self._source.fetch_showtimes(
            start_date=start_date,
            end_date=end_date,
        )
        return to_showtime_rows(raw_rows)

    async def fetch_movie_detail(
        self,
        identifier: str,
    ) -> MovieEnrichmentData | None:
        """Fetch enriched movie metadata from Cinémathèque québécoise.

        Args:
            identifier: A ``"YYYY-MM-DD|<film code>"`` string, as returned in
                a showtime row's ``identifier`` field.

        Returns:
            The movie enrichment, or ``None`` when the source has none.
        """
        raw_detail = await self._source.fetch_movie_detail(identifier=identifier)
        return to_movie_enrichment(raw_detail) if raw_detail else None
