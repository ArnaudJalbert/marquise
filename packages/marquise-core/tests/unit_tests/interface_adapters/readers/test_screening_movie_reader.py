"""Unit coverage for the movie-card read adapter without external I/O."""

from datetime import UTC, date, datetime
from unittest.mock import create_autospec

import pytest

from marquise.application.readers.screening_movie_reader import ScreeningMovieReader
from marquise.interface_adapters.gateways.base import GatewayPage
from marquise.interface_adapters.gateways.screening_movie_reader import (
    ScreeningMovieReadGateway,
)
from marquise.interface_adapters.readers.screening_movie_reader import (
    PostgresScreeningMovieReader,
)


@pytest.mark.asyncio
async def test_movie_projection_maps_metadata_previews_and_empty_pages() -> None:
    """The injected gateway supplies all data, including missing optional fields."""
    gateway = create_autospec(ScreeningMovieReadGateway, instance=True)
    gateway.search.return_value = GatewayPage(
        rows=[
            {
                "id": "m1",
                "title": "Movie",
                "release_year": None,
                "directors": None,
                "description": None,
                "poster_url": None,
                "duration_minutes": None,
                "tmdb_rating": 8.1,
                "tmdb_vote_count": 1234,
                "screenings": [
                    {
                        "id": "s1",
                        "movie_id": "m1",
                        "movie_title": "Movie",
                        "cinema_id": "c1",
                        "cinema_name": "Cinema",
                        "showtime": datetime(2026, 11, 1, 5, 30),
                        "language": "VO",
                    }
                ],
            }
        ],
        total=25,
    )
    now = datetime(2026, 11, 1, 4, tzinfo=UTC)
    reader = PostgresScreeningMovieReader(gateway)
    request = ScreeningMovieReader.SearchRequest(now, now, now, 2, 24)
    result = await reader.search(request)
    gateway.search.assert_awaited_once_with(request)
    assert result.total == 25
    movie = result.items[0]
    assert movie.directors is None and movie.poster_url is None
    assert movie.tmdb_rating == 8.1 and movie.tmdb_vote_count == 1234
    assert movie.screenings[0].showtime == datetime(2026, 11, 1, 5, 30, tzinfo=UTC)
    assert movie.screenings[0].language == "VO"
    assert movie.screenings[0].ticket_url is None
    gateway.search.return_value = GatewayPage(rows=[], total=25)
    result = await reader.search(
        ScreeningMovieReader.SearchRequest(now, now, now, 3, 24)
    )
    assert result.total == 25 and result.items == []


@pytest.mark.asyncio
async def test_day_counts_map_gateway_rows() -> None:
    """Each plain day row becomes a typed daily total, in gateway order."""
    gateway = create_autospec(ScreeningMovieReadGateway, instance=True)
    gateway.count_days.return_value = [
        {"day": date(2026, 11, 3), "screenings": 33},
        {"day": date(2026, 11, 4), "screenings": 1},
    ]
    now = datetime(2026, 11, 3, 5, tzinfo=UTC)
    request = ScreeningMovieReader.DayCountRequest(now, now, now)

    counts = await PostgresScreeningMovieReader(gateway).count_days(request)

    gateway.count_days.assert_awaited_once_with(request)
    assert counts == [
        ScreeningMovieReader.DayCount(date(2026, 11, 3), 33),
        ScreeningMovieReader.DayCount(date(2026, 11, 4), 1),
    ]


@pytest.mark.asyncio
async def test_cinema_movies_split_comma_separated_metadata() -> None:
    """A cinema's movie rows map to read models, splitting list columns."""
    gateway = create_autospec(ScreeningMovieReadGateway, instance=True)
    gateway.find_by_cinema.return_value = GatewayPage(
        rows=[
            {
                "id": "m1",
                "title": "Movie",
                "release_year": 2026,
                "directors": "Director One,Director Two",
                "cast_members": "Actor One",
                "duration_minutes": 120,
                "description": "Plot.",
                "poster_url": "https://posters.example/m1.jpg",
                "trailer_url": None,
                "genres": "Drama,Comedy",
                "original_title": "Film",
                "rating": "G",
                "origin_countries": None,
            }
        ],
        total=3,
    )
    request = ScreeningMovieReader.CinemaMoviesRequest(
        "c1",
        datetime(2026, 11, 1, tzinfo=UTC),
        datetime(2026, 11, 2, tzinfo=UTC),
        1,
        24,
    )

    result = await PostgresScreeningMovieReader(gateway).find_by_cinema(request)

    gateway.find_by_cinema.assert_awaited_once_with(request)
    assert result.total == 3
    assert result.items == [
        ScreeningMovieReader.CinemaMovieData(
            id="m1",
            title="Movie",
            release_year=2026,
            directors=("Director One", "Director Two"),
            cast=("Actor One",),
            duration_minutes=120,
            description="Plot.",
            poster_url="https://posters.example/m1.jpg",
            trailer_url=None,
            genres=("Drama", "Comedy"),
            original_title="Film",
            rating="G",
            origin_countries=None,
        )
    ]
