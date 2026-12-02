"""Tests for PostgresMovieRepository."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.domain.entities import Movie
from marquise.domain.value_objects import MovieId
from marquise.interface_adapters.gateways.movie import MovieGateway
from marquise.interface_adapters.repositories.movie_repository import (
    PostgresMovieRepository,
)


@pytest.fixture
def sample_movie() -> Movie:
    """Provide a sample Movie for tests."""
    return Movie(
        id=MovieId(value="mov-123"),
        title="Inception",
        release_year=2010,
        directors=("Christopher Nolan",),
        cast=("Leonardo DiCaprio", "Joseph Gordon-Levitt"),
        duration_minutes=148,
        description="A thief who steals corporate secrets...",
        poster_url="https://example.com/poster.jpg",
        trailer_url="https://example.com/trailer",
        genres=("Sci-Fi", "Action"),
        original_title="Inception",
        rating="PG-13",
        origin_countries=("United States", "United Kingdom"),
        tmdb_rating=8.1,
        tmdb_vote_count=1234,
    )


@pytest.fixture
def gateway_dict() -> dict:
    """Provide a sample gateway return dict."""
    return {
        "id": "mov-123",
        "title": "Inception",
        "release_year": 2010,
        "directors": "Christopher Nolan",
        "cast_members": "Leonardo DiCaprio,Joseph Gordon-Levitt",
        "duration_minutes": 148,
        "description": "A thief who steals corporate secrets...",
        "poster_url": "https://example.com/poster.jpg",
        "trailer_url": "https://example.com/trailer",
        "genres": "Sci-Fi,Action",
        "original_title": "Inception",
        "rating": "PG-13",
        "origin_countries": "United States,United Kingdom",
        "tmdb_rating": 8.1,
        "tmdb_vote_count": 1234,
    }


@pytest.mark.asyncio
async def test_create_or_reuse(sample_movie: Movie) -> None:
    """create_or_reuse sends the movie without updating a match, then maps it."""
    mock_gateway = create_autospec(MovieGateway, instance=True)
    mock_gateway.save.return_value = {
        "id": "mov-123",
        "title": "Inception",
        "release_year": 2010,
        "directors": "Christopher Nolan",
        "cast_members": "Leonardo DiCaprio,Joseph Gordon-Levitt",
        "duration_minutes": 148,
        "description": "A thief who steals corporate secrets...",
        "poster_url": "https://example.com/poster.jpg",
        "trailer_url": "https://example.com/trailer",
        "genres": "Sci-Fi,Action",
        "original_title": "Inception",
        "rating": "PG-13",
        "origin_countries": "United States,United Kingdom",
        "tmdb_rating": 8.1,
        "tmdb_vote_count": 1234,
    }

    repo = PostgresMovieRepository(gateway=mock_gateway)
    result = await repo.create_or_reuse(sample_movie)

    assert result.id == MovieId(value="mov-123")
    assert result.title == "Inception"
    assert result.directors == ("Christopher Nolan",)
    assert result.cast == ("Leonardo DiCaprio", "Joseph Gordon-Levitt")
    assert result.duration_minutes == 148
    assert result.poster_url == "https://example.com/poster.jpg"
    assert result.genres == ("Sci-Fi", "Action")
    assert result.tmdb_rating == 8.1 and result.tmdb_vote_count == 1234
    mock_gateway.save.assert_awaited_once_with(
        movie_id="mov-123",
        title="Inception",
        release_year=2010,
        directors="Christopher Nolan",
        cast="Leonardo DiCaprio,Joseph Gordon-Levitt",
        duration_minutes=148,
        description="A thief who steals corporate secrets...",
        poster_url="https://example.com/poster.jpg",
        trailer_url="https://example.com/trailer",
        genres="Sci-Fi,Action",
        original_title="Inception",
        rating="PG-13",
        origin_countries="United States,United Kingdom",
        tmdb_id=None,
        tmdb_rating=8.1,
        tmdb_vote_count=1234,
        update_existing=False,
    )


@pytest.mark.asyncio
async def test_find_by_tmdb_id(gateway_dict: dict) -> None:
    """A saved TMDB id resolves through the repository to the Movie entity."""
    gateway = create_autospec(MovieGateway, instance=True)
    gateway.find_by_tmdb_id.return_value = {**gateway_dict, "tmdb_id": "42"}
    repo = PostgresMovieRepository(gateway)

    movie = await repo.find_by_tmdb_id("42")

    assert movie is not None and movie.tmdb_id == "42"
    assert movie.id == MovieId(value="mov-123")
    gateway.find_by_tmdb_id.assert_awaited_once_with("42")


@pytest.mark.asyncio
async def test_find_by_tmdb_id_missing() -> None:
    """An unknown TMDB id returns no Movie."""
    gateway = create_autospec(MovieGateway, instance=True)
    gateway.find_by_tmdb_id.return_value = None
    assert await PostgresMovieRepository(gateway).find_by_tmdb_id("999") is None


@pytest.mark.asyncio
async def test_create_or_reuse_handles_minimal_movie() -> None:
    """create_or_reuse maps a movie with no optional fields."""
    movie = Movie(
        id=MovieId(value="mov-min"),
        title="Minimal",
        directors=("Unknown",),
        cast=None,
    )
    mock_gateway = create_autospec(MovieGateway, instance=True)
    mock_gateway.save.return_value = {
        "id": "mov-min",
        "title": "Minimal",
        "release_year": None,
        "directors": "",
        "cast_members": None,
        "duration_minutes": None,
        "description": None,
        "poster_url": None,
        "trailer_url": None,
        "genres": None,
        "original_title": None,
        "rating": None,
        "origin_countries": None,
    }

    repo = PostgresMovieRepository(gateway=mock_gateway)
    result = await repo.create_or_reuse(movie)

    assert result.title == "Minimal"
    assert result.directors is None
    assert result.cast is None
    assert result.duration_minutes is None
    assert result.description is None

    mock_gateway.save.assert_awaited_once_with(
        movie_id="mov-min",
        title="Minimal",
        release_year=None,
        directors="Unknown",
        cast=None,
        duration_minutes=None,
        description=None,
        poster_url=None,
        trailer_url=None,
        genres=None,
        original_title=None,
        rating=None,
        origin_countries=None,
        tmdb_id=None,
        tmdb_rating=None,
        tmdb_vote_count=None,
        update_existing=False,
    )


@pytest.mark.asyncio
async def test_create_or_reuse_handles_none_fields() -> None:
    """create_or_reuse maps a movie with None directors and cast."""
    movie = Movie(
        id=MovieId(value="mov-none"),
        title="No Info",
        directors=None,
        cast=None,
    )
    mock_gateway = create_autospec(MovieGateway, instance=True)
    mock_gateway.save.return_value = {
        "id": "mov-none",
        "title": "No Info",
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
    }

    repo = PostgresMovieRepository(gateway=mock_gateway)
    result = await repo.create_or_reuse(movie)

    assert result.title == "No Info"
    assert result.release_year is None
    assert result.directors is None
    assert result.cast is None
    assert result.duration_minutes is None

    mock_gateway.save.assert_awaited_once_with(
        movie_id="mov-none",
        title="No Info",
        release_year=None,
        directors=None,
        cast=None,
        duration_minutes=None,
        description=None,
        poster_url=None,
        trailer_url=None,
        genres=None,
        original_title=None,
        rating=None,
        origin_countries=None,
        tmdb_id=None,
        tmdb_rating=None,
        tmdb_vote_count=None,
        update_existing=False,
    )


@pytest.mark.asyncio
async def test_exists_by_id() -> None:
    """Verify exists_by_id returns True when the gateway returns True."""
    mock_gateway = create_autospec(MovieGateway, instance=True)
    mock_gateway.exists_by_id.return_value = True

    repo = PostgresMovieRepository(gateway=mock_gateway)
    result = await repo.exists_by_id(MovieId(value="mov-123"))

    assert result is True
    mock_gateway.exists_by_id.assert_awaited_once_with(movie_id="mov-123")


@pytest.mark.asyncio
async def test_exists_by_id_missing() -> None:
    """Verify exists_by_id returns False when the gateway returns False."""
    mock_gateway = create_autospec(MovieGateway, instance=True)
    mock_gateway.exists_by_id.return_value = False

    repo = PostgresMovieRepository(gateway=mock_gateway)
    result = await repo.exists_by_id(MovieId(value="mov-999"))

    assert result is False
