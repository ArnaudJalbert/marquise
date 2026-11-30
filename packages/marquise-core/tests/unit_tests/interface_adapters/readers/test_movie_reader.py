"""Unit tests for the movie display adapter."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.readers import MovieReader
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
