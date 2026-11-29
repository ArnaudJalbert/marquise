"""Adapter for Cine Starz source."""

from __future__ import annotations

from datetime import datetime

from marquise.application.sources import MovieEnrichmentData, ShowtimeRow
from marquise.domain.entities import Cinema
from marquise.interface_adapters.gateways.showtime_source import (
    ShowtimeSource,
)
from marquise.interface_adapters.sources.showtime_parser import (
    to_movie_enrichment,
    to_showtime_rows,
)

_CINEMA_VENUE_MAPPINGS: dict[str, str] = {
    "Ciné Starz Côte-des-Neiges": "CotedesNeiges",
    "Ciné Starz Deluxe Cavendish": "DeluxeCavendish",
}


class CineStarzAdapter:
    """Map Cine Starz cinema names to venue keys and delegate to source."""

    def __init__(self, source: ShowtimeSource) -> None:
        """Store injected Cine Starz source gateway."""
        self._source = source

    async def fetch_showtimes(
        self,
        cinema: Cinema,
        start_date: datetime,
        end_date: datetime,
    ) -> list[ShowtimeRow]:
        """Fetch showtimes for mapped Cine Starz cinema.

        Raises:
            ValueError: If cinema name has no Cine Starz venue mapping.
        """
        venue_key = _CINEMA_VENUE_MAPPINGS.get(cinema.name)
        if venue_key is None:
            raise ValueError(f"No Cine Starz venue mapping for cinema '{cinema.name}'")
        raw_rows = await self._source.fetch_showtimes(
            venue_key=venue_key,
            start_date=start_date,
            end_date=end_date,
        )
        return to_showtime_rows(raw_rows)

    async def fetch_movie_detail(self, identifier: str) -> MovieEnrichmentData | None:
        """Fetch movie metadata from Cine Starz.

        Args:
            identifier: Absolute Cine Starz movie page URL.
        """
        raw_detail = await self._source.fetch_movie_detail(identifier=identifier)
        return to_movie_enrichment(raw_detail) if raw_detail else None
