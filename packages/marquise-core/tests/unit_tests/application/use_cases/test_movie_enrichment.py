"""Enrichment policy tests through Enrich and Refresh, with in-memory persistence."""

from collections.abc import Awaitable, Callable
from dataclasses import fields, replace
from datetime import UTC, datetime
from functools import partial
from unittest.mock import Mock, create_autospec

import pytest

from marquise.application.exceptions import (
    MetadataInvalidDataError,
    MetadataNotFoundError,
    MovieWorkflowConflictError,
)
from marquise.application.repositories.metadata_repository import MetadataRepository
from marquise.application.repositories.movie_metadata_repository import (
    MovieMetadataRepository,
)
from marquise.application.use_cases.enrich_movies import EnrichMoviesUseCase
from marquise.application.use_cases.refresh_movies import RefreshMoviesUseCase

NOW = datetime(2026, 10, 30, tzinfo=UTC)
IDENTITY = MetadataRepository.ProviderIdentity("tmdb", "123")
MOVIE_ID = "stable-movie"
SOURCE = MovieMetadataRepository.Values(
    title="Source",
    original_title="Original source",
    description="Source synopsis",
    release_year=1976,
    duration_minutes=98,
    directors=("Source director",),
    cast=("Source actor",),
    genres=("Source genre",),
    origin_countries=("Source country",),
    poster_url="https://source/poster",
    trailer_url="https://source/trailer",
    rating="Source rating",
)


@pytest.fixture
def movies() -> Mock:
    """Autospecced port whose fake writes preserve unspecified fields atomically."""
    repository = create_autospec(MovieMetadataRepository, instance=True)
    state = {
        "stable-movie": MovieMetadataRepository.Snapshot(
            "stable-movie",
            "revision-1",
            SOURCE,
            IDENTITY.id,
            screening_ids=("stable-screening",),
        )
    }

    async def get(movie_id: str) -> MovieMetadataRepository.Snapshot | None:
        return state.get(movie_id)

    async def update(
        expected: MovieMetadataRepository.Snapshot,
        values: MovieMetadataRepository.Values,
        tmdb_id: str,
        enriched_at: datetime,
    ) -> MovieMetadataRepository.Snapshot:
        assert state[expected.movie_id] == expected
        selected = {
            field.name: getattr(values, field.name)
            for field in fields(values)
            if getattr(values, field.name) is not None
        }
        updated = replace(
            expected,
            values=replace(expected.values, **selected),
            tmdb_id=tmdb_id,
            metadata_enriched_at=enriched_at,
            revision=expected.revision + "-updated",
        )
        state[expected.movie_id] = updated
        return updated

    async def list_movies() -> tuple[MovieMetadataRepository.Snapshot, ...]:
        return tuple(item for item in state.values() if item.tmdb_id)

    repository.get.side_effect = get
    repository.update_metadata.side_effect = update
    repository.list_tmdb_movies.side_effect = list_movies
    return repository


@pytest.fixture
def metadata() -> Mock:
    """Return structured facts, without selecting a locale or field winner."""
    repository = create_autospec(MetadataRepository, instance=True)
    repository.movie_details.return_value = MetadataRepository.MetadataBatch(
        (MetadataRepository.MetadataMovie(IDENTITY, (), tmdb_vote_count=0),)
    )
    return repository


@pytest.fixture
def enrich(movies: Mock, metadata: Mock) -> EnrichMoviesUseCase:
    """Enrich with a fixed successful-write timestamp."""
    return EnrichMoviesUseCase(movies, metadata, lambda: NOW)


async def enriched_status(enrich: EnrichMoviesUseCase, movie_id: str) -> str:
    """Enrich one movie with the confirmed identity and report its status."""
    output = await enrich.execute(
        enrich.InputData((enrich.MovieInput(movie_id, IDENTITY.id),))
    )
    if movie_id in output.enriched_ids:
        return "enriched"
    return "not_enriched" if movie_id in output.not_enriched_ids else "unchanged"


async def refreshed_status(refresh: RefreshMoviesUseCase, movie_id: str) -> str:
    """Refresh one movie, raising any failure Enrich would not skip."""
    output = await refresh.execute(refresh.InputData(movie_id))
    result = output.results[0]
    expected_misses = (MetadataNotFoundError, MetadataInvalidDataError)
    if result.failure is not None and not isinstance(result.failure, expected_misses):
        raise result.failure
    return result.status


