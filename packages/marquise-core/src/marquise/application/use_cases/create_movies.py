"""Command use case: create the movies that are missing from storage."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from uuid import uuid4

from marquise.application.repositories import MovieRepository
from marquise.domain.entities import Movie
from marquise.domain.value_objects import MovieId

logger = logging.getLogger(__name__)


class CreateMoviesCommand:
    """Create one movie per key and tie every source movie to it.

    Source movies sharing a key are one film, so they share one movie.
    Existing details are never updated.
    """

    @dataclass(frozen=True, slots=True)
    class MovieInput:
        saved_title: str
        key: str
        tmdb_id: str | None = None
        release_year: int | None = None
        description: str | None = None
        directors: tuple[str, ...] | None = None
        cast: tuple[str, ...] | None = None
        duration_minutes: int | None = None
        poster_url: str | None = None
        trailer_url: str | None = None
        genres: tuple[str, ...] | None = None
        original_title: str | None = None
        rating: str | None = None
        origin_countries: tuple[str, ...] | None = None

        def __post_init__(self) -> None:
            for field in ("saved_title", "key"):
                if not isinstance(getattr(self, field), str):
                    raise TypeError(f"{field} must be a string")
            self._check_optional(
                str,
                "tmdb_id",
                "description",
                "poster_url",
                "trailer_url",
                "original_title",
                "rating",
            )
            self._check_optional(int, "release_year", "duration_minutes")
            self._check_optional(
                tuple, "directors", "cast", "genres", "origin_countries"
            )

        def _check_optional(self, expected_type: type, *fields: str) -> None:
            for field in fields:
                value = getattr(self, field)
                if value is not None and not isinstance(value, expected_type):
                    raise TypeError(f"{field} must be a {expected_type.__name__}")

    @dataclass(frozen=True, slots=True)
    class InputData:
        movies: tuple[CreateMoviesCommand.MovieInput, ...]

        def __post_init__(self) -> None:
            if not isinstance(self.movies, tuple):
                raise TypeError("movies must be a tuple")
            for movie in self.movies:
                if not isinstance(movie, CreateMoviesCommand.MovieInput):
                    raise TypeError("movies must only contain MovieInput")

    @dataclass(frozen=True, slots=True)
    class OutputData:
        movie_ids: tuple[str, ...]

    @dataclass(frozen=True, slots=True)
    class KeyedMovie:
        key: str
        movie: Movie

    def __init__(self, movie_repository: MovieRepository) -> None:
        self._movie_repository = movie_repository

    async def execute(self, input_data: InputData) -> OutputData:
        """Create one movie per key.

        Every source movie becomes an entity first, so invalid details raise
        before anything is saved, even for a movie its key would drop.

        Args:
            input_data: The missing movies, keyed by the film they belong to.

        Returns:
            The ID of each movie created or reused, one per key.

        Raises:
            ValueError: If a source movie's details make an invalid movie.
        """
        keyed_movies = tuple(
            self.KeyedMovie(
                key=movie.key,
                movie=Movie(
                    id=MovieId(value=uuid4().hex),
                    title=movie.saved_title,
                    description=movie.description,
                    directors=movie.directors,
                    cast=movie.cast,
                    duration_minutes=movie.duration_minutes,
                    release_year=movie.release_year,
                    poster_url=movie.poster_url,
                    trailer_url=movie.trailer_url,
                    genres=movie.genres,
                    original_title=movie.original_title,
                    rating=movie.rating,
                    origin_countries=movie.origin_countries,
                    tmdb_id=movie.tmdb_id,
                ),
            )
            for movie in input_data.movies
        )
        saved_movies = await self._save_all(self._pick_one_per_key(keyed_movies))
        logger.info("Created or reused %d movies", len(saved_movies))
        return self.OutputData(
            movie_ids=tuple(movie.id.value for movie in saved_movies)
        )

    @staticmethod
    def _pick_one_per_key(keyed_movies: tuple[KeyedMovie, ...]) -> tuple[Movie, ...]:
        """Pick one movie to create per key.

        A movie with a TMDB identity replaces one without, because it carries
        the identity. Among movies without one, the first one wins.
        """
        unmatched = {
            keyed.key: keyed.movie
            for keyed in reversed(keyed_movies)
            if keyed.movie.tmdb_id is None
        }
        matched = {
            keyed.key: keyed.movie
            for keyed in keyed_movies
            if keyed.movie.tmdb_id is not None
        }
        return tuple((unmatched | matched).values())

    async def _save_all(self, movies: tuple[Movie, ...]) -> tuple[Movie, ...]:
        """Create or reuse each distinct film without updating existing details."""
        saved_movies = await asyncio.gather(
            *(self._movie_repository.create_or_reuse(movie) for movie in movies)
        )
        return tuple(saved_movies)
