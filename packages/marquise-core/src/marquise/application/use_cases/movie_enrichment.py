"""Shared per-movie enrichment policy for EnrichMoviesUseCase and RefreshMoviesUseCase.

It selects usable provider facts and atomically writes them to a stable movie ID.
It holds no use case, so both use cases can call it without importing each other.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from marquise.application.exceptions import (
    MetadataInvalidDataError,
    MetadataNotFoundError,
    MovieWorkflowConflictError,
)
from marquise.application.repositories.metadata_repository import MetadataRepository
from marquise.application.repositories.movie_metadata_repository import (
    MovieMetadataRepository,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class EnrichmentRequest:
    """Enrich a stable movie after confirmation, or explicitly refresh it."""

    movie_id: str
    identity: MetadataRepository.ProviderIdentity

    def __post_init__(self) -> None:
        """Require a stable movie identifier."""
        if not self.movie_id.strip():
            raise ValueError("Movie ID must not be blank")


@dataclass(frozen=True, slots=True)
class EnrichmentResult:
    """A movie left not enriched keeps its fields and last successful enrichment.

    Attributes:
        failure: Why the movie was not enriched: a metadata failure or an
            internal error.
    """

    movie_id: str
    status: Literal["enriched", "unchanged", "not_enriched"]
    failure: Exception | None = None

    def __post_init__(self) -> None:
        """Only a movie left not enriched carries a failure."""
        if (self.status == "not_enriched") != (self.failure is not None):
            raise ValueError("Only not enriched results carry a failure")


def _text(value: str | None) -> str | None:
    return value.strip() or None if value is not None else None


def _url(value: str | None) -> str | None:
    value = _text(value)
    if value is None:
        return None
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme in {"https", "http"}
            and parsed.hostname
            and not any(char.isspace() for char in value)
            and (parsed.port is None or parsed.port > 0)
        ):
            return value
    except ValueError:
        pass
    return None


def _names(values: tuple[str, ...]) -> tuple[str, ...] | None:
    return tuple(name for value in values if (name := _text(value))) or None


def _positive(value: int | None) -> int | None:
    return value if type(value) is int and value > 0 else None


def _select_values(
    movie: MetadataRepository.MetadataMovie,
) -> MovieMetadataRepository.Values:
    # English-first for now; French titles are deliberately not selected.
    localized = [
        item
        for locale in ("en-US", "fr-CA")
        for item in movie.localized
        if item.locale == locale
    ]
    english_titles = [
        fact.title
        for fact in movie.titles
        if fact.kind == "canonical" and fact.locale == "en-US"
    ] + [item.title for item in localized if item.locale == "en-US"]
    return MovieMetadataRepository.Values(
        title=next((_text(title) for title in english_titles if _text(title)), None),
        description=next(
            (_text(item.synopsis) for item in localized if _text(item.synopsis)), None
        ),
        poster_url=next(
            (
                _url(item.poster_url)
                for locale in ("en-US", "en", "und", "fr-CA", "fr")
                for item in movie.localized
                if item.locale == locale and _url(item.poster_url)
            ),
            None,
        ),
        original_title=_text(movie.original_title),
        release_year=_positive(movie.release_year),
        duration_minutes=_positive(movie.duration_minutes),
        directors=_names(tuple(person.name for person in movie.directors)),
        cast=_names(tuple(person.name for person in movie.cast)),
        genres=_names(movie.genres),
        origin_countries=_names(movie.origin_countries),
        trailer_url=next(
            (
                _url(media.url)
                for language in ("en", "fr")
                for media in movie.media
                if media.language == language
                and media.official
                and media.kind == "trailer"
                and _url(media.url)
            ),
            None,
        ),
        rating=next(
            (
                _text(item.rating)
                for item in movie.certifications
                if item.country == "CA" and _text(item.rating)
            ),
            None,
        ),
        tmdb_rating=movie.tmdb_rating,
        tmdb_vote_count=movie.tmdb_vote_count,
    )


async def enrich_movie(
    request: EnrichmentRequest,
    movies: MovieMetadataRepository,
    metadata: MetadataRepository,
    clock: Callable[[], datetime],
    *,
    refresh: bool = False,
) -> EnrichmentResult:
    """Write selected provider facts for one movie with a confirmed identity.

    Args:
        request: The stable movie and its confirmed provider identity.
        movies: Persistence for movie metadata snapshots.
        metadata: Provider facts.
        clock: The timezone-aware time stamped on a successful write.
        refresh: Whether to enrich a movie already enriched.

    Returns:
        Whether the movie was enriched, unchanged or left not enriched.

    Raises:
        MetadataFailure: If detail retrieval fails.
        MovieWorkflowConflictError: If the stored identity conflicts, or a
            title write conflict cannot be resolved by appending the year.
        ValueError: If the clock returns a timestamp without a timezone.
    """
    snapshot = await movies.get(request.movie_id)
    if snapshot is None:
        return not_enriched(request.movie_id, MetadataNotFoundError("Movie not found"))
    if request.identity.provider != "tmdb":
        return not_enriched(
            request.movie_id,
            MetadataInvalidDataError("Only TMDB identities can be persisted"),
        )
    if snapshot.tmdb_id not in (None, request.identity.id):
        raise MovieWorkflowConflictError("Confirmed identity conflicts with movie")
    if (
        snapshot.metadata_enriched_at is not None
        and snapshot.values.tmdb_vote_count is not None
        and not refresh
    ):
        return EnrichmentResult(request.movie_id, "unchanged")
    batch = await metadata.movie_details(request.identity)
    if batch.failure is not None:
        raise batch.failure
    if not batch.complete or len(batch.items) != 1:
        return not_enriched(
            request.movie_id,
            MetadataInvalidDataError("Expected one complete movie detail"),
        )
    movie = batch.items[0]
    if movie.identity != request.identity:
        return not_enriched(
            request.movie_id,
            MetadataInvalidDataError(
                "Metadata identity differs from confirmed identity"
            ),
        )
    values = _select_values(movie)
    enriched_at = clock()
    if enriched_at.tzinfo is None or enriched_at.utcoffset() is None:
        raise ValueError("Enrichment clock must return a timezone-aware timestamp")
    try:
        await movies.update_metadata(snapshot, values, request.identity.id, enriched_at)
    except MovieWorkflowConflictError:
        retry = _to_year_titled_values(request.movie_id, snapshot, values)
        if retry is None:
            raise
        await movies.update_metadata(snapshot, retry, request.identity.id, enriched_at)
    return EnrichmentResult(request.movie_id, "enriched")


def _to_year_titled_values(
    movie_id: str,
    snapshot: MovieMetadataRepository.Snapshot,
    values: MovieMetadataRepository.Values,
) -> MovieMetadataRepository.Values | None:
    """Return values titled with the release year, or None without title or year.

    Another film can own the title, e.g. a remake, so the year disambiguates it.
    """
    year = values.release_year or snapshot.values.release_year
    if values.title is None or year is None:
        return None
    title = f"{values.title} ({year})"
    logger.warning("Movie %s title %r taken; retry %r", movie_id, values.title, title)
    return replace(values, title=title)


def not_enriched(movie_id: str, failure: Exception) -> EnrichmentResult:
    """Log an expected miss and leave the movie not enriched."""
    logger.warning("Movie %s not enriched: %s", movie_id, type(failure).__name__)
    return EnrichmentResult(movie_id, "not_enriched", failure)
