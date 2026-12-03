"""Enrich confirmed stable movie IDs once after identity confirmation."""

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


class EnrichMoviesUseCase:
    """Enrich movies once after identity confirmation, one at a time."""

    @dataclass(frozen=True, slots=True)
    class MovieInput:
        """A stored movie, with its TMDB ID when matching just confirmed one."""

        movie_id: str
        tmdb_id: str | None = None

        def __post_init__(self) -> None:
            if not isinstance(self.movie_id, str):
                raise TypeError("movie_id must be a string")
            if not self.movie_id.strip():
                raise ValueError("Movie ID must not be blank")
            if self.tmdb_id is not None and not isinstance(self.tmdb_id, str):
                raise TypeError("tmdb_id must be a string")

    @dataclass(frozen=True, slots=True)
    class InputData:
        movies: tuple[EnrichMoviesUseCase.MovieInput, ...]

        def __post_init__(self) -> None:
            if not isinstance(self.movies, tuple):
                raise TypeError("movies must be a tuple")
            for movie in self.movies:
                if not isinstance(movie, EnrichMoviesUseCase.MovieInput):
                    raise TypeError("movies must only contain MovieInput")

    @dataclass(frozen=True, slots=True)
    class OutputData:
        enriched_ids: tuple[str, ...]
        not_enriched_ids: tuple[str, ...]

    @dataclass(frozen=True, slots=True)
    class MovieResult:
        """What happened to one movie."""

        movie_id: str
        status: Literal["enriched", "unchanged", "not_enriched"]

    def __init__(
        self,
        movie_repository: MovieMetadataRepository,
        metadata_repository: MetadataRepository,
        clock: Callable[[], datetime],
    ) -> None:
        """Inject persistence, provider facts and the successful-write clock."""
        self._movies = movie_repository
        self._metadata = metadata_repository
        self._clock = clock

    async def execute(self, input_data: InputData) -> OutputData:
        """Enrich every movie with a known identity.

        Unexpected dependency errors propagate and stop enrichment.

        Args:
            input_data: The movies to enrich.

        Returns:
            The IDs enriched, and the IDs skipped for missing or invalid metadata.
            A movie with no known identity is in neither.

        Raises:
            MetadataFailure: If metadata retrieval fails for any reason other
                than missing or invalid data.
            MovieWorkflowConflictError: If the stored identity conflicts, or a
                title write conflict cannot be resolved by appending the
                release year.
            ValueError: If the clock returns a timestamp without a timezone.
        """
        results = [
            await self._enrich_one(movie.movie_id, movie.tmdb_id)
            for movie in input_data.movies
        ]
        logger.info("Enrichment finished for %d movies", len(results))
        return self._build_output(results)

    async def _enrich_one(self, movie_id: str, tmdb_id: str | None) -> MovieResult:
        """Enrich one movie, skipping only missing or invalid metadata."""
        try:
            return await self._enrich_known(movie_id, tmdb_id)
        except (MetadataNotFoundError, MetadataInvalidDataError) as error:
            logger.warning("Movie %s not enriched: %s", movie_id, type(error).__name__)
            return self.MovieResult(movie_id, "not_enriched")

    async def _enrich_known(self, movie_id: str, tmdb_id: str | None) -> MovieResult:
        """Enrich one movie. A movie with no known identity is left as it is."""
        known_tmdb_id = await self._find_known_tmdb_id(movie_id, tmdb_id)
        if known_tmdb_id is None:
            return self.MovieResult(movie_id, "unchanged")
        return await self._enrich(movie_id, known_tmdb_id)

    async def _find_known_tmdb_id(
        self, movie_id: str, tmdb_id: str | None
    ) -> str | None:
        """Return the identity from matching, or the one already stored."""
        if tmdb_id is not None:
            return tmdb_id
        snapshot = await self._movies.get(movie_id)
        return None if snapshot is None else snapshot.tmdb_id

    async def _enrich(self, movie_id: str, tmdb_id: str) -> MovieResult:
        """Write selected provider facts once, unless the movie is enriched."""
        snapshot = await self._require_snapshot(movie_id)
        self._require_same_identity(snapshot, tmdb_id)
        if self._is_enriched(snapshot):
            return self.MovieResult(movie_id, "unchanged")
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

    @staticmethod
    def _is_enriched(snapshot: MovieMetadataRepository.Snapshot) -> bool:
        # A null vote count means the score backfill has not run yet.
        return (
            snapshot.metadata_enriched_at is not None
            and snapshot.values.tmdb_vote_count is not None
        )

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
    def _build_output(results: list[MovieResult]) -> OutputData:
        """Keep the IDs that were enriched and the IDs left not enriched."""
        return EnrichMoviesUseCase.OutputData(
            enriched_ids=tuple(
                result.movie_id for result in results if result.status == "enriched"
            ),
            not_enriched_ids=tuple(
                result.movie_id for result in results if result.status == "not_enriched"
            ),
        )
