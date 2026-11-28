"""Validation contracts for guarded movie merge requests."""

import pytest

from marquise.application.repositories.movie_metadata_repository import (
    MovieMetadataRepository,
)


def test_merge_requires_targeted_snapshot() -> None:
    """A dry run has no approval and an apply request covers the exact targets."""
    keep = MovieMetadataRepository.Snapshot(
        "keep", "v1", MovieMetadataRepository.Values(), "7340"
    )
    other = MovieMetadataRepository.Snapshot(
        "other", "v2", MovieMetadataRepository.Values()
    )
    assert (
        MovieMetadataRepository.MergeRequest("keep", ("other",)).approved_snapshot
        is None
    )
    approved = MovieMetadataRepository.MergeRequest("keep", ("other",), (keep, other))
    assert approved.approved_snapshot == (keep, other)
    for duplicates in [(), ("keep",), ("other", "other")]:
        with pytest.raises(ValueError):
            MovieMetadataRepository.MergeRequest("keep", duplicates)
    with pytest.raises(ValueError, match="exactly"):
        MovieMetadataRepository.MergeRequest("keep", ("other",), (keep,))
