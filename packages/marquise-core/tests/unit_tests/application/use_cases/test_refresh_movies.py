"""Refresh reports and logs provider outages."""

import logging
from datetime import UTC, datetime
from unittest.mock import Mock, create_autospec

import pytest

from marquise.application.exceptions import MetadataUnavailableError
from marquise.application.repositories.metadata_repository import MetadataRepository
from marquise.application.repositories.movie_metadata_repository import (
    MovieMetadataRepository,
)
from marquise.application.use_cases.refresh_movies import RefreshMoviesUseCase


@pytest.fixture
def provider() -> Mock:
    """A metadata outage returned as a failed batch."""
    provider = create_autospec(MetadataRepository, instance=True)
    provider.movie_details.return_value = MetadataRepository.MetadataBatch(
        (), complete=False, failure=MetadataUnavailableError("provider down")
    )
    return provider


@pytest.fixture
def movies() -> Mock:
    """A confirmed Movie behind an autospecced repository port."""
    movies = create_autospec(MovieMetadataRepository, instance=True)
    movies.get.return_value = MovieMetadataRepository.Snapshot(
        "one", "1", MovieMetadataRepository.Values(title="Film"), "7"
    )
    return movies


@pytest.fixture
def use_case(movies: Mock, provider: Mock) -> RefreshMoviesUseCase:
    """Refresh through autospecced repository ports."""
    return RefreshMoviesUseCase(
        movies, provider, lambda: datetime(2026, 10, 31, tzinfo=UTC)
    )


@pytest.mark.asyncio
async def test_blank_movie_id_is_rejected_before_any_read(
    use_case: RefreshMoviesUseCase, movies: Mock
) -> None:
    """A blank movie ID is invalid input, not a request to refresh every movie."""
    with pytest.raises(ValueError, match="blank"):
        await use_case.execute(use_case.InputData(" "))
    movies.get.assert_not_awaited()
    movies.list_tmdb_movies.assert_not_awaited()


@pytest.mark.asyncio
async def test_failed_batch_is_reported_and_logged(
    use_case: RefreshMoviesUseCase, provider: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    """A failed metadata batch leaves a visible warning and not-enriched result."""
    with caplog.at_level(logging.WARNING):
        output = await use_case.execute(use_case.InputData("one"))
    assert output.results == (
        RefreshMoviesUseCase.MovieResult(
            "one", "not_enriched", provider.movie_details.return_value.failure
        ),
    )
    assert "Movie one not enriched: MetadataUnavailableError" in caplog.messages
