"""Batch enrichment skips expected misses and propagates other failures."""

import logging
from datetime import UTC, datetime
from unittest.mock import Mock, create_autospec

import pytest

from marquise.application.exceptions import (
    MetadataFailure,
    MetadataInvalidDataError,
    MetadataNotFoundError,
    MetadataRateLimitedError,
    MetadataUnavailableError,
    MovieWorkflowConflictError,
)
from marquise.application.repositories.metadata_repository import MetadataRepository
from marquise.application.repositories.movie_metadata_repository import (
    MovieMetadataRepository,
)
from marquise.application.use_cases.enrich_movies import EnrichMoviesCommand

MovieInput = EnrichMoviesCommand.MovieInput


def _snapshot(
    movie_id: str, tmdb_id: str | None = None
) -> MovieMetadataRepository.Snapshot:
    return MovieMetadataRepository.Snapshot(
        movie_id, "1", MovieMetadataRepository.Values(title="Film"), tmdb_id
    )


@pytest.fixture
def movie_repository() -> Mock:
    """Stored movies with no TMDB identity of their own."""
    movie_repository = create_autospec(MovieMetadataRepository, instance=True)
    movie_repository.get.side_effect = _snapshot
    return movie_repository


@pytest.fixture
def provider() -> Mock:
    """A provider that returns one complete detail per identity."""
    provider = create_autospec(MetadataRepository, instance=True)
    provider.movie_details.side_effect = lambda identity: (
        MetadataRepository.MetadataBatch(
            (MetadataRepository.MetadataMovie(identity, ()),)
        )
    )
    return provider


@pytest.fixture
def command(movie_repository: Mock, provider: Mock) -> EnrichMoviesCommand:
    """The command under test, with a fixed clock."""
    return EnrichMoviesCommand(
        movie_repository, provider, lambda: datetime(2026, 10, 31, tzinfo=UTC)
    )


@pytest.mark.asyncio
async def test_enriches_with_the_identity_from_matching(
    command: EnrichMoviesCommand, provider: Mock
) -> None:
    """A confirmed identity is used, and the movie is reported as enriched."""
    output = await command.execute(command.InputData((MovieInput("one", "7"),)))

    assert output == command.OutputData(enriched_ids=("one",))
    provider.movie_details.assert_awaited_once_with(
        MetadataRepository.ProviderIdentity("tmdb", "7")
    )


@pytest.mark.asyncio
async def test_falls_back_to_the_stored_identity(
    command: EnrichMoviesCommand, movie_repository: Mock, provider: Mock
) -> None:
    """A title-matched row enriches from the TMDB ID it already has."""
    movie_repository.get.side_effect = lambda movie_id: _snapshot(movie_id, "9")

    await command.execute(command.InputData((MovieInput("one"),)))

    provider.movie_details.assert_awaited_once_with(
        MetadataRepository.ProviderIdentity("tmdb", "9")
    )


@pytest.mark.asyncio
async def test_movie_with_no_known_identity_is_left_out(
    command: EnrichMoviesCommand, provider: Mock
) -> None:
    """No identity anywhere is an accepted outcome, left out of the output."""
    output = await command.execute(command.InputData((MovieInput("one"),)))

    assert output == command.OutputData(enriched_ids=())
    provider.movie_details.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure_type",
    [MetadataInvalidDataError, MetadataNotFoundError],
)
async def test_expected_miss_skips_only_that_movie_and_continues(
    command: EnrichMoviesCommand,
    provider: Mock,
    failure_type: type[MetadataFailure],
) -> None:
    """A missing or invalid detail skips one Movie while the next enriches."""
    failure = failure_type("nope")
    miss = MetadataRepository.MetadataBatch((), complete=False, failure=failure)
    success = MetadataRepository.MetadataBatch(
        (
            MetadataRepository.MetadataMovie(
                MetadataRepository.ProviderIdentity("tmdb", "8"), ()
            ),
        )
    )
    provider.movie_details.side_effect = [miss, success]

    output = await command.execute(
        command.InputData((MovieInput("one", "7"), MovieInput("two", "8")))
    )

    assert output == command.OutputData(enriched_ids=("two",))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure_type", [MetadataUnavailableError, MetadataRateLimitedError]
)
async def test_metadata_outage_stops_enrichment(
    command: EnrichMoviesCommand,
    provider: Mock,
    failure_type: type[MetadataFailure],
) -> None:
    """An outage propagates unchanged and stops before the next Movie."""
    failure = failure_type("provider down")
    batch = MetadataRepository.MetadataBatch((), complete=False, failure=failure)
    provider.movie_details.side_effect = [batch]
    with pytest.raises(failure_type) as raised:
        await command.execute(
            command.InputData((MovieInput("one", "7"), MovieInput("two", "8")))
        )
    assert raised.value is failure
    provider.movie_details.assert_awaited_once()


