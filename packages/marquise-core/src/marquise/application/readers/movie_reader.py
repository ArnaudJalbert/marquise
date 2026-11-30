"""Read port for movie display data."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from marquise.application.page import Page


class MovieReader(ABC):
    """Read movie display data without constructing domain entities."""

    @dataclass(frozen=True, slots=True)
    class MovieData:
        """Display data for one movie."""

        id: str
        title: str
        release_year: int | None = None
        directors: tuple[str, ...] | None = None
        cast: tuple[str, ...] | None = None
        duration_minutes: int | None = None
        description: str | None = None
        poster_url: str | None = None
        trailer_url: str | None = None
        genres: tuple[str, ...] | None = None
        original_title: str | None = None
        rating: str | None = None
        origin_countries: tuple[str, ...] | None = None
        tmdb_rating: float | None = None
        tmdb_vote_count: int | None = None

    @abstractmethod
    async def find_by_id(self, movie_id: str) -> MovieData | None:
        """Return one movie projection, or None when its ID is missing."""
        ...

    @abstractmethod
    async def find_by_ids(self, movie_ids: list[str]) -> list[MovieData]:
        """Return the projections for the given IDs, omitting missing IDs."""
        ...

    @abstractmethod
    async def search(
        self, title_filter: str | None, limit: int, offset: int
    ) -> Page[MovieReader.MovieData]:
        """Return one page of movies ordered by title, plus the true total.

        A title filter matches a case-insensitive substring of the title.
        """
        ...
