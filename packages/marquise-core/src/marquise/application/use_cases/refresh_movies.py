"""Explicitly refresh confirmed movies using the initial enrichment policy."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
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


class RefreshMoviesUseCase:
    """Refresh one or all TMDB-linked movies in stable movie-ID order."""

    @dataclass(frozen=True, slots=True)
    class InputData:
        """None selects all confirmed TMDB movies; a string selects exactly one."""

        movie_id: str | None = None

        def __post_init__(self) -> None:
            """Accept all movies or a nonblank movie identifier."""
            if self.movie_id is not None and not self.movie_id.strip():
                raise ValueError("Movie ID must not be blank")

    @dataclass(frozen=True, slots=True)
    class MovieResult:
        """One movie's outcome; a movie left not enriched carries its failure."""

        movie_id: str
        status: Literal["enriched", "unchanged", "not_enriched"]
        failure: Exception | None = None

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """Per-movie outcomes in stable movie-ID order, without hiding failures."""

        results: tuple[RefreshMoviesUseCase.MovieResult, ...]

    def __init__(
        self,
        movie_repository: MovieMetadataRepository,
        metadata_repository: MetadataRepository,
        clock: Callable[[], datetime],
    ) -> None:
        """Inject the same collaborators used for initial enrichment."""
        self._movies = movie_repository
        self._metadata = metadata_repository
        self._clock = clock

    async def execute(self, input_data: InputData) -> OutputData:
        """Refresh confirmed identities and report each movie's outcome.

        Failure to enumerate movies propagates, since no per-movie result can
        represent an unknown set. Any failure or internal error for one movie
        leaves it not enriched and is listed, so it never stops the refresh.
        """
        if input_data.movie_id is None:
            snapshots = await self._movies.list_tmdb_movies()
        else:
            snapshot = await self._movies.get(input_data.movie_id)
            snapshots = (snapshot,) if snapshot is not None else ()
        results: list[RefreshMoviesUseCase.MovieResult] = []
        if input_data.movie_id is not None and not snapshots:
            return self.OutputData(
                (
                    self._not_enriched(
                        input_data.movie_id, MetadataNotFoundError("Movie not found")
                    ),
                )
            )
        for snapshot in sorted(snapshots, key=lambda item: item.movie_id):
            if not snapshot.tmdb_id:
                results.append(
                    self._not_enriched(
                        snapshot.movie_id,
                        MetadataInvalidDataError(
                            "Movie has no confirmed TMDB identity"
                        ),
                    )
                )
                continue
            try:
                result = await self._enrich(snapshot.movie_id, snapshot.tmdb_id)
            except Exception as error:
                result = self._not_enriched(snapshot.movie_id, error)
            results.append(result)
        return self.OutputData(tuple(results))

    async def _enrich(self, movie_id: str, tmdb_id: str) -> MovieResult:
        """Write selected provider facts, even when the movie is enriched."""
        snapshot = await self._require_snapshot(movie_id)
        self._require_same_identity(snapshot, tmdb_id)
        identity = MetadataRepository.ProviderIdentity("tmdb", tmdb_id)
        movie = await self._fetch_details(identity)
        await self._write(snapshot, self._select_values(movie), tmdb_id)
        return self.MovieResult(movie_id, "enriched")

    async def _require_snapshot(
        self, movie_id: str
    ) -> MovieMetadataRepository.Snapshot:
        snapshot = await self._movies.get(movie_id)
        if snapshot is None:
            raise MetadataNotFoundError("Movie not found")
        return snapshot

    @staticmethod
    def _require_same_identity(
        snapshot: MovieMetadataRepository.Snapshot, tmdb_id: str
    ) -> None:
        if snapshot.tmdb_id not in (None, tmdb_id):
            raise MovieWorkflowConflictError("Confirmed identity conflicts with movie")

    async def _fetch_details(
        self, identity: MetadataRepository.ProviderIdentity
    ) -> MetadataRepository.MetadataMovie:
        batch = await self._metadata.movie_details(identity)
        if batch.failure is not None:
            raise batch.failure
        if not batch.complete or len(batch.items) != 1:
            raise MetadataInvalidDataError("Expected one complete movie detail")
        if batch.items[0].identity != identity:
            raise MetadataInvalidDataError(
                "Metadata identity differs from confirmed identity"
            )
        return batch.items[0]

    @classmethod
    def _select_values(
        cls, movie: MetadataRepository.MetadataMovie
    ) -> MovieMetadataRepository.Values:
        return MovieMetadataRepository.Values(
            title=cls._english_title(movie),
            description=cls._synopsis(movie),
            poster_url=cls._poster_url(movie),
            original_title=cls._text(movie.original_title),
            release_year=cls._positive(movie.release_year),
            duration_minutes=cls._positive(movie.duration_minutes),
            directors=cls._names(tuple(person.name for person in movie.directors)),
            cast=cls._names(tuple(person.name for person in movie.cast)),
            genres=cls._names(movie.genres),
            origin_countries=cls._names(movie.origin_countries),
            trailer_url=cls._trailer_url(movie),
            rating=cls._canadian_rating(movie),
            tmdb_rating=movie.tmdb_rating,
            tmdb_vote_count=movie.tmdb_vote_count,
        )

    @classmethod
    def _english_title(cls, movie: MetadataRepository.MetadataMovie) -> str | None:
        # English-first for now; French titles are deliberately not selected.
        canonical = [
            fact.title
            for fact in movie.titles
            if fact.kind == "canonical" and fact.locale == "en-US"
        ]
        localized = [item.title for item in movie.localized if item.locale == "en-US"]
        return cls._first_text(canonical + localized)

    @classmethod
    def _synopsis(cls, movie: MetadataRepository.MetadataMovie) -> str | None:
        return cls._first_text(
            item.synopsis
            for locale in ("en-US", "fr-CA")
            for item in movie.localized
            if item.locale == locale
        )

    @classmethod
    def _poster_url(cls, movie: MetadataRepository.MetadataMovie) -> str | None:
        return cls._first_url(
            item.poster_url
            for locale in ("en-US", "en", "und", "fr-CA", "fr")
            for item in movie.localized
            if item.locale == locale
        )

    @classmethod
    def _trailer_url(cls, movie: MetadataRepository.MetadataMovie) -> str | None:
        return cls._first_url(
            media.url
            for language in ("en", "fr")
            for media in movie.media
            if media.language == language and media.official and media.kind == "trailer"
        )

    @classmethod
    def _canadian_rating(cls, movie: MetadataRepository.MetadataMovie) -> str | None:
        return cls._first_text(
            item.rating for item in movie.certifications if item.country == "CA"
        )

    @classmethod
    def _first_text(cls, values: Iterable[str | None]) -> str | None:
        return next((text for value in values if (text := cls._text(value))), None)

    @classmethod
    def _first_url(cls, values: Iterable[str | None]) -> str | None:
        return next((url for value in values if (url := cls._url(value))), None)

    @classmethod
    def _names(cls, values: tuple[str, ...]) -> tuple[str, ...] | None:
        return tuple(name for value in values if (name := cls._text(value))) or None

    @classmethod
    def _url(cls, value: str | None) -> str | None:
        text = cls._text(value)
        if text is None or not cls._is_web_url(text):
            return None
        return text

    @staticmethod
    def _is_web_url(value: str) -> bool:
        try:
            parsed = urlsplit(value)
            return (
                parsed.scheme in {"https", "http"}
                and bool(parsed.hostname)
                and not any(char.isspace() for char in value)
                and (parsed.port is None or parsed.port > 0)
            )
        except ValueError:
            return False

    @staticmethod
    def _text(value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @staticmethod
    def _positive(value: int | None) -> int | None:
        return value if type(value) is int and value > 0 else None

    async def _write(
        self,
        snapshot: MovieMetadataRepository.Snapshot,
        values: MovieMetadataRepository.Values,
        tmdb_id: str,
    ) -> None:
        enriched_at = self._enriched_at()
        try:
            await self._movies.update_metadata(snapshot, values, tmdb_id, enriched_at)
        except MovieWorkflowConflictError:
            retry = self._to_year_titled_values(snapshot, values)
            if retry is None:
                raise
            await self._movies.update_metadata(snapshot, retry, tmdb_id, enriched_at)

    def _enriched_at(self) -> datetime:
        enriched_at = self._clock()
        if enriched_at.tzinfo is None or enriched_at.utcoffset() is None:
            raise ValueError("Enrichment clock must return a timezone-aware timestamp")
        return enriched_at

    @staticmethod
    def _to_year_titled_values(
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
        logger.warning(
            "Movie %s title %r taken; retry %r", snapshot.movie_id, values.title, title
        )
        return replace(values, title=title)

    @staticmethod
    def _not_enriched(
        movie_id: str, failure: Exception
    ) -> RefreshMoviesUseCase.MovieResult:
        """List one movie as not enriched; it never stops the refresh."""
        logger.warning("Movie %s not enriched: %s", movie_id, type(failure).__name__)
        return RefreshMoviesUseCase.MovieResult(movie_id, "not_enriched", failure)
