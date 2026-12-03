"""Adapter for Cinema Public source.

Translates a ``Cinema`` entity into the ``cinema_name`` param expected
by ``CinemaPublicSource``, then delegates scraping.
"""

from __future__ import annotations

from datetime import datetime

from marquise.application.sources import MovieEnrichmentData, ShowtimeRow
from marquise.domain.entities import Cinema
from marquise.interface_adapters.gateways.cinemapublic_scraper import (
    CinemaPublicScraper,
)
from marquise.interface_adapters.sources.showtime_parser import (
    to_movie_enrichment,
    to_showtime_rows,
)

_CINEMA_NAME_MAPPINGS: dict[str, str] = {
    "Cinéma Public": "casa-d-italia",
    "Cinema Public — Casa d'Italia": "casa-d-italia",
    "Cinema Public — Livart": "livart",
}


class CinemaPublicAdapter:
    """Adapter that maps a Cinema entity to CinemaPublicSource params.

    The underlying source expects a venue slug (``"casa-d-italia"``,
    ``"livart"``).  This adapter maps the cinema's display name to the
    correct slug.

    Parameters
    ----------
    source:
        The ``CinemaPublicSource`` instance to delegate to (injected).
    """

    def __init__(self, source: CinemaPublicScraper) -> None:
        self._source = source

    async def fetch_showtimes(
        self,
        cinema: Cinema,
        start_date: datetime,
        end_date: datetime,
    ) -> list[ShowtimeRow]:
        """Fetch showtimes for a cinema from Cinema Public.

        Args:
            cinema: The cinema entity to fetch for.
            start_date: Start of date range (inclusive).
            end_date: End of date range (inclusive).

        Returns:
            The listed showtimes as ``ShowtimeRow``s.
        """
        try:
            venue = _CINEMA_NAME_MAPPINGS[cinema.name]
        except KeyError:
            valid = ", ".join(sorted(_CINEMA_NAME_MAPPINGS))
            raise ValueError(
                f"Unknown Cinema Public venue: '{cinema.name}'. "
                f"Valid cinema names: {valid}"
            ) from None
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
        """Fetch enriched movie metadata from Cinema Public.

        Args:
            identifier: The film detail page URL
                (e.g. ``"https://cinemapublic.ca/en/films/kairos/"``).

        Returns:
            The movie enrichment, or ``None`` when the source has none.
        """
        raw_detail = await self._source.fetch_movie_detail(movie_url=identifier)
        return to_movie_enrichment(raw_detail) if raw_detail else None
