"""Tests for CinemathequeAdapter."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import NonCallableMagicMock, create_autospec

import pytest

from marquise.application.sources import MovieEnrichmentData
from marquise.domain.entities import Cinema
from marquise.domain.value_objects import CinemaId
from marquise.interface_adapters.gateways.cinematheque_scraper import (
    CinemathequeScraper,
)
from marquise.interface_adapters.sources.cinematheque import (
    CinemathequeAdapter,
)


@pytest.fixture
def sample_cinema() -> Cinema:
    """Provide the Cinémathèque québécoise cinema."""
    return Cinema(
        id=CinemaId(value="cin-cinematheque"),
        name="Cinémathèque québécoise",
    )


@pytest.fixture
def mock_source() -> NonCallableMagicMock:
    """Provide a mocked CinemathequeSource."""
    return create_autospec(CinemathequeScraper, instance=True)


@pytest.mark.asyncio
async def test_fetch_showtimes_delegates_to_source(
    sample_cinema: Cinema,
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify start/end dates pass through untouched (no cinema-name mapping)."""
    start = datetime(2026, 7, 9, tzinfo=UTC)
    end = datetime(2026, 8, 9, tzinfo=UTC)
    mock_source.fetch_showtimes.return_value = []

    adapter = CinemathequeAdapter(mock_source)
    result = await adapter.fetch_showtimes(sample_cinema, start, end)

    assert result == []
    mock_source.fetch_showtimes.assert_awaited_once_with(
        start_date=start,
        end_date=end,
    )


@pytest.mark.asyncio
async def test_fetch_movie_detail_delegates_to_source(
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify the identifier passes straight through to the source."""
    mock_source.fetch_movie_detail.return_value = {"description": "A film"}

    adapter = CinemathequeAdapter(mock_source)
    result = await adapter.fetch_movie_detail("2026-07-09|123")

    assert result == MovieEnrichmentData(description="A film")
    mock_source.fetch_movie_detail.assert_awaited_once_with(identifier="2026-07-09|123")


@pytest.mark.asyncio
async def test_fetch_movie_detail_returns_none(
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify None passes through when the source finds no enrichment data."""
    mock_source.fetch_movie_detail.return_value = None

    adapter = CinemathequeAdapter(mock_source)
    result = await adapter.fetch_movie_detail("2026-07-09|999")

    assert result is None
