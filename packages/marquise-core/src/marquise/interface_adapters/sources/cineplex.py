"""Adapter for Cineplex source.

Translates a ``Cinema`` entity into the ``location_id`` parameter
expected by ``CineplexSource``, then delegates scraping.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from marquise.application.sources import MovieEnrichmentData, ShowtimeRow
from marquise.domain.entities import Cinema
from marquise.interface_adapters.gateways.showtime_source import (
    ShowtimeSource,
)
from marquise.interface_adapters.sources.showtime_parser import (
    to_movie_enrichment,
    to_showtime_rows,
)

_CINEMA_LOCATION_MAPPINGS: dict[str, int] = {
    "Cin\u00e9ma Starcit\u00e9 Montr\u00e9al": 9401,
    "Cin\u00e9ma Cineplex Odeon Quartier Latin": 9172,
    "Cin\u00e9ma Banque Scotia Montr\u00e9al": 9406,
    "Scotiabank Cinema Montreal": 9406,
    "Cin\u00e9ma Cineplex Forum et VIP": 9109,
    "Cin\u00e9ma Famous Players Carrefour Angrignon": 9195,
    "Cin\u00e9ma Cineplex Laval": 9408,
    "Cin\u00e9ma Cineplex Odeon Saint-Bruno": 9143,
    "Cin\u00e9ma Cineplex Odeon Brossard et VIP": 9185,
    "Cin\u00e9ma Cineplex Kirkland": 9407,
    "Cin\u00e9ma Cineplex Royalmount": 9121,
}


class CineplexAdapter:
    """Adapter that maps a Cinema entity to CineplexSource params.

    The underlying source expects a numeric ``location_id`` (theatre ID).
    This adapter maps the cinema's display name to the correct Cineplex
    theatre ID.

    Parameters
    ----------
    source:
        The ``CineplexSource`` instance to delegate to (injected).
    """

    def __init__(self, source: ShowtimeSource) -> None:
        self._source = source

    async def fetch_showtimes(
        self,
        cinema: Cinema,
        start_date: datetime,
        end_date: datetime,
    ) -> list[ShowtimeRow]:
        """Fetch showtimes for a cinema from Cineplex.

        Args:
            cinema: The cinema entity to fetch for.
            start_date: Start of date range (inclusive).
            end_date: End of date range (inclusive).

        Returns:
            The listed showtimes as ``ShowtimeRow``s.

        Raises:
            ValueError: If the cinema name is not mapped to a known
                Cineplex theatre ID.
        """
        location_id = _CINEMA_LOCATION_MAPPINGS.get(cinema.name)
        if location_id is None:
            raise ValueError(
                f"No Cineplex location ID mapping for cinema '{cinema.name}'"
            )
        raw_rows = await self._source.fetch_showtimes(
            location_id=location_id,
            start_date=start_date,
            end_date=end_date,
        )
        # Cineplex lists the same showtime under multiple experiences
        # (e.g. standard + IMAX), producing duplicate (movie_title, showtime)
        # pairs that would race on the DB unique constraint when upserted
        # concurrently. Keep the first occurrence of each pair.
        #
        # Cineplex also occasionally lists the same underlying session
        # (identical external_id / vista session ID) under two different
        # movie titles, which the (movie_title, showtime) key above would
        # not catch and which would instead violate the DB's unique
        # constraint on external_id. Dedupe on external_id first whenever
        # it looks like a real session ID (source falls back to 0 when
        # missing).
        # Dedupe the raw rows before parsing so the keys stay the raw
        # strings and skipped rows still claim their session.
        return to_showtime_rows(_drop_repeated_sessions(raw_rows))

    async def fetch_movie_detail(
        self,
        identifier: str,
    ) -> MovieEnrichmentData | None:
        """Fetch enriched movie metadata from Cineplex.

        Args:
            identifier: The film slug (e.g. ``"the-odyssey"``).

        Returns:
            The movie enrichment, or ``None`` when the source has none.
        """
        raw_detail = await self._source.fetch_movie_detail(slug=identifier)
        return to_movie_enrichment(raw_detail) if raw_detail else None


# Any: the scraper returns untyped dicts; showtime_parser types them after this.
def _drop_repeated_sessions(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the first raw row of each Cineplex session, in source order."""
    seen_keys: set[tuple[object, ...]] = set()
    unique_rows: list[dict[str, Any]] = []
    for row in raw_rows:
        key = _session_key(row)
        if key not in seen_keys:
            seen_keys.add(key)
            unique_rows.append(row)
    return unique_rows


def _session_key(row: dict[str, Any]) -> tuple[object, ...]:
    """Key a raw row by its session ID, or by title and showtime without a real one."""
    external_id = row.get("external_id")
    if external_id and external_id != "0":
        return ("external_id", external_id)
    return ("title_showtime", row.get("movie_title"), row.get("showtime"))
