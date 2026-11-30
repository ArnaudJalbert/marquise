"""Tests for GetCinemaMoviesQuery."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions import CinemaNotFoundError
from marquise.application.page import Page
from marquise.application.queries.get_cinema_movies import GetCinemaMoviesQuery
from marquise.application.readers import CinemaReader
from marquise.application.readers.screening_movie_reader import ScreeningMovieReader

_START = datetime(2026, 6, 27, tzinfo=UTC)
_END = datetime(2026, 6, 28, tzinfo=UTC)


@pytest.fixture
def cinema_reader() -> CinemaReader:
    """A cinema reader that finds Cinema One."""
    cinema_reader = create_autospec(CinemaReader, instance=True)
    cinema_reader.find_by_id.return_value = CinemaReader.CinemaData(
        id="cin-1", name="Cinema One"
    )
    return cinema_reader


@pytest.fixture
def screening_movie_reader() -> ScreeningMovieReader:
    """A screening movie reader that returns an empty page."""
    screening_movie_reader = create_autospec(ScreeningMovieReader, instance=True)
    screening_movie_reader.find_by_cinema.return_value = Page(items=[], total=0)
    return screening_movie_reader


@pytest.fixture
def query(
    cinema_reader: CinemaReader, screening_movie_reader: ScreeningMovieReader
) -> GetCinemaMoviesQuery:
    """The query under test, wired to the mocked readers."""
    return GetCinemaMoviesQuery(
        cinema_reader=cinema_reader, screening_movie_reader=screening_movie_reader
    )


def _input(
    query: GetCinemaMoviesQuery,
    *,
    cinema_id: str = "cin-1",
    start_date: datetime = _START,
    end_date: datetime = _END,
    page: int = 1,
    size: int = 10,
) -> GetCinemaMoviesQuery.InputData:
    return query.InputData(
        cinema_id=cinema_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        size=size,
    )


@pytest.mark.asyncio
async def test_returns_cinema_and_distinct_movies(
    query: GetCinemaMoviesQuery, screening_movie_reader: ScreeningMovieReader
) -> None:
    """The query returns the cinema with every field of its distinct movies."""
    movie = ScreeningMovieReader.CinemaMovieData(
        id="mov-1",
        title="The Odyssey",
        release_year=2026,
        directors=("Christopher Nolan",),
        cast=("Matt Damon",),
        duration_minutes=150,
        description="A long way home.",
        poster_url="https://posters.example/odyssey.jpg",
        trailer_url="https://trailers.example/odyssey",
        genres=("Adventure",),
        original_title="The Odyssey",
        rating="PG-13",
        origin_countries=("United States",),
    )
    screening_movie_reader.find_by_cinema.return_value = Page(items=[movie], total=1)

    result = await query.execute(_input(query))

    assert result.cinema_id == "cin-1"
    assert result.cinema_name == "Cinema One"
    assert result.movies == [
        query.MovieData(
            id="mov-1",
            title="The Odyssey",
            release_year=2026,
            directors=("Christopher Nolan",),
            cast=("Matt Damon",),
            duration_minutes=150,
            description="A long way home.",
            poster_url="https://posters.example/odyssey.jpg",
            trailer_url="https://trailers.example/odyssey",
            genres=("Adventure",),
            original_title="The Odyssey",
            rating="PG-13",
            origin_countries=("United States",),
        )
    ]
    assert result.total == 1


@pytest.mark.asyncio
async def test_passes_cinema_range_and_page_to_reader(
    query: GetCinemaMoviesQuery,
    cinema_reader: CinemaReader,
    screening_movie_reader: ScreeningMovieReader,
) -> None:
    """The cinema, date range, page and size reach the movie reader unchanged."""
    screening_movie_reader.find_by_cinema.return_value = Page(items=[], total=50)

    result = await query.execute(_input(query, page=2, size=5))

    cinema_reader.find_by_id.assert_awaited_once_with("cin-1")
    screening_movie_reader.find_by_cinema.assert_awaited_once_with(
        ScreeningMovieReader.CinemaMoviesRequest(
            cinema_id="cin-1", start=_START, end=_END, page=2, size=5
        )
    )
    assert result.total == 50


@pytest.mark.asyncio
async def test_raises_when_cinema_missing(
    query: GetCinemaMoviesQuery,
    cinema_reader: CinemaReader,
    screening_movie_reader: ScreeningMovieReader,
) -> None:
    """A missing cinema raises CinemaNotFoundError before reading movies."""
    cinema_reader.find_by_id.return_value = None

    with pytest.raises(CinemaNotFoundError):
        await query.execute(_input(query))

    screening_movie_reader.find_by_cinema.assert_not_awaited()


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"cinema_id": " "}, "cinema_id must not be empty"),
        ({"page": 0}, "page must be at least 1"),
        ({"size": 0}, "size must be positive"),
        (
            {"start_date": _END, "end_date": _START},
            "start_date must not be after end_date",
        ),
        ({"start_date": datetime(2026, 6, 27)}, "start_date must be timezone-aware"),
        ({"end_date": datetime(2026, 6, 28)}, "end_date must be timezone-aware"),
    ],
)
@pytest.mark.asyncio
async def test_rejects_invalid_input_before_reading(
    query: GetCinemaMoviesQuery,
    cinema_reader: CinemaReader,
    screening_movie_reader: ScreeningMovieReader,
    overrides: dict,
    message: str,
) -> None:
    """Invalid input raises before either reader is called."""
    with pytest.raises(ValueError, match=message):
        await query.execute(_input(query, **overrides))

    cinema_reader.find_by_id.assert_not_awaited()
    screening_movie_reader.find_by_cinema.assert_not_awaited()
