"""Tests for ListRegistrySourcesQuery."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.queries.list_registry_sources import (
    ListRegistrySourcesQuery,
)
from marquise.application.sources import SourceRegistry


@pytest.fixture
def registry() -> SourceRegistry:
    return create_autospec(SourceRegistry, instance=True)


@pytest.fixture
def query(registry: SourceRegistry) -> ListRegistrySourcesQuery:
    return ListRegistrySourcesQuery(registry=registry)


@pytest.mark.asyncio
async def test_list_registry_sources_returns_names_sorted(
    query: ListRegistrySourcesQuery, registry: SourceRegistry
) -> None:
    """Every registry name comes back as a source entry, sorted by name."""
    registry.list_available.return_value = ["cineplex", "cinemacinema"]

    response = await query.execute(query.InputData())

    assert response.sources == [
        query.SourceEntry(name="cinemacinema"),
        query.SourceEntry(name="cineplex"),
    ]


@pytest.mark.asyncio
async def test_list_registry_sources_returns_empty_list(
    query: ListRegistrySourcesQuery, registry: SourceRegistry
) -> None:
    """An empty registry gives an empty list."""
    registry.list_available.return_value = []

    response = await query.execute(query.InputData())

    assert response.sources == []


@pytest.mark.asyncio
@pytest.mark.parametrize("blank_name", ["", "   "])
async def test_list_registry_sources_rejects_blank_name(
    query: ListRegistrySourcesQuery, registry: SourceRegistry, blank_name: str
) -> None:
    """A blank registry name raises instead of becoming a source entry."""
    registry.list_available.return_value = ["cineplex", blank_name]

    with pytest.raises(ValueError, match="name must not be empty"):
        await query.execute(query.InputData())