type EnrichmentStatus = Callable[[str], Awaitable[str]]
STATUS_DRIVERS = {
    EnrichMoviesUseCase: enriched_status,
    RefreshMoviesUseCase: refreshed_status,
}


@pytest.fixture(params=list(STATUS_DRIVERS))
def use_case_class(request: pytest.FixtureRequest) -> type:
    """Each use case that owns a copy of the enrichment policy."""
    return request.param


@pytest.fixture
def enrichment_status(
    use_case_class: type, movies: Mock, metadata: Mock
) -> EnrichmentStatus:
    """Run the policy for one movie through the parametrized use case."""
    use_case = use_case_class(movies, metadata, lambda: NOW)
    return partial(STATUS_DRIVERS[use_case_class], use_case)


async def selected_values(
    enrichment_status: EnrichmentStatus,
    movies: Mock,
    metadata: Mock,
    movie: MetadataRepository.MetadataMovie,
) -> MovieMetadataRepository.Values:
    """Enrich from one provider movie and return the values written."""
    metadata.movie_details.return_value = MetadataRepository.MetadataBatch((movie,))
    assert await enrichment_status(MOVIE_ID) == "enriched"
    return movies.update_metadata.call_args.args[1]


@pytest.mark.asyncio
async def test_selects_all_fields_and_preserves_stable_ids(
    enrichment_status: EnrichmentStatus, movies: Mock, metadata: Mock
) -> None:
    """English values win per field and only the intended ID is patched."""
    person = MetadataRepository.PersonFact(
        MetadataRepository.ProviderIdentity("tmdb", "person"), " Director "
    )
    metadata.movie_details.return_value = MetadataRepository.MetadataBatch(
        (
            MetadataRepository.MetadataMovie(
                IDENTITY,
                (),
                original_title=" Original ",
                release_year=2025,
                duration_minutes=101,
                directors=(person,),
                cast=(replace(person, name="Actor"),),
                genres=(" Drama ",),
                origin_countries=("Canada",),
                localized=(
                    MetadataRepository.LocalizedMovieMetadata(
                        "en-US", "English", "English synopsis", "https://en/poster"
                    ),
                    MetadataRepository.LocalizedMovieMetadata(
                        "fr-FR", "France", "France synopsis"
                    ),
                    MetadataRepository.LocalizedMovieMetadata(
                        "fr-CA", " Québec ", " ", "https://fr/poster"
                    ),
                ),
                media=(
                    MetadataRepository.MovieMedia(
                        "https://en/trailer", "en", "trailer", True
                    ),
                    MetadataRepository.MovieMedia(
                        "https://fr/teaser", "fr", "teaser", True
                    ),
                    MetadataRepository.MovieMedia(
                        "https://fr/unofficial", "fr", "trailer", False
                    ),
                    MetadataRepository.MovieMedia(
                        "https://fr/trailer", "fr", "trailer", True
                    ),
                ),
                certifications=(
                    MetadataRepository.MovieCertification("US", "R"),
                    MetadataRepository.MovieCertification("CA", "14A"),
                ),
                tmdb_rating=8.1,
                tmdb_vote_count=1234,
            ),
        )
    )
    assert await enrichment_status(MOVIE_ID) == "enriched"
    snapshot = await movies.get(MOVIE_ID)
    assert snapshot.movie_id == MOVIE_ID
    assert snapshot.screening_ids == ("stable-screening",)
    assert snapshot.tmdb_id == "123"
    assert snapshot.metadata_enriched_at == NOW
    assert snapshot.values == MovieMetadataRepository.Values(
        title="English",
        original_title="Original",
        description="English synopsis",
        release_year=2025,
        duration_minutes=101,
        directors=("Director",),
        cast=("Actor",),
        genres=("Drama",),
        origin_countries=("Canada",),
        poster_url="https://en/poster",
        trailer_url="https://en/trailer",
        rating="14A",
        tmdb_rating=8.1,
        tmdb_vote_count=1234,
    )
    metadata.movie_details.assert_awaited_once_with(IDENTITY)
    movies.update_metadata.assert_awaited_once()
    expected, values, tmdb_id, timestamp = movies.update_metadata.call_args.args
    assert expected.revision == "revision-1"
    assert expected.values == SOURCE
    assert values == snapshot.values
    assert (tmdb_id, timestamp) == ("123", NOW)
    movies.find_by_tmdb_id.assert_not_awaited()
    movies.merge.assert_not_awaited()


