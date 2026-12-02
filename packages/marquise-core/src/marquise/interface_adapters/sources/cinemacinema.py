"""Adapter for CinemaCinema source.

Translates a ``Cinema`` entity into the ``cinema_name`` slug expected
by ``CinemaCinemaSource``, then delegates scraping.
"""

from __future__ import annotations

from datetime import datetime

from marquise.application.sources import MovieEnrichmentData, ShowtimeRow
from marquise.domain.entities import Cinema
from marquise.interface_adapters.gateways.cinemacinema_scraper import (
    CinemaCinemaScraper,
)
from marquise.interface_adapters.sources.showtime_parser import (
    to_movie_enrichment,
    to_showtime_rows,
)

_CINEMA_NAME_MAPPINGS: dict[str, str] = {
    "Cinéma Beaubien": "beaubien",
    "Cinéma du Parc": "du-parc",
    "Cinéma du Musée": "du-musee",
}


class CinemaCinemaAdapter:
    """Adapter that maps a Cinema entity to CinemaCinemaSource params.

    The underlying source expects a venue slug (``"beaubien"``,
    ``"du-parc"``, ``"du-musee"``).  This adapter maps the cinema's
    display name to the correct slug.

    Parameters
    ----------
    source:
        The ``CinemaCinemaSource`` instance to delegate to (injected).
    """

    def __init__(self, source: CinemaCinemaScraper) -> None:
        self._source = source

    async def fetch_showtimes(
        self,
        cinema: Cinema,
        start_date: datetime,
        end_date: datetime,
    ) -> list[ShowtimeRow]:
        """Fetch showtimes for a cinema from CinemaCinema.

        Args:
            cinema: The cinema entity to fetch for.
            start_date: Start of date range (inclusive).
            end_date: End of date range (inclusive).

        Returns:
            The listed showtimes as ``ShowtimeRow``s.
        """
        venue = _CINEMA_NAME_MAPPINGS.get(cinema.name, cinema.name)
        raw_rows = await self._source.fetch_showtimes(
            cinema_name=venue,
            start_date=start_date,
            end_date=end_date,
        )
        return to_showtime_rows(raw_rows)

    async def fetch_movie_detail(
        self,
        identifier: str,
    ) -> MovieEnrichmentData | None:
        """Fetch enriched movie metadata from CinemaCinema.

        Args:
            identifier: The film slug (e.g. ``"salo-or-the-120-days-of-sodom-1958"``).

        Returns:
            The movie enrichment, or ``None`` when the source has none.
        """
        raw_detail = await self._source.fetch_movie_detail(slug=identifier)
        return to_movie_enrichment(raw_detail) if raw_detail else None
