"""Integration tests for PostgresMovieReadGateway SQL."""

from __future__ import annotations

import asyncpg
import pytest

from marquise.infrastructure.postgres.gateways.movie import PostgresMovieGateway
from marquise.infrastructure.postgres.gateways.movie_reader import (
    PostgresMovieReadGateway,
)


@pytest.fixture
def reader(db_pool: asyncpg.Pool) -> PostgresMovieReadGateway:
    """Provide the movie reader over the test schema."""
    return PostgresMovieReadGateway(db_pool, "marquise-test")


@pytest.mark.asyncio
async def test_find_by_id_returns_display_row(
    reader: PostgresMovieReadGateway, movie_gateway: PostgresMovieGateway
) -> None:
    """A stored movie comes back as one plain row with its display columns."""
    await movie_gateway.save(
        movie_id="mov-001",
        title="Inception",
        release_year=2010,
        directors="Christopher Nolan",
        cast="Leonardo DiCaprio,Joseph Gordon-Levitt",
        duration_minutes=148,
        tmdb_id="27205",
        tmdb_rating=8.4,
        tmdb_vote_count=38000,
    )

    row = await reader.find_by_id("mov-001")

    assert row == {
        "id": "mov-001",
        "title": "Inception",
        "release_year": 2010,
        "directors": "Christopher Nolan",
        "cast_members": "Leonardo DiCaprio,Joseph Gordon-Levitt",
        "duration_minutes": 148,
        "description": None,
        "poster_url": None,
        "trailer_url": None,
        "genres": None,
        "original_title": None,
        "rating": None,
        "origin_countries": None,
        "tmdb_rating": 8.4,
        "tmdb_vote_count": 38000,
    }


@pytest.mark.asyncio
async def test_find_by_id_returns_none_when_missing(
    reader: PostgresMovieReadGateway,
) -> None:
    """An unknown movie ID returns None."""
    assert await reader.find_by_id("missing") is None