@pytest.mark.asyncio
async def test_french_fallback_and_provider_order(
    enrichment_status: EnrichmentStatus, movies: Mock, metadata: Mock
) -> None:
    """French fills absent English media, never the title; ties keep provider order."""
    metadata.movie_details.return_value = MetadataRepository.MetadataBatch(
        (
            MetadataRepository.MetadataMovie(
                IDENTITY,
                (),
                localized=(
                    MetadataRepository.LocalizedMovieMetadata(
                        "fr-FR",
                        "Wrong fallback",
                        "Wrong synopsis",
                        "https://wrong/poster",
                    ),
                    MetadataRepository.LocalizedMovieMetadata(
                        "fr-CA", "Québec", "Synopsis", "https://fr/poster"
                    ),
                ),
                media=(
                    MetadataRepository.MovieMedia("broken", "en", "trailer", True),
                    MetadataRepository.MovieMedia(
                        "https://fr/first", "fr", "trailer", True
                    ),
                    MetadataRepository.MovieMedia(
                        "https://fr/second", "fr", "trailer", True
                    ),
                ),
                certifications=(
                    MetadataRepository.MovieCertification("CA", " "),
                    MetadataRepository.MovieCertification("CA", "G"),
                    MetadataRepository.MovieCertification("CA", "PG"),
                ),
            ),
        )
    )
    assert await enrichment_status(MOVIE_ID) == "enriched"
    values = movies.update_metadata.call_args.args[1]
    assert (values.title, values.description, values.poster_url) == (
        None,
        "Synopsis",
        "https://fr/poster",
    )
    assert values.trailer_url == "https://fr/first"
    assert values.rating == "G"


@pytest.mark.asyncio
@pytest.mark.parametrize("number", [None, 0, -1, True])
async def test_unusable_values_preserve_source(
    enrichment_status: EnrichmentStatus,
    movies: Mock,
    metadata: Mock,
    number: int | None,
) -> None:
    """Unusable metadata never clears source data."""
    metadata.movie_details.return_value = MetadataRepository.MetadataBatch(
        (
            MetadataRepository.MetadataMovie(
                IDENTITY,
                (),
                original_title=" ",
                release_year=number,
                duration_minutes=number,
                localized=(
                    MetadataRepository.LocalizedMovieMetadata(
                        "fr-CA", " ", "", "javascript:bad"
                    ),
                    MetadataRepository.LocalizedMovieMetadata(
                        "fr-FR", "No France fallback"
                    ),
                ),
                directors=(MetadataRepository.PersonFact(IDENTITY, " "),),
                genres=(" ",),
                origin_countries=(),
                media=(
                    MetadataRepository.MovieMedia(
                        "https://teaser", "fr", "teaser", True
                    ),
                    MetadataRepository.MovieMedia(
                        "https://unofficial", "en", "trailer", False
                    ),
                ),
                certifications=(MetadataRepository.MovieCertification("US", "R"),),
            ),
        )
    )
    assert await enrichment_status(MOVIE_ID) == "enriched"
    assert movies.update_metadata.call_args.args[1] == MovieMetadataRepository.Values()
    assert (await movies.get(MOVIE_ID)).values == SOURCE


@pytest.mark.asyncio
async def test_legacy_identity_enriches_once_and_refresh_reuses_policy(
    enrich: EnrichMoviesUseCase, movies: Mock, metadata: Mock
) -> None:
    """Legacy identity enriches once; explicit refresh fetches again."""
    before = await movies.get(MOVIE_ID)
    movies.get.side_effect = None
    movies.get.return_value = replace(before, tmdb_id="123")
    movies.update_metadata.side_effect = None
    assert await enriched_status(enrich, MOVIE_ID) == "enriched"
    written = movies.update_metadata.call_args.args[1]
    movies.get.return_value = replace(
        before,
        tmdb_id="123",
        metadata_enriched_at=NOW,
        values=replace(before.values, tmdb_vote_count=0),
    )
    assert await enriched_status(enrich, MOVIE_ID) == "unchanged"
    metadata.movie_details.assert_awaited_once()
    movies.update_metadata.assert_awaited_once()
    refresh = RefreshMoviesUseCase(movies, metadata, lambda: NOW)
    result = await refresh.execute(RefreshMoviesUseCase.InputData(MOVIE_ID))
    assert result.results[0].status == "enriched"
    assert metadata.movie_details.await_count == 2
    assert movies.update_metadata.call_args.args[1] == written