@pytest.mark.asyncio
async def test_partial_batch_outage_stops_before_writing(
    command: EnrichMoviesCommand, movie_repository: Mock, provider: Mock
) -> None:
    """An outage with usable partial detail propagates without persisting it."""
    failure = MetadataUnavailableError("Partial")
    provider.movie_details.side_effect = None
    provider.movie_details.return_value = MetadataRepository.MetadataBatch(
        (
            MetadataRepository.MetadataMovie(
                MetadataRepository.ProviderIdentity("tmdb", "7"), ()
            ),
        ),
        complete=False,
        failure=failure,
    )
    with pytest.raises(MetadataUnavailableError) as raised:
        await command.execute(command.InputData((MovieInput("one", "7"),)))
    assert raised.value is failure
    movie_repository.update_metadata.assert_not_awaited()


@pytest.mark.asyncio
async def test_unexpected_provider_error_propagates(
    command: EnrichMoviesCommand, provider: Mock
) -> None:
    """An unexpected provider bug fails the run instead of becoming a miss."""
    provider.movie_details.side_effect = RuntimeError("provider bug")
    with pytest.raises(RuntimeError, match="provider bug"):
        await command.execute(command.InputData((MovieInput("one", "7"),)))


@pytest.mark.asyncio
async def test_mismatched_detail_identity_leaves_the_movie_not_enriched(
    command: EnrichMoviesCommand, provider: Mock
) -> None:
    """TMDB answering with a different record is bad data, not a bug."""
    provider.movie_details.side_effect = lambda identity: (
        MetadataRepository.MetadataBatch(
            (
                MetadataRepository.MetadataMovie(
                    MetadataRepository.ProviderIdentity("tmdb", "other"), ()
                ),
            )
        )
    )

    output = await command.execute(command.InputData((MovieInput("one", "7"),)))

    assert output == command.OutputData(enriched_ids=())


@pytest.mark.asyncio
async def test_identity_conflict_propagates(
    command: EnrichMoviesCommand, movie_repository: Mock
) -> None:
    """A conflicting stored identity fails the run."""
    movie_repository.get.side_effect = lambda movie_id: _snapshot(movie_id, "9")

    with pytest.raises(MovieWorkflowConflictError):
        await command.execute(command.InputData((MovieInput("one", "7"),)))


@pytest.mark.asyncio
async def test_unresolved_write_conflict_propagates(
    command: EnrichMoviesCommand, movie_repository: Mock
) -> None:
    """A write conflict that cannot be disambiguated fails the run."""
    movie_repository.update_metadata.side_effect = MovieWorkflowConflictError("taken")

    with pytest.raises(MovieWorkflowConflictError, match="taken"):
        await command.execute(
            command.InputData((MovieInput("one", "7"), MovieInput("two", "8")))
        )


@pytest.mark.asyncio
async def test_naive_clock_propagates(movie_repository: Mock, provider: Mock) -> None:
    """A bug in the injected clock fails the run before writing."""
    command = EnrichMoviesCommand(
        movie_repository, provider, lambda: datetime(2026, 10, 31)
    )

    with pytest.raises(ValueError, match="timezone-aware"):
        await command.execute(command.InputData((MovieInput("one", "7"),)))
    movie_repository.update_metadata.assert_not_awaited()


