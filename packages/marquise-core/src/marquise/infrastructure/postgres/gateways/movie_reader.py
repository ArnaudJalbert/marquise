"""PostgreSQL gateway for movie display projections."""

from __future__ import annotations

import asyncpg

from marquise.interface_adapters.gateways.base import GatewayPage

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

    async def find_by_ids(self, movie_ids: list[str]) -> list[dict]:
        """Return the display rows for the given IDs, omitting missing IDs."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                f'SELECT {_COLUMNS} FROM "{self._schema}".movies WHERE id = ANY($1)',
                movie_ids,
            )
        return [dict(row) for row in rows]

    async def search(
        self, title_filter: str | None, limit: int, offset: int
    ) -> GatewayPage:
        """Return one page of display rows ordered by title, plus the true total.

        Args:
            title_filter: Optional case-insensitive substring of the title.
            limit: Max number of rows to return.
            offset: Number of matching rows to skip.

        Returns:
            The page of rows and the count of every row matching the filter.
        """
        table = f'"{self._schema}".movies'
        where_clause = "WHERE LOWER(title) LIKE LOWER($1)" if title_filter else ""
        params: list = [f"%{title_filter}%"] if title_filter else []
        async with self._pool.acquire() as connection:
            # COUNT(*) OVER() rides along with the page, so a non-empty page
            # costs one round trip. An empty page has no row to read it off,
            # so that case falls back to a separate COUNT(*).
            rows = await connection.fetch(
                f"""
                SELECT {_COLUMNS}, COUNT(*) OVER() AS __total
                FROM {table}
                {where_clause}
                ORDER BY title
                LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}
                """,
                *params,
                limit,
                offset,
            )
            if not rows:
                total = await connection.fetchval(
                    f"SELECT COUNT(*) FROM {table} {where_clause}", *params
                )
                return GatewayPage(rows=[], total=total)
        result_rows = [dict(row) for row in rows]
        for row in result_rows:
            row.pop("__total")
        return GatewayPage(rows=result_rows, total=rows[0]["__total"])