@pytest.mark.asyncio
async def test_stamped_movie_with_null_vote_count_backfills_once(
    enrich: EnrichMoviesUseCase, movies: Mock, metadata: Mock
) -> None:
    """A prior enrichment stamp does not block the score backfill."""
    before = await movies.get(MOVIE_ID)
    stamped = replace(before, tmdb_id="123", metadata_enriched_at=NOW)
    movies.get.side_effect = None
    movies.get.return_value = stamped
    movies.update_metadata.side_effect = None
    assert await enriched_status(enrich, MOVIE_ID) == "enriched"
    assert movies.update_metadata.call_args.args[1].tmdb_vote_count == 0
    movies.get.return_value = replace(
        stamped, values=replace(stamped.values, tmdb_vote_count=0)
    )
    assert await enriched_status(enrich, MOVIE_ID) == "unchanged"
    metadata.movie_details.assert_awaited_once_with(IDENTITY)


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["collision", "clock"])
async def test_failure_preserves_state_and_can_retry(
    enrichment_status: EnrichmentStatus,
    use_case_class: type,
    movies: Mock,
    metadata: Mock,
    stage: str,
) -> None:
    """Internal errors raise and leave enrichment pending for a retry."""
    before = await movies.get(MOVIE_ID)
    method = {
        "collision": movies.update_metadata,
    }.get(stage)
    if method is not None:
        method.side_effect = MovieWorkflowConflictError("collision")
    naive_clock_use_case = use_case_class(
        movies, metadata, lambda: datetime(2026, 10, 30)
    )
    status_of = (
        partial(STATUS_DRIVERS[use_case_class], naive_clock_use_case)
        if stage == "clock"
        else enrichment_status
    )
    with pytest.raises((MovieWorkflowConflictError, ValueError)):
        await status_of(MOVIE_ID)
    if method is not None:
        method.side_effect = None
    assert await movies.get(MOVIE_ID) == before
    assert await enrichment_status(MOVIE_ID) == "enriched"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "batch",
    [
        MetadataRepository.MetadataBatch((), complete=False),
        MetadataRepository.MetadataBatch(()),
        MetadataRepository.MetadataBatch(
            (
                MetadataRepository.MetadataMovie(IDENTITY, ()),
                MetadataRepository.MetadataMovie(IDENTITY, ()),
            )
        ),
        MetadataRepository.MetadataBatch(
            (
                MetadataRepository.MetadataMovie(
                    MetadataRepository.ProviderIdentity("tmdb", "wrong"), ()
                ),
            )
        ),
    ],
)
async def test_invalid_or_incomplete_detail_never_writes(
    enrichment_status: EnrichmentStatus,
    movies: Mock,
    metadata: Mock,
    batch: MetadataRepository.MetadataBatch[MetadataRepository.MetadataMovie],
) -> None:
    """Incomplete and mismatched details cannot stamp success."""
    metadata.movie_details.return_value = batch
    assert await enrichment_status(MOVIE_ID) == "not_enriched"
    movies.update_metadata.assert_not_awaited()
    assert (await movies.get(MOVIE_ID)).metadata_enriched_at is None


@pytest.mark.asyncio
async def test_existing_identity_cannot_be_stolen(
    enrich: EnrichMoviesUseCase, movies: Mock, metadata: Mock
) -> None:
    """A movie already linked to another TMDB ID is never relinked."""
    before = await movies.get(MOVIE_ID)
    movies.get.side_effect = None
    movies.get.return_value = replace(before, tmdb_id="different")
    with pytest.raises(MovieWorkflowConflictError):
        await enriched_status(enrich, MOVIE_ID)
    metadata.movie_details.assert_not_awaited()
    movies.update_metadata.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_movie_and_unconfirmed_refresh(
    enrich: EnrichMoviesUseCase, movies: Mock, metadata: Mock
) -> None:
    """Missing and unconfirmed movies report failures without provider lookup."""
    assert await enriched_status(enrich, "missing") == "not_enriched"
    unconfirmed = replace(await movies.get(MOVIE_ID), tmdb_id=None)
    movies.get.side_effect = {MOVIE_ID: unconfirmed}.get
    refresh = RefreshMoviesUseCase(movies, metadata, lambda: NOW)
    for movie_id in ("missing", MOVIE_ID):
        assert (
            await refresh.execute(RefreshMoviesUseCase.InputData(movie_id))
        ).results[0].status == "not_enriched"
    metadata.movie_details.assert_not_awaited()


