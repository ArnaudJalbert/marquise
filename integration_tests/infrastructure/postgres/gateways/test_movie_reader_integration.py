"""Integration tests for PostgresMovieReadGateway SQL."""

from __future__ import annotations

import pytest

from marquise.infrastructure.postgres.gateways.movie import PostgresMovieGateway
from marquise.infrastructure.postgres.gateways.movie_reader import (
    PostgresMovieReadGateway,
)


@pytest.mark.asyncio
async def test_find_by_id_returns_display_row(
    movie_read_gateway: PostgresMovieReadGateway, movie_gateway: PostgresMovieGateway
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

    row = await movie_read_gateway.find_by_id("mov-001")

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
    movie_read_gateway: PostgresMovieReadGateway,
) -> None:
    """An unknown movie ID returns None."""
    assert await movie_read_gateway.find_by_id("missing") is None


@pytest.mark.asyncio
async def test_find_by_ids_returns_matching_rows_and_omits_missing(
    movie_read_gateway: PostgresMovieReadGateway, movie_gateway: PostgresMovieGateway
) -> None:
    """A bulk lookup returns the stored movies and skips unknown IDs."""
    await movie_gateway.save(movie_id="mov-bulk-1", title="Bulk One")
    await movie_gateway.save(movie_id="mov-bulk-2", title="Bulk Two")

    rows = await movie_read_gateway.find_by_ids(
        ["mov-bulk-1", "mov-bulk-2", "mov-bulk-missing"]
    )

    assert {row["id"] for row in rows} == {"mov-bulk-1", "mov-bulk-2"}


@pytest.mark.asyncio
async def test_search_returns_title_ordered_slice_with_total(
    movie_read_gateway: PostgresMovieReadGateway, movie_gateway: PostgresMovieGateway
) -> None:
    """Limit and offset slice the title-ordered rows, and total counts them all."""
    for index in range(5):
        await movie_gateway.save(movie_id=f"mov-page-{index}", title=f"Page {index}")

    page = await movie_read_gateway.search(title_filter=None, limit=2, offset=1)

    assert [row["title"] for row in page.rows] == ["Page 1", "Page 2"]
    assert page.total == 5


@pytest.mark.asyncio
async def test_search_filters_title_case_insensitively(
    movie_read_gateway: PostgresMovieReadGateway, movie_gateway: PostgresMovieGateway
) -> None:
    """A title filter matches a substring regardless of case before paging."""
    await movie_gateway.save(movie_id="mov-match-1", title="Space Odyssey Downtown")
    await movie_gateway.save(movie_id="mov-match-2", title="Space Odyssey Uptown")
    await movie_gateway.save(movie_id="mov-nomatch", title="Landmark Feature")

    page = await movie_read_gateway.search(title_filter="odyssey", limit=1, offset=0)

    assert [row["title"] for row in page.rows] == ["Space Odyssey Downtown"]
    assert page.total == 2


@pytest.mark.asyncio
async def test_search_past_the_last_page_keeps_the_true_total(
    movie_read_gateway: PostgresMovieReadGateway, movie_gateway: PostgresMovieGateway
) -> None:
    """An offset beyond the matches returns no rows but still counts them."""
    for index in range(2):
        await movie_gateway.save(movie_id=f"mov-past-{index}", title=f"Past {index}")

    page = await movie_read_gateway.search(title_filter=None, limit=10, offset=100)

    assert page.rows == []
    assert page.total == 2
