"""Enrich confirmed stable movie IDs once after identity confirmation."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from marquise.application.exceptions import (
    MetadataInvalidDataError,
    MetadataNotFoundError,
)
from marquise.application.repositories.metadata_repository import MetadataRepository
from marquise.application.repositories.movie_metadata_repository import (
    MovieMetadataRepository,
)
from marquise.application.use_cases.movie_enrichment import (
    EnrichmentRequest,
    EnrichmentResult,
    enrich_movie,
    not_enriched,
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

    async def _enrich_one(self, movie_id: str, tmdb_id: str | None) -> EnrichmentResult:
        """Enrich one movie, skipping only missing or invalid metadata."""
        try:
            return await self._enrich_known(movie_id, tmdb_id)
        except (MetadataNotFoundError, MetadataInvalidDataError) as error:
            return not_enriched(movie_id, error)

    async def _enrich_known(
        self, movie_id: str, tmdb_id: str | None
    ) -> EnrichmentResult:
        """Enrich one movie. A movie with no known identity is left as it is."""
        known_tmdb_id = await self._find_known_tmdb_id(movie_id, tmdb_id)
        if known_tmdb_id is None:
            return EnrichmentResult(movie_id, "unchanged")
        request = EnrichmentRequest(
            movie_id, MetadataRepository.ProviderIdentity("tmdb", known_tmdb_id)
        )
        return await enrich_movie(request, self._movies, self._metadata, self._clock)

    async def _find_known_tmdb_id(
        self, movie_id: str, tmdb_id: str | None
    ) -> str | None:
        """Return the identity from matching, or the one already stored."""
        if tmdb_id is not None:
            return tmdb_id
        snapshot = await self._movies.get(movie_id)
        return None if snapshot is None else snapshot.tmdb_id

    @staticmethod
    def _build_output(results: list[EnrichmentResult]) -> OutputData:
        """Keep the IDs that were enriched and the IDs left not enriched."""
        return EnrichMoviesUseCase.OutputData(
            enriched_ids=tuple(
                result.movie_id for result in results if result.status == "enriched"
            ),
            not_enriched_ids=tuple(
                result.movie_id for result in results if result.status == "not_enriched"
            ),
        )