@pytest.mark.asyncio
async def test_refresh_lists_internal_error_and_continues(
    movies: Mock, metadata: Mock
) -> None:
    """One movie's internal enrichment error is listed, not fatal to the refresh."""
    before = await movies.get(MOVIE_ID)
    first = replace(before, movie_id="a", tmdb_id="1")
    second = replace(before, movie_id="b", tmdb_id="2")
    movies.list_tmdb_movies.side_effect = None
    movies.list_tmdb_movies.return_value = (second, first)
    movies.get.side_effect = {"a": first, "b": second}.get
    movies.update_metadata.side_effect = [
        MovieWorkflowConflictError("taken"),
        second,
    ]
    metadata.movie_details.side_effect = lambda identity: (
        MetadataRepository.MetadataBatch(
            (MetadataRepository.MetadataMovie(identity, ()),)
        )
    )
    result = await RefreshMoviesUseCase(movies, metadata, lambda: NOW).execute(
        RefreshMoviesUseCase.InputData()
    )
    failed, enriched = result.results
    assert (failed.movie_id, failed.status) == ("a", "not_enriched")
    assert type(failed.failure) is MovieWorkflowConflictError
    assert str(failed.failure) == "taken"
    assert enriched == RefreshMoviesUseCase.MovieResult("b", "enriched")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stored_tmdb_id", "failure"),
    [(None, MetadataNotFoundError), ("different", MovieWorkflowConflictError)],
)
async def test_refresh_lists_a_movie_changed_since_listing(
    movies: Mock,
    metadata: Mock,
    stored_tmdb_id: str | None,
    failure: type[Exception],
) -> None:
    """A movie deleted or relinked after listing is listed, never refetched."""
    listed = await movies.get(MOVIE_ID)
    movies.list_tmdb_movies.side_effect = None
    movies.list_tmdb_movies.return_value = (listed,)
    movies.get.side_effect = None
    movies.get.return_value = (
        None if stored_tmdb_id is None else replace(listed, tmdb_id=stored_tmdb_id)
    )
    output = await RefreshMoviesUseCase(movies, metadata, lambda: NOW).execute(
        RefreshMoviesUseCase.InputData()
    )
    assert type(output.results[0].failure) is failure
    metadata.movie_details.assert_not_awaited()
    movies.update_metadata.assert_not_awaited()


@pytest.mark.asyncio
async def test_refresh_empty_set(movies: Mock, metadata: Mock) -> None:
    """No confirmed identities produce no fetches or writes."""
    movies.list_tmdb_movies.side_effect = None
    movies.list_tmdb_movies.return_value = ()
    assert (
        await RefreshMoviesUseCase(movies, metadata, lambda: NOW).execute(
            RefreshMoviesUseCase.InputData()
        )
    ).results == ()
    metadata.movie_details.assert_not_awaited()
    movies.update_metadata.assert_not_awaited()


@pytest.mark.parametrize(
    "url",
    [
        "https://bad host/image",
        "https://host:wrong/image",
        "https://[broken",
        "ftp://host/image",
        "/relative",
    ],
)
@pytest.mark.asyncio
async def test_unusable_urls_are_not_selected(
    enrichment_status: EnrichmentStatus, movies: Mock, metadata: Mock, url: str
) -> None:
    """Malformed and non-HTTP media URLs preserve source poster and trailer."""
    values = await selected_values(
        enrichment_status,
        movies,
        metadata,
        MetadataRepository.MetadataMovie(
            IDENTITY,
            (),
            localized=(
                MetadataRepository.LocalizedMovieMetadata("fr-CA", poster_url=url),
            ),
            media=(MetadataRepository.MovieMedia(url, "fr", "trailer", True),),
        ),
    )
    assert values.poster_url is None
    assert values.trailer_url is None


