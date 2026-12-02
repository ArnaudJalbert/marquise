"""Read-query dependency wiring."""

from __future__ import annotations

from datetime import UTC, datetime

import asyncpg

from marquise.application.queries.browse_screening_movies import (
    BrowseScreeningMoviesQuery,
)
from marquise.application.queries.count_screening_days import CountScreeningDaysQuery
from marquise.application.queries.get_cinema import GetCinemaQuery
from marquise.application.queries.get_cinema_movies import GetCinemaMoviesQuery
from marquise.application.queries.get_cinema_screenings import GetCinemaScreeningsQuery
from marquise.application.queries.get_cinema_source import GetCinemaSourceQuery
from marquise.application.queries.get_movie import GetMovieQuery
from marquise.application.queries.get_movie_screenings import GetMovieScreeningsQuery
from marquise.application.queries.get_screening import GetScreeningQuery
from marquise.application.queries.list_cinema_source_assignments import (
    ListCinemaSourceAssignmentsQuery,
)
from marquise.application.queries.list_cinemas import ListCinemasQuery
from marquise.application.queries.list_movies import ListMoviesQuery
from marquise.application.queries.list_sources import ListSourcesQuery
from marquise.application.queries.search_screenings import SearchScreeningsQuery
from marquise.infrastructure.postgres.gateways.cinema import PostgresCinemaGateway
from marquise.infrastructure.postgres.gateways.cinema_reader import (
    PostgresCinemaReadGateway,
)
from marquise.infrastructure.postgres.gateways.cinema_source_assignment_reader import (
    PostgresCinemaSourceAssignmentReadGateway,
)
from marquise.infrastructure.postgres.gateways.movie import PostgresMovieGateway
from marquise.infrastructure.postgres.gateways.movie_reader import (
    PostgresMovieReadGateway,
)
from marquise.infrastructure.postgres.gateways.screening_movie_reader import (
    PostgresScreeningMovieReadGateway,
)
from marquise.infrastructure.postgres.gateways.screening_reader import (
    PostgresScreeningReadGateway,
)
from marquise.infrastructure.postgres.gateways.source_definition_reader import (
    PostgresSourceDefinitionReadGateway,
)
from marquise.interface_adapters.readers.cinema_reader import PostgresCinemaReader
from marquise.interface_adapters.readers.cinema_source_assignment_reader import (
    PostgresCinemaSourceAssignmentReader,
)
from marquise.interface_adapters.readers.movie_reader import PostgresMovieReader
from marquise.interface_adapters.readers.screening_movie_reader import (
    PostgresScreeningMovieReader,
)
from marquise.interface_adapters.readers.screening_reader import PostgresScreeningReader
from marquise.interface_adapters.readers.source_definition_reader import (
    PostgresSourceDefinitionReader,
)
from marquise.interface_adapters.repositories.cinema_repository import (
    PostgresCinemaRepository,
)
from marquise.interface_adapters.repositories.movie_repository import (
    PostgresMovieRepository,
)


def _build_screening_reader(pool: asyncpg.Pool, schema: str) -> PostgresScreeningReader:
    """Build the screening display reader."""
    return PostgresScreeningReader(
        gateway=PostgresScreeningReadGateway(pool=pool, schema=schema)
    )


def _build_screening_movie_reader(
    pool: asyncpg.Pool, schema: str
) -> PostgresScreeningMovieReader:
    """Build the movie-first screening reader."""
    return PostgresScreeningMovieReader(
        gateway=PostgresScreeningMovieReadGateway(pool, schema)
    )


def _build_cinema_source_assignment_reader(
    pool: asyncpg.Pool, schema: str
) -> PostgresCinemaSourceAssignmentReader:
    """Build the cinema-source assignment display reader."""
    return PostgresCinemaSourceAssignmentReader(
        gateway=PostgresCinemaSourceAssignmentReadGateway(pool=pool, schema=schema)
    )


def build_get_screening_query(pool: asyncpg.Pool, schema: str) -> GetScreeningQuery:
    """Build the single-screening query with its display reader."""
    return GetScreeningQuery(screening_reader=_build_screening_reader(pool, schema))


def _build_cinema_reader(pool: asyncpg.Pool, schema: str) -> PostgresCinemaReader:
    """Build the cinema display reader."""
    return PostgresCinemaReader(
        gateway=PostgresCinemaReadGateway(pool=pool, schema=schema)
    )


