"""Adapter mapping movie display rows to application read models."""

from __future__ import annotations

from marquise.application.readers import MovieReader
from marquise.interface_adapters.gateways.movie_reader import MovieReadGateway
from marquise.interface_adapters.mappers import to_movie_data


class PostgresMovieReader(MovieReader):
    """Map projections supplied by an injected movie read gateway."""

    def __init__(self, gateway: MovieReadGateway) -> None:
        """Initialize with the plain-data gateway."""
        self._gateway = gateway

    async def find_by_id(self, movie_id: str) -> MovieReader.MovieData | None:
        """Return one display projection for an exact ID, or None if missing."""
        row = await self._gateway.find_by_id(movie_id)
        return to_movie_data(row) if row is not None else None