@pytest.mark.asyncio
async def test_equivalent_fake_providers_make_identical_use_case_decisions() -> None:
    """Differently named metadata providers select identical patches through execute."""
    patches: list[MovieMetadataRepository.Values] = []
    for provider_name in ("TMDB facts", "Independent catalogue facts"):
        provider = create_autospec(
            MetadataRepository, instance=True, name=provider_name
        )
        repository = create_autospec(MovieMetadataRepository, instance=True)
        snapshot = MovieMetadataRepository.Snapshot("stable-movie", "revision", SOURCE)
        repository.get.return_value = snapshot
        provider.movie_details.return_value = MetadataRepository.MetadataBatch(
            (
                MetadataRepository.MetadataMovie(
                    IDENTITY,
                    (),
                    original_title="Original",
                    duration_minutes=100,
                    localized=(
                        MetadataRepository.LocalizedMovieMetadata("fr-CA", "Titre"),
                    ),
                    media=(
                        MetadataRepository.MovieMedia(
                            "https://media/trailer", "fr", "trailer", True
                        ),
                    ),
                    certifications=(MetadataRepository.MovieCertification("CA", "G"),),
                ),
            )
        )
        enrich = EnrichMoviesUseCase(repository, provider, lambda: NOW)
        assert await enriched_status(enrich, MOVIE_ID) == "enriched"
        provider.movie_details.assert_awaited_once_with(IDENTITY)
        repository.update_metadata.assert_awaited_once()
        expected, patch, tmdb_id, timestamp = repository.update_metadata.call_args.args
        assert (expected, tmdb_id, timestamp) == (snapshot, "123", NOW)
        patches.append(patch)
    assert (
        patches
        == [
            MovieMetadataRepository.Values(
                original_title="Original",
                duration_minutes=100,
                trailer_url="https://media/trailer",
                rating="G",
            )
        ]
        * 2
    )


@pytest.mark.asyncio
async def test_provider_language_poster_is_selected(
    enrichment_status: EnrichmentStatus, movies: Mock, metadata: Mock
) -> None:
    """A French provider poster is usable even without a regional locale."""
    movie = MetadataRepository.MetadataMovie(
        IDENTITY,
        (),
        localized=(
            MetadataRepository.LocalizedMovieMetadata(
                "fr", poster_url="https://example.org/poster.jpg"
            ),
        ),
    )
    values = await selected_values(enrichment_status, movies, metadata, movie)
    assert values.poster_url == "https://example.org/poster.jpg"


@pytest.mark.asyncio
async def test_canonical_english_title_and_english_poster_are_selected(
    enrichment_status: EnrichmentStatus, movies: Mock, metadata: Mock
) -> None:
    """TMDB's English title and poster beat translations and other languages."""
    movie = MetadataRepository.MetadataMovie(
        IDENTITY,
        (
            MetadataRepository.TitleFact("ゴジラ-1.0", "original", "ja"),
            MetadataRepository.TitleFact("Godzilla Minus One", "canonical", "en-US"),
        ),
        localized=(
            MetadataRepository.LocalizedMovieMetadata("fr-CA", "Godzilla Moins Un"),
            MetadataRepository.LocalizedMovieMetadata("en-US", "English translation"),
            MetadataRepository.LocalizedMovieMetadata(
                "fr", poster_url="https://example.org/fr.jpg"
            ),
            MetadataRepository.LocalizedMovieMetadata(
                "und", poster_url="https://example.org/und.jpg"
            ),
            MetadataRepository.LocalizedMovieMetadata(
                "en", poster_url="https://example.org/en.jpg"
            ),
        ),
    )
    values = await selected_values(enrichment_status, movies, metadata, movie)
    assert values.title == "Godzilla Minus One"
    assert values.poster_url == "https://example.org/en.jpg"


@pytest.mark.asyncio
async def test_title_owned_by_another_film_is_disambiguated_by_year(
    enrichment_status: EnrichmentStatus, movies: Mock, metadata: Mock
) -> None:
    """A remake's title conflict retries once with the release year appended."""
    update = movies.update_metadata.side_effect
    movies.update_metadata.side_effect = [MovieWorkflowConflictError("taken"), update]
    metadata.movie_details.return_value = MetadataRepository.MetadataBatch(
        (
            MetadataRepository.MetadataMovie(
                IDENTITY,
                (
                    MetadataRepository.TitleFact(
                        "Sense and Sensibility", "canonical", "en-US"
                    ),
                ),
                release_year=1995,
            ),
        )
    )

    assert await enrichment_status(MOVIE_ID) == "enriched"
    titles = [call.args[1].title for call in movies.update_metadata.await_args_list]
    assert titles == ["Sense and Sensibility", "Sense and Sensibility (1995)"]


@pytest.mark.asyncio
async def test_blank_movie_id_is_rejected_before_any_read(
    enrich: EnrichMoviesUseCase, movies: Mock, metadata: Mock
) -> None:
    """A blank stable movie ID is invalid input, so nothing is read or written."""
    with pytest.raises(ValueError, match="blank"):
        await enrich.execute(enrich.InputData((enrich.MovieInput(" "),)))
    movies.get.assert_not_awaited()
    metadata.movie_details.assert_not_awaited()
