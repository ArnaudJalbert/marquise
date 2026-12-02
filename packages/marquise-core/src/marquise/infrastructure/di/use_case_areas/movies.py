"""Wired movie use cases and queries."""

from __future__ import annotations

from dataclasses import dataclass

import asyncpg

from marquise.application.queries.get_movie import GetMovieQuery
from marquise.application.queries.get_movie_screenings import GetMovieScreeningsQuery
from marquise.application.queries.list_movies import ListMoviesQuery
from marquise.application.use_cases.merge_movies import MergeMoviesUseCase
from marquise.application.use_cases.refresh_movies import RefreshMoviesUseCase
from marquise.infrastructure.di.import_use_cases import (
    build_merge_movies_use_case,
    build_refresh_movies_use_case,
)
from marquise.infrastructure.di.queries import (
    build_get_movie_query,
    build_get_movie_screenings_query,
    build_list_movies_query,
)
from marquise.infrastructure.postgres.config.settings import Settings


@dataclass(frozen=True, slots=True)
class MovieUseCases:
    """Wired use cases and queries that read, refresh and merge movies."""

    list_movies_query: ListMoviesQuery
    get_movie_query: GetMovieQuery
    get_movie_screenings_query: GetMovieScreeningsQuery
    refresh_movies_use_case: RefreshMoviesUseCase
    merge_movies_use_case: MergeMoviesUseCase


def build_movie_use_cases(pool: asyncpg.Pool, settings: Settings) -> MovieUseCases:
    """Wire every movie use case and query.

    Args:
        pool: Open connection pool shared by every gateway.
        settings: Settings that name the database schema and the TMDB API key.

    Returns:
        The movie use cases and queries.
    """
    return MovieUseCases(
        list_movies_query=build_list_movies_query(pool, settings.schema),
        get_movie_query=build_get_movie_query(pool, settings.schema),
        get_movie_screenings_query=build_get_movie_screenings_query(
            pool, settings.schema
        ),
        refresh_movies_use_case=build_refresh_movies_use_case(
            pool, settings.schema, settings.tmdb_api_key
        ),
        merge_movies_use_case=build_merge_movies_use_case(
            pool, settings.schema, settings.tmdb_api_key
        ),
    )
