"""PostgreSQL gateway for movie display projections."""

from __future__ import annotations

import asyncpg

_COLUMNS = (
    "id, title, release_year, directors, cast_members, duration_minutes,"
    " description, poster_url, trailer_url, genres, original_title, rating,"
    " origin_countries, tmdb_rating, tmdb_vote_count"
)


class PostgresMovieReadGateway:
    """Read plain movie display rows from PostgreSQL."""

    def __init__(self, pool: asyncpg.Pool, schema: str) -> None:
        """Initialize with an open connection pool and schema."""
        self._pool = pool
        self._schema = schema

    async def find_by_id(self, movie_id: str) -> dict | None:
        """Return one display row for an exact ID, or None if missing."""
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                f'SELECT {_COLUMNS} FROM "{self._schema}".movies WHERE id = $1',
                movie_id,
            )
        return dict(row) if row is not None else None