def build_get_cinema_query(pool: asyncpg.Pool, schema: str) -> GetCinemaQuery:
    """Build the single-cinema query with its display reader."""
    return GetCinemaQuery(cinema_reader=_build_cinema_reader(pool, schema))


def _build_movie_reader(pool: asyncpg.Pool, schema: str) -> PostgresMovieReader:
    """Build the movie display reader."""
    return PostgresMovieReader(
        gateway=PostgresMovieReadGateway(pool=pool, schema=schema)
    )


def build_get_movie_query(pool: asyncpg.Pool, schema: str) -> GetMovieQuery:
    """Build the single-movie query with its display reader."""
    return GetMovieQuery(movie_reader=_build_movie_reader(pool, schema))


def build_list_movies_query(pool: asyncpg.Pool, schema: str) -> ListMoviesQuery:
    """Build the movie listing query with its display reader."""
    return ListMoviesQuery(movie_reader=_build_movie_reader(pool, schema))


def build_list_cinemas_query(pool: asyncpg.Pool, schema: str) -> ListCinemasQuery:
    """Build the cinema listing query with its display reader."""
    return ListCinemasQuery(cinema_reader=_build_cinema_reader(pool, schema))


def build_get_cinema_movies_query(
    pool: asyncpg.Pool, schema: str
) -> GetCinemaMoviesQuery:
    """Build the cinema-movies query with its cinema and movie-first readers."""
    return GetCinemaMoviesQuery(
        cinema_reader=_build_cinema_reader(pool, schema),
        screening_movie_reader=_build_screening_movie_reader(pool, schema),
    )


def build_get_cinema_screenings_query(
    pool: asyncpg.Pool, schema: str
) -> GetCinemaScreeningsQuery:
    """Build cinema-screening query."""
    return GetCinemaScreeningsQuery(
        cinema_repository=PostgresCinemaRepository(
            gateway=PostgresCinemaGateway(pool=pool, schema=schema)
        ),
        screening_reader=_build_screening_reader(pool, schema),
    )


def build_get_movie_screenings_query(
    pool: asyncpg.Pool, schema: str
) -> GetMovieScreeningsQuery:
    """Build movie-screening query."""
    return GetMovieScreeningsQuery(
        movie_repository=PostgresMovieRepository(
            gateway=PostgresMovieGateway(pool=pool, schema=schema)
        ),
        screening_reader=_build_screening_reader(pool, schema),
    )


def build_list_cinema_source_assignments_query(
    pool: asyncpg.Pool, schema: str
) -> ListCinemaSourceAssignmentsQuery:
    """Build cinema-source assignment query."""
    return ListCinemaSourceAssignmentsQuery(
        reader=_build_cinema_source_assignment_reader(pool, schema)
    )


def build_get_cinema_source_query(
    pool: asyncpg.Pool, schema: str
) -> GetCinemaSourceQuery:
    """Build cinema-source lookup query."""
    return GetCinemaSourceQuery(
        reader=_build_cinema_source_assignment_reader(pool, schema)
    )


def build_list_sources_query(pool: asyncpg.Pool, schema: str) -> ListSourcesQuery:
    """Build registered-source listing query."""
    return ListSourcesQuery(
        source_definition_reader=PostgresSourceDefinitionReader(
            gateway=PostgresSourceDefinitionReadGateway(pool=pool, schema=schema)
        )
    )


def build_search_screenings_query(
    pool: asyncpg.Pool, schema: str
) -> SearchScreeningsQuery:
    """Build screening-search query."""
    return SearchScreeningsQuery(
        screening_reader=_build_screening_reader(pool, schema),
        cinema_repository=PostgresCinemaRepository(
            gateway=PostgresCinemaGateway(pool=pool, schema=schema)
        ),
        movie_repository=PostgresMovieRepository(
            gateway=PostgresMovieGateway(pool=pool, schema=schema)
        ),
    )


def build_browse_screening_movies_query(
    pool: asyncpg.Pool, schema: str
) -> BrowseScreeningMoviesQuery:
    """Build the movie-first reader and inject the request clock."""
    return BrowseScreeningMoviesQuery(
        reader=_build_screening_movie_reader(pool, schema),
        clock=lambda: datetime.now(UTC),
    )


def build_count_screening_days_query(
    pool: asyncpg.Pool, schema: str
) -> CountScreeningDaysQuery:
    """Build the daily screening-count reader and inject the request clock."""
    return CountScreeningDaysQuery(
        reader=_build_screening_movie_reader(pool, schema),
        clock=lambda: datetime.now(UTC),
    )
