"""Abstract repository for movie persistence."""

from __future__ import annotations

from abc import ABC, abstractmethod

from marquise.domain.entities import Movie
from marquise.domain.value_objects import MovieId


class MovieRepository(ABC):
    """Abstract interface for movie data persistence."""

    @abstractmethod
    async def create_or_reuse(self, movie: Movie) -> Movie:
        """Create a movie or reuse its identity/title without changing details.

        A title already assigned to another known identity must be rejected.
        """
        ...

    @abstractmethod
    async def find_by_tmdb_id(self, tmdb_id: str) -> Movie | None:
        """Find a movie by its TMDB film id, or return None."""
        ...

    @abstractmethod
    async def find_by_titles(self, titles: list[str]) -> list[Movie]:
        """Find candidate movies containing any title term, case-insensitively.

        Args:
            titles: The title terms to search for.

        Returns:
            Candidate Movie entities. Terms with no match are silently omitted.
        """
        ...

    @abstractmethod
    async def exists_by_id(self, movie_id: MovieId) -> bool:
        """Check whether a movie exists with the given ID.

        Args:
            movie_id: The ID to check for.

        Returns:
            True if a movie with that ID exists, False otherwise.
        """
        ...
