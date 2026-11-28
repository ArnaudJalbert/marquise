"""Merge policy uses shared facts and an autospecced matcher, without I/O."""

from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions.movie import MovieMetadataUnavailableError
from marquise.application.repositories.metadata_repository import MetadataRepository
from marquise.application.repositories.movie_metadata_repository import (
    MovieMetadataRepository,
)
from marquise.application.use_cases.match_movies import MatchMoviesUseCase
from marquise.application.use_cases.merge_movies import MergeMoviesUseCase
from support.movie_import import autospec_use_case


def snapshots() -> tuple[MovieMetadataRepository.Snapshot, ...]:
    """Supply distinct titles with one known canonical owner."""
    return tuple(
        MovieMetadataRepository.Snapshot(
            name,
            "revision-" + name,
            MovieMetadataRepository.Values(
                title=title,
                release_year=2026,
                directors=("Director",),
                duration_minutes=100,
            ),
            "1401459" if name == "a" else None,
            screening_ids=(name + "-screening",),
        )
        for name, title in [("a", "Fjord"), ("b", "Fjord VF"), ("c", "Fjord VO")]
    )


def match_output(
    status: str, identity: MetadataRepository.ProviderIdentity | None = None
) -> MatchMoviesUseCase.OutputData:
    """Answer a one-movie match request."""
    source = MatchMoviesUseCase.MovieInput("Fjord")
    return MatchMoviesUseCase.OutputData(
        (MatchMoviesUseCase.MovieMatch(source, status, identity),)
    )


def collaborators() -> tuple:
    """Provide signature-checked collaborators with no concrete implementations."""
    repository = create_autospec(MovieMetadataRepository, instance=True)
    matcher = autospec_use_case(MatchMoviesUseCase)
    repository.merge.return_value = MovieMetadataRepository.MergeResult(
        "preview", snapshots()
    )
    repository.find_by_tmdb_id.return_value = snapshots()[0]
    matcher.execute.return_value = match_output(
        "matched", MetadataRepository.ProviderIdentity("tmdb", "1401459")
    )
    return repository, matcher, MergeMoviesUseCase(repository, matcher)


@pytest.mark.asyncio
async def test_preview_validates_every_movie_without_apply() -> None:
    """Fjord's three rows share confirmed identity; preview never submits approval."""
    repo, matcher, use_case = collaborators()
    result = await use_case.execute(
        MovieMetadataRepository.MergeRequest("a", ("b", "c"))
    )
    assert result.status == "preview"
    repo.merge.assert_awaited_once_with(
        MovieMetadataRepository.MergeRequest("a", ("b", "c"))
    )
    assert matcher.execute.await_count == 3
    assert matcher.execute.await_args_list[1].args[0].movies[0].title == "Fjord VF"


@pytest.mark.asyncio
async def test_apply_passes_exact_approval_after_rematching() -> None:
    """Apply rechecks approved identity evidence and passes the original request."""
    repo, matcher, use_case = collaborators()
    repo.merge.side_effect = [
        MovieMetadataRepository.MergeResult("preview", snapshots()),
        MovieMetadataRepository.MergeResult(
            "applied", snapshots(), ("b-screening", "c-screening")
        ),
    ]
    request = MovieMetadataRepository.MergeRequest(
        "a",
        ("b", "c"),
        snapshots(),
        MetadataRepository.ProviderIdentity("tmdb", "1401459"),
    )
    assert (await use_case.execute(request)).status == "applied"
    assert repo.merge.await_args.args == (request,)
    assert matcher.execute.await_count == 3


@pytest.mark.parametrize("status", ["unmatched", "incomplete", "failed"])
@pytest.mark.asyncio
async def test_unconfirmed_evidence_blocks_apply(status: str) -> None:
    """A lookup failure or lack of confirmation cannot authorize a merge."""
    repo, matcher, use_case = collaborators()
    matcher.execute.return_value = match_output(status)
    if status == "failed":
        matcher.execute.side_effect = MovieMetadataUnavailableError("offline")
    result = await use_case.execute(
        MovieMetadataRepository.MergeRequest("a", ("b", "c"), snapshots())
    )
    assert result.status == "blocked"
    repo.merge.assert_awaited_once()


@pytest.mark.parametrize(
    "change", ["conflict", "owner", "references", "duplicate_snapshot", "missing_title"]
)
@pytest.mark.asyncio
async def test_unsafe_plan_blocks(change: str) -> None:
    """Conflicting identity, wrong owner and invalid snapshots refuse writes."""
    repo, matcher, use_case = collaborators()
    approved = list(snapshots())
    if change == "conflict":
        matcher.execute.side_effect = [
            match_output("matched", MetadataRepository.ProviderIdentity("tmdb", str(i)))
            for i in range(3)
        ]
    elif change == "owner":
        approved[1] = replace(approved[1], tmdb_id="1401459")
    elif change == "references":
        approved[1] = replace(approved[1], unresolved_references=("watchlist",))
    elif change == "duplicate_snapshot":
        approved.append(approved[0])
    else:
        approved[1] = replace(approved[1], values=MovieMetadataRepository.Values())
    result = await use_case.execute(
        MovieMetadataRepository.MergeRequest("a", ("b", "c"), tuple(approved))
    )
    assert result.status == "blocked"
    repo.merge.assert_awaited_once()


@pytest.mark.asyncio
async def test_existing_owner_outside_targets_blocks() -> None:
    """A linked owner outside the requested group cannot be silently bypassed."""
    repo, _, use_case = collaborators()
    repo.find_by_tmdb_id.return_value = replace(snapshots()[0], movie_id="outside")
    assert (
        await use_case.execute(MovieMetadataRepository.MergeRequest("a", ("b", "c")))
    ).status == "blocked"


@pytest.mark.parametrize("provider", ["tmdb", "another-provider"])
@pytest.mark.parametrize("stored_id", [None, "", "   "])
@pytest.mark.asyncio
async def test_unlinked_groups_preview_with_confirmed_identity(
    provider: str, stored_id: str | None
) -> None:
    """Unlinked groups record the identity established by the matcher."""
    repo, matcher, use_case = collaborators()
    unlinked = tuple(replace(s, tmdb_id=stored_id) for s in snapshots())
    repo.merge.return_value = MovieMetadataRepository.MergeResult("preview", unlinked)
    repo.find_by_tmdb_id.return_value = None
    matcher.execute.return_value = match_output(
        "matched", MetadataRepository.ProviderIdentity(provider, "42")
    )
    result = await use_case.execute(
        MovieMetadataRepository.MergeRequest("a", ("b", "c"))
    )
    assert result.status == "preview"
    assert result.confirmed_identity == MetadataRepository.ProviderIdentity(
        provider, "42"
    )


@pytest.mark.asyncio
async def test_changed_identity_blocks_unlinked_apply() -> None:
    """A new matcher result cannot authorize a previously approved plan."""
    repo, matcher, use_case = collaborators()
    unlinked = tuple(replace(s, tmdb_id=None) for s in snapshots())
    repo.merge.return_value = MovieMetadataRepository.MergeResult("preview", unlinked)
    repo.find_by_tmdb_id.return_value = None
    matcher.execute.return_value = match_output(
        "matched", MetadataRepository.ProviderIdentity("tmdb", "new")
    )
    request = MovieMetadataRepository.MergeRequest(
        "a", ("b", "c"), unlinked, MetadataRepository.ProviderIdentity("tmdb", "old")
    )
    result = await use_case.execute(request)
    assert result.status == "blocked"
    assert "Approved identity is missing or changed" in result.blockers
    repo.merge.assert_awaited_once()
