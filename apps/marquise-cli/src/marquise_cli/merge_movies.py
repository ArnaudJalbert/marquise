"""Thin targeted merge handlers using explicit approval evidence."""

import json
from dataclasses import asdict
from datetime import datetime

from marquise import (
    MergeMoviesUseCase,
    MetadataRepository,
    MovieMetadataRepository,
)


def format_merge(
    result: MovieMetadataRepository.MergeResult,
    survivor_id: str,
    duplicate_ids: tuple[str, ...],
) -> str:
    """Render exact approval evidence, references, screening IDs and counts."""
    data = asdict(result)
    data["survivor_id"] = survivor_id
    data["duplicate_ids"] = duplicate_ids
    data["screening_counts"] = {
        snap.movie_id: len(snap.screening_ids) for snap in result.snapshots
    }
    return json.dumps(data, default=lambda value: value.isoformat(), indent=2)


async def dry_run_merge(
    executor: MergeMoviesUseCase, survivor_id: str, duplicate_ids: tuple[str, ...]
) -> MovieMetadataRepository.MergeResult:
    """Request a read-only preview for exactly these targets."""
    return await executor.execute(
        MovieMetadataRepository.MergeRequest(survivor_id, duplicate_ids)
    )


def _read_snapshot(data: dict) -> MovieMetadataRepository.Snapshot:
    values = dict(data["values"])
    for name in ("directors", "cast", "genres", "origin_countries"):
        if values.get(name) is not None:
            values[name] = tuple(values[name])
    return MovieMetadataRepository.Snapshot(
        movie_id=data["movie_id"],
        revision=data["revision"],
        values=MovieMetadataRepository.Values(**values),
        tmdb_id=data["tmdb_id"],
        metadata_enriched_at=(
            datetime.fromisoformat(data["metadata_enriched_at"])
            if data["metadata_enriched_at"]
            else None
        ),
        screening_ids=tuple(data["screening_ids"]),
        unresolved_references=tuple(data["unresolved_references"]),
    )


async def apply_merge(
    executor: MergeMoviesUseCase,
    survivor_id: str,
    duplicate_ids: tuple[str, ...],
    approved_preview: str,
) -> MovieMetadataRepository.MergeResult:
    """Apply an explicitly supplied preview, never generate implicit approval."""
    data = json.loads(approved_preview)
    if (
        data["status"] != "preview"
        or data["blockers"]
        or data["survivor_id"] != survivor_id
        or data["duplicate_ids"] != list(duplicate_ids)
        or not data.get("confirmed_identity")
    ):
        raise ValueError("Approval requires an unblocked dry-run preview")
    snapshots = tuple(_read_snapshot(item) for item in data["snapshots"])
    identity = MetadataRepository.ProviderIdentity(**data["confirmed_identity"])
    return await executor.execute(
        MovieMetadataRepository.MergeRequest(
            survivor_id, duplicate_ids, snapshots, identity
        )
    )
