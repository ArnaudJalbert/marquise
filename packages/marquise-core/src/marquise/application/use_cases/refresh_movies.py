"""Explicitly refresh confirmed movies using the initial enrichment policy."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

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
    enrich_movie,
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
                enrichment = await enrich_movie(
                    EnrichmentRequest(
                        snapshot.movie_id,
                        MetadataRepository.ProviderIdentity("tmdb", snapshot.tmdb_id),
                    ),
                    self._movies,
                    self._metadata,
                    self._clock,
                    refresh=True,
                )
                result = self.MovieResult(
                    enrichment.movie_id, enrichment.status, enrichment.failure
                )
            except Exception as error:
                result = self._not_enriched(snapshot.movie_id, error)
            results.append(result)
        return self.OutputData(tuple(results))

    @staticmethod
    def _not_enriched(
        movie_id: str, failure: Exception
    ) -> RefreshMoviesUseCase.MovieResult:
        """List one movie as not enriched; it never stops the refresh."""
        logger.warning("Movie %s not enriched: %s", movie_id, type(failure).__name__)
        return RefreshMoviesUseCase.MovieResult(movie_id, "not_enriched", failure)
