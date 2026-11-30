"""Tests for GetMovieQuery."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions import MovieNotFoundError
from marquise.application.queries.get_movie import GetMovieQuery
from marquise.application.readers import MovieReader


@pytest.fixture
def movie_reader() -> MovieReader:
    """Provide a reader that finds one movie."""
    movie_reader = create_autospec(MovieReader, instance=True)
    movie_reader.find_by_id.return_value = MovieReader.MovieData(
        id="mov-1",
        title="The Odyssey",
        release_year=2026,
        directors=("Jane Director",),
        genres=("Drama",),
        tmdb_rating=8.1,
        tmdb_vote_count=1234,
    )
    return movie_reader


@pytest.fixture
def query(movie_reader: MovieReader) -> GetMovieQuery:
    """Provide the query over the mocked reader."""
    return GetMovieQuery(movie_reader=movie_reader)


@pytest.mark.asyncio
async def test_get_movie_returns_movie(
    query: GetMovieQuery, movie_reader: MovieReader
) -> None:
    """The query maps the reader's movie to its output data."""
    result = await query.execute(query.InputData(movie_id="mov-1"))

    assert result == GetMovieQuery.OutputData(
        id="mov-1",
        title="The Odyssey",
        release_year=2026,
        directors=("Jane Director",),
        genres=("Drama",),
        tmdb_rating=8.1,
        tmdb_vote_count=1234,
    )
    movie_reader.find_by_id.assert_awaited_once_with("mov-1")


@pytest.mark.asyncio
async def test_get_movie_raises_when_missing(
    query: GetMovieQuery, movie_reader: MovieReader
) -> None:
    """The query raises MovieNotFoundError when the reader finds nothing."""
    movie_reader.find_by_id.return_value = None

    with pytest.raises(MovieNotFoundError):
        await query.execute(query.InputData(movie_id="missing"))


def test_get_movie_input_rejects_empty_id() -> None:
    """Empty movie_id is rejected at input validation."""
    with pytest.raises(ValueError, match="movie_id must not be empty"):
        GetMovieQuery.InputData(movie_id="  ")
