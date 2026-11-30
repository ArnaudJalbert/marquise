"""PostgreSQL movie-first screening projection."""

from __future__ import annotations

from datetime import datetime

import asyncpg

from marquise.application.page import calculate_page_offset
from marquise.application.readers.screening_movie_reader import ScreeningMovieReader
from marquise.domain.constants import MONTREAL_TIME_ZONE
from marquise.domain.value_objects import HourFilter
from marquise.infrastructure.postgres.timestamps import to_naive_utc
from marquise.interface_adapters.gateways.base import GatewayPage

type _FilterRequest = (
    ScreeningMovieReader.SearchRequest | ScreeningMovieReader.DayCountRequest
)


class PostgresScreeningMovieReadGateway:
    """Page movies or count days over one shared qualifying-screening filter."""

    def __init__(self, pool: asyncpg.Pool, schema: str) -> None:
        """Inject the open connection pool and schema."""
        self._pool = pool
        self._schema = schema

    async def search(self, request: ScreeningMovieReader.SearchRequest) -> GatewayPage:
        """Use one SQL snapshot for eligibility, totals, ordering and previews."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                f'''
                WITH qualifying AS (
                    SELECT s.*, c.name AS cinema_name,
                           row_number() OVER (
                               PARTITION BY s.movie_id ORDER BY s.showtime, s.id
                           ) AS rank
                    {self._build_qualifying_screenings_sql()}
                ), eligible AS (
                    SELECT movie_id, showtime AS next_showtime
                    FROM qualifying WHERE rank = 1
                ), selected AS (
                    SELECT * FROM eligible
                    ORDER BY next_showtime, movie_id LIMIT $11 OFFSET $12
                )
                SELECT totals.total, m.id, m.title, m.release_year, m.directors,
                       m.duration_minutes, m.description, m.poster_url,
                       m.tmdb_rating, m.tmdb_vote_count,
                       q.id AS screening_id, q.cinema_id, q.cinema_name,
                       q.showtime, q.language, q.ticket_url, q.room
                FROM (SELECT count(*) AS total FROM eligible) totals
                LEFT JOIN selected p ON true
                LEFT JOIN "{self._schema}".movies m ON m.id = p.movie_id
                LEFT JOIN qualifying q ON q.movie_id = p.movie_id AND q.rank <= 3
                ORDER BY p.next_showtime, p.movie_id, q.showtime, q.id
                ''',
                *self._bind_filter_arguments(request),
                request.size,
                calculate_page_offset(request.page, request.size),
            )
        movies: dict[str, dict] = {}
        for row in rows:
            if row["id"] is None:
                continue
            movie = movies.setdefault(
                row["id"],
                {
                    key: row[key]
                    for key in (
                        "id",
                        "title",
                        "release_year",
                        "directors",
                        "duration_minutes",
                        "description",
                        "poster_url",
                        "tmdb_rating",
                        "tmdb_vote_count",
                    )
                },
            )
            movie.setdefault("screenings", []).append(
                {
                    "id": row["screening_id"],
                    "movie_id": row["id"],
                    "movie_title": row["title"],
                    "cinema_id": row["cinema_id"],
                    "cinema_name": row["cinema_name"],
                    "showtime": row["showtime"],
                    "language": row["language"],
                    "ticket_url": row["ticket_url"],
                    "room": row["room"],
                }
            )
        return GatewayPage(rows=list(movies.values()), total=rows[0]["total"])

    async def count_days(
        self, request: ScreeningMovieReader.DayCountRequest
    ) -> list[dict]:
        """Count every qualifying screening per Montréal date in one SQL query."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                f"""
                SELECT ((s.showtime AT TIME ZONE 'UTC')
                        AT TIME ZONE '{MONTREAL_TIME_ZONE.key}')::date AS day,
                       count(*)::int AS screenings
                {self._build_qualifying_screenings_sql()}
                GROUP BY day ORDER BY day
                """,
                *self._bind_filter_arguments(request),
            )
        return [dict(row) for row in rows]

    async def find_by_cinema(
        self, request: ScreeningMovieReader.CinemaMoviesRequest
    ) -> GatewayPage:
        """Page a cinema's distinct movies by title, with the true total."""
        where_clause = (
            "WHERE s.cinema_id = $1 AND s.showtime >= $2 AND s.showtime <= $3"
        )
        arguments = (
            request.cinema_id,
            to_naive_utc(request.start),
            to_naive_utc(request.end),
        )
        async with self._pool.acquire() as connection:
            total = await connection.fetchval(
                f"""
                SELECT COUNT(DISTINCT s.movie_id)
                FROM "{self._schema}".screenings s
                {where_clause}
                """,
                *arguments,
            )
            rows = await connection.fetch(
                f"""
                SELECT * FROM (
                    SELECT DISTINCT ON (m.id) m.id, m.title, m.release_year,
                           m.directors, m.cast_members, m.duration_minutes,
                           m.description, m.poster_url, m.trailer_url, m.genres,
                           m.original_title, m.rating, m.origin_countries
                    FROM "{self._schema}".screenings s
                    JOIN "{self._schema}".movies m ON s.movie_id = m.id
                    {where_clause}
                    ORDER BY m.id
                ) AS distinct_movies
                ORDER BY title
                LIMIT $4 OFFSET $5
                """,
                *arguments,
                request.size,
                calculate_page_offset(request.page, request.size),
            )
        return GatewayPage(rows=[dict(row) for row in rows], total=total)

    def _build_qualifying_screenings_sql(self) -> str:
        """Return the listing's FROM and WHERE clauses over arguments $1 to $10."""
        return f'''
            FROM "{self._schema}".screenings s
            JOIN "{self._schema}".cinemas c ON c.id = s.cinema_id
            JOIN "{self._schema}".movies m ON m.id = s.movie_id
            WHERE s.showtime >= $1
              AND ($2::timestamp IS NULL OR s.showtime <= $2)
              AND s.showtime > $3
              AND ($4::text IS NULL OR m.title ILIKE '%' || $4 || '%')
              AND (cardinality($5::text[]) = 0 OR s.cinema_id = ANY($5))
              AND (cardinality($6::text[]) = 0 OR s.language = ANY($6))
              AND (cardinality($7::int[]) = 0 OR EXISTS (
                   SELECT 1 FROM unnest($7::int[], $8::int[]) h(lo, hi)
                   WHERE int4range(h.lo, h.hi) @> extract(
                       hour FROM (s.showtime AT TIME ZONE 'UTC')
                           AT TIME ZONE '{MONTREAL_TIME_ZONE.key}'
                   )::int
                   ) <> $9::boolean)
              AND NOT s.cinema_id = ANY($10::text[])
        '''

    @classmethod
    def _bind_filter_arguments(
        cls, request: _FilterRequest
    ) -> tuple[datetime | str | list[str] | list[int] | bool | None, ...]:
        """Return the values bound to the shared filter's $1 to $10."""
        return (
            to_naive_utc(request.start),
            cls._bind_end_argument(request.end),
            to_naive_utc(request.now),
            cls._bind_title_argument(request.title),
            list(request.cinemas),
            list(request.languages),
            *cls._bind_hour_arguments(request.hours),
            list(request.excluded_cinemas),
        )

    @staticmethod
    def _bind_end_argument(end: datetime | None) -> datetime | None:
        """Return the naive UTC end bound, or None for an open-ended window."""
        return None if end is None else to_naive_utc(end)

    @staticmethod
    def _bind_title_argument(title: str | None) -> str | None:
        """Return the trimmed title search, or None when there is none."""
        return None if not title else title.strip()

    @staticmethod
    def _bind_hour_arguments(
        hours: HourFilter | None,
    ) -> tuple[list[int], list[int], bool]:
        """Return the hour range starts, ends and exclusion flag for $7 to $9."""
        hour_ranges = hours.ranges if hours else ()
        return (
            [item.start for item in hour_ranges],
            [item.end for item in hour_ranges],
            hours is not None and hours.excluded,
        )
