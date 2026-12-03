"""Tests for OutremontAdapter."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import NonCallableMagicMock, create_autospec

import pytest

from marquise.application.sources import MovieEnrichmentData
from marquise.domain.entities import Cinema
from marquise.domain.value_objects import CinemaId
from marquise.interface_adapters.gateways.outremont_scraper import OutremontScraper
from marquise.interface_adapters.sources.outremont import (
    OutremontAdapter,
)


@pytest.fixture
def sample_cinema() -> Cinema:
    """Provide the Théâtre Outremont cinema."""
    return Cinema(
        id=CinemaId(value="cin-outremont"),
        name="Théâtre Outremont",
    )


@pytest.fixture
def mock_source() -> NonCallableMagicMock:
    """Provide a mocked OutremontSource."""
    return create_autospec(OutremontScraper, instance=True)


@pytest.mark.asyncio
async def test_fetch_showtimes_delegates_to_source(
    sample_cinema: Cinema,
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify start/end dates pass through untouched (no cinema-name mapping)."""
    start = datetime(2026, 7, 20, tzinfo=UTC)
    end = datetime(2026, 9, 28, tzinfo=UTC)
    mock_source.fetch_showtimes.return_value = []

    adapter = OutremontAdapter(mock_source)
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
    identifier = "https://theatreoutremont.tuxedobillet.com/web/cine-outremont-hamnet"
    mock_source.fetch_movie_detail.return_value = {"poster_url": "https://img/x.jpg"}

    adapter = OutremontAdapter(mock_source)
    result = await adapter.fetch_movie_detail(identifier)

    assert result == MovieEnrichmentData(poster_url="https://img/x.jpg")
    mock_source.fetch_movie_detail.assert_awaited_once_with(identifier=identifier)


@pytest.mark.asyncio
async def test_fetch_movie_detail_returns_none(
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify None passes through when the source finds no enrichment data."""
    mock_source.fetch_movie_detail.return_value = None

    adapter = OutremontAdapter(mock_source)
    result = await adapter.fetch_movie_detail(
        "https://theatreoutremont.tuxedobillet.com/web/unknown"
    )

    assert result is None
