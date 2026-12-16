"""Validation contracts for metadata facts."""

import pytest

from marquise.application.exceptions import MetadataRateLimitedError
from marquise.application.repositories.metadata_repository import MetadataRepository


def test_partial_batch_preserves_facts() -> None:
    """A failed later page retains ordered earlier facts but cannot be complete."""
    failure = MetadataRateLimitedError("Later page failed")
    assert MetadataRepository.MetadataBatch(("first",), False, failure).items == (
        "first",
    )
    with pytest.raises(ValueError, match="incomplete"):
        MetadataRepository.MetadataBatch(failure=failure)


@pytest.mark.parametrize("provider,identifier", [("", "1"), ("tmdb", " ")])
def test_identity_scope_required(provider: str, identifier: str) -> None:
    """Opaque IDs cannot lose the provider label."""
    with pytest.raises(ValueError, match="nonempty"):
        MetadataRepository.ProviderIdentity(provider, identifier)
