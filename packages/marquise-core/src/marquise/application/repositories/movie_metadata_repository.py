"""Stable-ID movie metadata persistence and guarded merges.

IDs at delivery boundaries are strings. tmdb_id is explicitly TMDB-only; another
provider's identity must never be assigned to it. A known identity does not
imply successful enrichment.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from marquise.application.repositories.metadata_repository import MetadataRepository


class MovieMetadataRepository(ABC):
    """Separate additive persistence port; existing repositories stay concrete."""

    @dataclass(frozen=True, slots=True, kw_only=True)
    class Values:
        """Selected usable fields; None means preserve the stored/source value."""

        title: str | None = None
        original_title: str | None = None
        description: str | None = None
        release_year: int | None = None
        directors: tuple[str, ...] | None = None
        cast: tuple[str, ...] | None = None
        duration_minutes: int | None = None
        genres: tuple[str, ...] | None = None
        origin_countries: tuple[str, ...] | None = None
        poster_url: str | None = None
        trailer_url: str | None = None
        rating: str | None = None
        tmdb_rating: float | None = None
        tmdb_vote_count: int | None = None

    @dataclass(frozen=True, slots=True)
    class Snapshot:
        """Stable movie state for enrichment and guarded merges.

        revision is opaque and changes for every metadata/reference change.
        Persistence must also recheck references and collisions atomically at merge.
        """

        movie_id: str
        revision: str
        values: MovieMetadataRepository.Values
        tmdb_id: str | None = None
        metadata_enriched_at: datetime | None = None
        screening_ids: tuple[str, ...] = ()
        unresolved_references: tuple[str, ...] = ()

    @dataclass(frozen=True, slots=True)
    class MergeRequest:
        """Targeted merge proposal. Apply requires the exact approved snapshot."""

        survivor_id: str
        duplicate_ids: tuple[str, ...]
        approved_snapshot: tuple[MovieMetadataRepository.Snapshot, ...] | None = None
        approved_identity: MetadataRepository.ProviderIdentity | None = None

        def __post_init__(self) -> None:
            """Require distinct nonempty targets; absence of approval means dry run."""
            ids = (self.survivor_id, *self.duplicate_ids)
            if not self.duplicate_ids or any(not value.strip() for value in ids):
                raise ValueError("Merge requires a survivor and duplicates")
            if len(set(ids)) != len(ids):
                raise ValueError("Merge IDs must be distinct")
            if self.approved_snapshot is not None and {
                item.movie_id for item in self.approved_snapshot
            } != set(ids):
                raise ValueError("Approval must cover exactly the targeted movies")

    @dataclass(frozen=True, slots=True)
    class MergeResult:
        """Dry-run snapshots or atomic applied result; blocked merges change nothing."""

        status: Literal["preview", "applied", "blocked"]
        snapshots: tuple[MovieMetadataRepository.Snapshot, ...]
        moved_screening_ids: tuple[str, ...] = ()
        blockers: tuple[str, ...] = ()
        confirmed_identity: MetadataRepository.ProviderIdentity | None = None

    @abstractmethod
    async def get(self, movie_id: str) -> MovieMetadataRepository.Snapshot | None:
        """Read a stable-ID snapshot, or None when missing."""
        ...

    @abstractmethod
    async def find_by_tmdb_id(
        self, tmdb_id: str
    ) -> MovieMetadataRepository.Snapshot | None:
        """Read the explicitly TMDB-linked movie, without generic ID storage."""
        ...

    @abstractmethod
    async def list_tmdb_movies(self) -> tuple[MovieMetadataRepository.Snapshot, ...]:
        """Return confirmed TMDB movies in stable movie-ID order."""
        ...

    @abstractmethod
    async def update_metadata(
        self,
        expected: MovieMetadataRepository.Snapshot,
        values: MovieMetadataRepository.Values,
        tmdb_id: str,
        enriched_at: datetime,
    ) -> MovieMetadataRepository.Snapshot:
        """Atomically patch usable fields and stamp successful enrichment.

        Keep movie/screening IDs and source screening fields unchanged. Reject
        stale revision or conflicting TMDB identity with MovieWorkflowConflictError.
        Never stamp failures, and never clear fields for None patch values.
        """
        ...

    @abstractmethod
    async def merge(
        self, request: MovieMetadataRepository.MergeRequest
    ) -> MovieMetadataRepository.MergeResult:
        """Preview without writes, or atomically apply the approved snapshot.

        Recheck all snapshots, collisions and unresolved references. Keep an
        existing TMDB-linked survivor. Move screenings preserving IDs; delete
        duplicates only after all references are moved. Blocked/stale requests
        change nothing and return blocked with reasons, including missing IDs.
        """
        ...
