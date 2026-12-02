"""Unit tests for the movie display adapter."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.page import Page
from marquise.application.readers import MovieReader
from marquise.interface_adapters.gateways.base import GatewayPage
from marquise.interface_adapters.gateways.movie_reader import MovieReadGateway
from marquise.interface_adapters.readers.movie_reader import PostgresMovieReader


@pytest.mark.asyncio
async def test_find_by_id_maps_gateway_row() -> None:
    """A gateway row becomes movie display data, splitting comma lists."""
    gateway = create_autospec(MovieReadGateway, instance=True)
    gateway.find_by_id.return_value = {
        "id": "mov-1",
        "title": "The Odyssey",
        "release_year": 2026,
        "directors": "Jane Director,John Director",
        "cast_members": "Actor One",
        "duration_minutes": 120,
        "description": "A long trip home.",
        "poster_url": "https://example.com/poster.jpg",
        "trailer_url": None,
        "genres": "Drama,Adventure",
        "original_title": "L'Odyssée",
        "rating": "PG",
        "origin_countries": None,
        "tmdb_rating": 8.1,
        "tmdb_vote_count": 1234,
    }

    result = await PostgresMovieReader(gateway=gateway).find_by_id("mov-1")

    assert result == MovieReader.MovieData(
        id="mov-1",
        title="The Odyssey",
        release_year=2026,
        directors=("Jane Director", "John Director"),
        cast=("Actor One",),
        duration_minutes=120,
        description="A long trip home.",
        poster_url="https://example.com/poster.jpg",
        genres=("Drama", "Adventure"),
        original_title="L'Odyssée",
        rating="PG",
        tmdb_rating=8.1,
        tmdb_vote_count=1234,
    )
    gateway.find_by_id.assert_awaited_once_with("mov-1")


@pytest.mark.asyncio
async def test_find_by_id_returns_none_when_missing() -> None:
    """A missing gateway row means no movie."""
    gateway = create_autospec(MovieReadGateway, instance=True)
    gateway.find_by_id.return_value = None

    assert await PostgresMovieReader(gateway=gateway).find_by_id("missing") is None


@pytest.mark.asyncio
async def test_find_by_ids_maps_each_gateway_row() -> None:
    """Every row the gateway finds becomes movie display data."""
    gateway = create_autospec(MovieReadGateway, instance=True)
    gateway.find_by_ids.return_value = [_minimal_row("mov-1", "Movie A")]

    result = await PostgresMovieReader(gateway=gateway).find_by_ids(["mov-1", "gone"])

    assert result == [MovieReader.MovieData(id="mov-1", title="Movie A")]
    gateway.find_by_ids.assert_awaited_once_with(["mov-1", "gone"])


@pytest.mark.asyncio
async def test_search_maps_page_rows_and_keeps_total() -> None:
    """A gateway page becomes a page of display data with the same total."""
    gateway = create_autospec(MovieReadGateway, instance=True)
    gateway.search.return_value = GatewayPage(
        rows=[_minimal_row("mov-1", "Movie A")], total=9
    )

    result = await PostgresMovieReader(gateway=gateway).search(
        title_filter="movie", limit=1, offset=3
    )

    assert result == Page(
        items=[MovieReader.MovieData(id="mov-1", title="Movie A")], total=9
    )
    gateway.search.assert_awaited_once_with(title_filter="movie", limit=1, offset=3)


def _minimal_row(movie_id: str, title: str) -> dict:
    """Return a display row with only an ID and a title set."""
    return {
        "id": movie_id,
        "title": title,
        "release_year": None,
        "directors": None,
        "cast_members": None,
        "duration_minutes": None,
        "description": None,
        "poster_url": None,
        "trailer_url": None,
        "genres": None,
        "original_title": None,
        "rating": None,
        "origin_countries": None,
        "tmdb_rating": None,
        "tmdb_vote_count": None,
    }