@pytest.mark.asyncio
async def test_title_conflict_stores_year_and_warns(
    command: EnrichMoviesCommand,
    movie_repository: Mock,
    provider: Mock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A remake keeps its year suffix and names the Movie and conflicting title."""
    provider.movie_details.side_effect = None
    provider.movie_details.return_value = MetadataRepository.MetadataBatch(
        (
            MetadataRepository.MetadataMovie(
                MetadataRepository.ProviderIdentity("tmdb", "7"),
                (MetadataRepository.TitleFact("Dune", "canonical", "en-US"),),
                release_year=2021,
            ),
        )
    )
    movie_repository.update_metadata.side_effect = [
        MovieWorkflowConflictError("title taken"),
        None,
    ]
    with caplog.at_level(logging.WARNING):
        output = await command.execute(command.InputData((MovieInput("one", "7"),)))
    assert output == command.OutputData(enriched_ids=("one",))
    assert (
        movie_repository.update_metadata.await_args_list[-1].args[1].title
        == "Dune (2021)"
    )
    assert any(
        record.levelno == logging.WARNING
        and "one" in record.message
        and "Dune" in record.message
        for record in caplog.records
    )


def _untitled_year_conflict(provider: Mock, movie_repository: Mock) -> None:
    """Dune arrives without a year and its first write hits a title conflict."""
    provider.movie_details.side_effect = None
    provider.movie_details.return_value = MetadataRepository.MetadataBatch(
        (
            MetadataRepository.MetadataMovie(
                MetadataRepository.ProviderIdentity("tmdb", "7"),
                (MetadataRepository.TitleFact("Dune", "canonical", "en-US"),),
            ),
        )
    )
    movie_repository.update_metadata.side_effect = [
        MovieWorkflowConflictError("title taken"),
        None,
    ]


@pytest.mark.asyncio
async def test_title_conflict_without_any_year_propagates(
    command: EnrichMoviesCommand, movie_repository: Mock, provider: Mock
) -> None:
    """With no year from the provider or the Movie, the conflict is not retried."""
    _untitled_year_conflict(provider, movie_repository)

    with pytest.raises(MovieWorkflowConflictError, match="title taken"):
        await command.execute(command.InputData((MovieInput("one", "7"),)))
    movie_repository.update_metadata.assert_awaited_once()


@pytest.mark.asyncio
async def test_title_conflict_falls_back_to_the_stored_year(
    command: EnrichMoviesCommand, movie_repository: Mock, provider: Mock
) -> None:
    """Without a provider year, the retry title uses the Movie's stored year."""
    _untitled_year_conflict(provider, movie_repository)
    movie_repository.get.side_effect = lambda movie_id: (
        MovieMetadataRepository.Snapshot(
            movie_id,
            "1",
            MovieMetadataRepository.Values(title="Dune", release_year=1984),
            None,
        )
    )

    await command.execute(command.InputData((MovieInput("one", "7"),)))

    assert (
        movie_repository.update_metadata.await_args_list[-1].args[1].title
        == "Dune (1984)"
    )


@pytest.mark.asyncio
async def test_missing_movie_is_read_once_and_skipped_with_a_warning(
    command: EnrichMoviesCommand,
    movie_repository: Mock,
    provider: Mock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A movie gone from storage is skipped after one read, and the skip is logged."""
    movie_repository.get.side_effect = None
    movie_repository.get.return_value = None

    with caplog.at_level(logging.WARNING):
        output = await command.execute(command.InputData((MovieInput("one"),)))

    assert output == command.OutputData(enriched_ids=())
    movie_repository.get.assert_awaited_once_with("one")
    provider.movie_details.assert_not_awaited()
    assert any(
        record.levelno == logging.WARNING and "one" in record.message
        for record in caplog.records
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("fields", [{"movie_id": 1}, {"movie_id": "one", "tmdb_id": 7}])
async def test_movie_input_rejects_wrong_types(
    command: EnrichMoviesCommand, movie_repository: Mock, fields: dict
) -> None:
    """Input is the one place types are checked, before anything is read."""
    with pytest.raises(TypeError):
        await command.execute(command.InputData((MovieInput(**fields),)))
    movie_repository.get.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("movies", [["one"], ("one",)])
async def test_input_rejects_wrong_types(
    command: EnrichMoviesCommand, movie_repository: Mock, movies: object
) -> None:
    """The batch must be a tuple of movie inputs, checked before anything is read."""
    with pytest.raises(TypeError):
        await command.execute(command.InputData(movies=movies))
    movie_repository.get.assert_not_awaited()
