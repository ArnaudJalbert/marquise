"""Tests for ListMoviesQuery."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions import TooManyMovieIdsError
from marquise.application.page import Page
from marquise.application.queries.list_movies import ListMoviesQuery
from marquise.application.readers import MovieReader


@pytest.fixture
def movie_reader() -> MovieReader:
    """Provide a reader whose search and bulk lookup find nothing."""
    movie_reader = create_autospec(MovieReader, instance=True)
    movie_reader.search.return_value = Page(items=[], total=0)
    movie_reader.find_by_ids.return_value = []
    return movie_reader


@pytest.fixture
def query(movie_reader: MovieReader) -> ListMoviesQuery:
    """Provide the query over the mocked reader."""
    return ListMoviesQuery(movie_reader=movie_reader)


@pytest.mark.asyncio
async def test_list_movies_maps_every_field(
    query: ListMoviesQuery, movie_reader: MovieReader
) -> None:
    """Each reader movie becomes output movie data with every field kept."""
    movie_reader.search.return_value = Page(
        items=[
            MovieReader.MovieData(
                id="mov-1",
                title="The Odyssey",
                release_year=2026,
                directors=("Jane Director",),
                cast=("Actor One",),
                duration_minutes=120,
                description="A long trip home.",
                poster_url="https://example.com/poster.jpg",
                trailer_url="https://example.com/trailer.mp4",
                genres=("Drama",),
                original_title="L'Odyssée",
                rating="PG",
                origin_countries=("Canada",),
                tmdb_rating=8.1,
                tmdb_vote_count=1234,
            ),
            MovieReader.MovieData(id="mov-2", title="Minimal"),
        ],
        total=7,
    )

    output = await query.execute(query.InputData(page=1, size=2))

    assert output == query.OutputData(
        movies=[
            query.MovieData(
                id="mov-1",
                title="The Odyssey",
                release_year=2026,
                directors=("Jane Director",),
                cast=("Actor One",),
                duration_minutes=120,
                description="A long trip home.",
                poster_url="https://example.com/poster.jpg",
                trailer_url="https://example.com/trailer.mp4",
                genres=("Drama",),
                original_title="L'Odyssée",
                rating="PG",
                origin_countries=("Canada",),
                tmdb_rating=8.1,
                tmdb_vote_count=1234,
            ),
            query.MovieData(id="mov-2", title="Minimal"),
        ],
        total=7,
    )


@pytest.mark.asyncio
async def test_list_movies_searches_with_title_and_page_offset(
    query: ListMoviesQuery, movie_reader: MovieReader
) -> None:
    """Page 3 of size 5 searches the title filter from offset 10."""
    await query.execute(query.InputData(title="Odyssey", page=3, size=5))

    movie_reader.search.assert_awaited_once_with(
        title_filter="Odyssey", limit=5, offset=10
    )
    movie_reader.find_by_ids.assert_not_awaited()


@pytest.mark.asyncio
async def test_list_movies_by_ids_returns_found_movies(
    query: ListMoviesQuery, movie_reader: MovieReader
) -> None:
    """A bulk lookup returns the found movies, and total counts only those."""
    movie_reader.find_by_ids.return_value = [
        MovieReader.MovieData(id="mov-1", title="Movie A"),
    ]

    output = await query.execute(
        query.InputData(ids=("mov-1", "missing"), size=2, page=1)
    )

    assert output == query.OutputData(
        movies=[query.MovieData(id="mov-1", title="Movie A")], total=1
    )
    movie_reader.find_by_ids.assert_awaited_once_with(["mov-1", "missing"])
    movie_reader.search.assert_not_awaited()


@pytest.mark.asyncio
async def test_list_movies_by_ids_and_title_keeps_case_insensitive_matches(
    query: ListMoviesQuery, movie_reader: MovieReader
) -> None:
    """Combining ids with a title keeps only movies whose title contains it."""
    movie_reader.find_by_ids.return_value = [
        MovieReader.MovieData(id="mov-1", title="The Odyssey"),
        MovieReader.MovieData(id="mov-2", title="Landmark"),
    ]

    output = await query.execute(
        query.InputData(ids=("mov-1", "mov-2"), title="odyssey", size=2, page=1)
    )

    assert output == query.OutputData(
        movies=[query.MovieData(id="mov-1", title="The Odyssey")], total=1
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("fields", "error"),
    [
        ({"page": 0, "size": 10}, ValueError),
        ({"page": 1, "size": 0}, ValueError),
        ({"page": 1, "size": 10, "title": "   "}, ValueError),
        ({"page": 1, "size": 10, "ids": ()}, ValueError),
        ({"page": 1, "size": 1, "ids": ("mov-1", "mov-2")}, ValueError),
        ({"page": 2, "size": 1, "ids": ("mov-1",)}, ValueError),
        ({"page": 1, "size": 2, "ids": ("mov-1", "")}, ValueError),
        ({"page": 1, "size": 1, "ids": ("   ",)}, ValueError),
        (
            {"page": 1, "size": 101, "ids": tuple(f"mov-{i}" for i in range(101))},
            TooManyMovieIdsError,
        ),
    ],
)
async def test_list_movies_rejects_invalid_input_before_reading(
    query: ListMoviesQuery,
    movie_reader: MovieReader,
    fields: dict,
    error: type[Exception],
) -> None:
    """Invalid paging, a blank title or id, or a bad id set fails before any read."""
    with pytest.raises(error):
        await query.execute(query.InputData(**fields))

    movie_reader.search.assert_not_awaited()
    movie_reader.find_by_ids.assert_not_awaited()
