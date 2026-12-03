"""Tests for CineplexAdapter."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import NonCallableMagicMock, create_autospec

import pytest

from marquise.application.sources import MovieEnrichmentData
from marquise.domain.entities import Cinema
from marquise.domain.value_objects import CinemaId
from marquise.interface_adapters.gateways.cineplex_scraper import CineplexScraper
from marquise.interface_adapters.sources.cineplex import (
    CineplexAdapter,
)


@pytest.fixture
def sample_cinema() -> Cinema:
    """Provide a known Cineplex cinema."""
    return Cinema(
        id=CinemaId(value="cin-9406"),
        name="Cinéma Banque Scotia Montréal",
    )


@pytest.fixture
def unknown_cinema() -> Cinema:
    """Provide a cinema not in the Cineplex mapping."""
    return Cinema(
        id=CinemaId(value="cin-unknown"),
        name="Unknown Cinema",
    )


@pytest.fixture
def mock_source() -> NonCallableMagicMock:
    """Provide a mocked CineplexSource."""
    return create_autospec(CineplexScraper, instance=True)


@pytest.mark.asyncio
async def test_fetch_showtimes_maps_cinema_to_location_id(
    sample_cinema: Cinema,
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify correct location_id is passed to the source."""
    start = datetime(2026, 6, 7, tzinfo=UTC)
    end = datetime(2026, 6, 7, 23, 59, 59, tzinfo=UTC)
    mock_source.fetch_showtimes.return_value = []

    adapter = CineplexAdapter(mock_source)
    result = await adapter.fetch_showtimes(sample_cinema, start, end)

    assert result == []
    mock_source.fetch_showtimes.assert_awaited_once_with(
        location_id=9406,
        start_date=start,
        end_date=end,
    )


@pytest.mark.asyncio
async def test_fetch_showtimes_maps_scotiabank_alias_to_same_location_id(
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify the English 'Scotiabank Cinema Montreal' name resolves too."""
    start = datetime(2026, 6, 7, tzinfo=UTC)
    end = datetime(2026, 6, 7, 23, 59, 59, tzinfo=UTC)
    mock_source.fetch_showtimes.return_value = []
    cinema = Cinema(id=CinemaId(value="cin-9406"), name="Scotiabank Cinema Montreal")

    adapter = CineplexAdapter(mock_source)
    result = await adapter.fetch_showtimes(cinema, start, end)

    assert result == []
    mock_source.fetch_showtimes.assert_awaited_once_with(
        location_id=9406,
        start_date=start,
        end_date=end,
    )


@pytest.mark.asyncio
async def test_fetch_showtimes_maps_royalmount_to_location_id(
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify 'Cinéma Cineplex Royalmount' resolves to location_id 9121."""
    start = datetime(2026, 6, 7, tzinfo=UTC)
    end = datetime(2026, 6, 7, 23, 59, 59, tzinfo=UTC)
    mock_source.fetch_showtimes.return_value = []
    cinema = Cinema(id=CinemaId(value="cin-9121"), name="Cinéma Cineplex Royalmount")

    adapter = CineplexAdapter(mock_source)
    result = await adapter.fetch_showtimes(cinema, start, end)

    assert result == []
    mock_source.fetch_showtimes.assert_awaited_once_with(
        location_id=9121,
        start_date=start,
        end_date=end,
    )


@pytest.mark.asyncio
async def test_fetch_showtimes_dedupes_same_movie_and_showtime(
    sample_cinema: Cinema,
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify rows sharing (movie_title, showtime) collapse to one."""
    start = datetime(2026, 6, 7, tzinfo=UTC)
    end = datetime(2026, 6, 7, 23, 59, 59, tzinfo=UTC)
    mock_source.fetch_showtimes.return_value = [
        {
            "movie_title": "A Movie",
            "showtime": "2026-06-07T19:00:00+00:00",
            "external_id": "0",
        },
        {
            "movie_title": "A Movie",
            "showtime": "2026-06-07T19:00:00+00:00",
            "external_id": "0",
        },
    ]

    adapter = CineplexAdapter(mock_source)
    result = await adapter.fetch_showtimes(sample_cinema, start, end)

    assert len(result) == 1


@pytest.mark.asyncio
async def test_fetch_showtimes_dedupes_same_external_id_different_titles(
    sample_cinema: Cinema,
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify rows sharing an external_id collapse even with different titles.

    Cineplex occasionally lists the same underlying session under two
    slightly different movie titles; without this the second row would
    violate the DB's unique constraint on external_id.
    """
    start = datetime(2026, 6, 7, tzinfo=UTC)
    end = datetime(2026, 6, 7, 23, 59, 59, tzinfo=UTC)
    mock_source.fetch_showtimes.return_value = [
        {
            "movie_title": "A Movie",
            "showtime": "2026-06-07T19:00:00+00:00",
            "external_id": "486867",
        },
        {
            "movie_title": "A Movie (VOA)",
            "showtime": "2026-06-07T19:00:00+00:00",
            "external_id": "486867",
        },
    ]

    adapter = CineplexAdapter(mock_source)
    result = await adapter.fetch_showtimes(sample_cinema, start, end)

    assert len(result) == 1
    assert result[0].movie_title == "A Movie"


@pytest.mark.asyncio
async def test_fetch_showtimes_blank_title_row_still_claims_its_external_id(
    sample_cinema: Cinema,
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify a blank-title row is deduped before it is dropped.

    Given a blank-title row and a valid row sharing one session ID, the
    first row wins the dedupe and is then skipped, so neither is listed.
    """
    start = datetime(2026, 6, 7, tzinfo=UTC)
    end = datetime(2026, 6, 7, 23, 59, 59, tzinfo=UTC)
    mock_source.fetch_showtimes.return_value = [
        {
            "movie_title": "  ",
            "showtime": "2026-06-07T19:00:00+00:00",
            "external_id": "486867",
        },
        {
            "movie_title": "A Movie",
            "showtime": "2026-06-07T19:00:00+00:00",
            "external_id": "486867",
        },
    ]

    adapter = CineplexAdapter(mock_source)
    result = await adapter.fetch_showtimes(sample_cinema, start, end)

    assert result == []


@pytest.mark.asyncio
async def test_fetch_showtimes_keeps_equivalent_showtimes_spelled_differently(
    sample_cinema: Cinema,
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify rows without a session ID dedupe on the raw showtime string.

    Given two rows for one title whose showtime strings differ but parse to
    the same instant, both rows are listed.
    """
    start = datetime(2026, 6, 7, tzinfo=UTC)
    end = datetime(2026, 6, 7, 23, 59, 59, tzinfo=UTC)
    mock_source.fetch_showtimes.return_value = [
        {
            "movie_title": "A Movie",
            "showtime": "2026-06-07T19:00:00+00:00",
            "external_id": "0",
        },
        {
            "movie_title": "A Movie",
            "showtime": "2026-06-07T19:00:00",
            "external_id": "0",
        },
    ]

    adapter = CineplexAdapter(mock_source)
    result = await adapter.fetch_showtimes(sample_cinema, start, end)

    assert len(result) == 2


@pytest.mark.asyncio
async def test_fetch_showtimes_raises_for_unknown_cinema(
    unknown_cinema: Cinema,
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify ValueError for unmapped cinema."""
    start = datetime(2026, 6, 7, tzinfo=UTC)
    end = datetime(2026, 6, 7, 23, 59, 59, tzinfo=UTC)

    adapter = CineplexAdapter(mock_source)
    with pytest.raises(ValueError, match="No Cineplex location ID mapping"):
        await adapter.fetch_showtimes(unknown_cinema, start, end)

    mock_source.fetch_showtimes.assert_not_awaited()


@pytest.mark.asyncio
async def test_fetch_movie_detail_delegates_to_source(
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify fetch_movie_detail passes the slug to the source."""
    mock_source.fetch_movie_detail.return_value = {"description": "A movie"}

    adapter = CineplexAdapter(mock_source)
    result = await adapter.fetch_movie_detail("the-odyssey")

    assert result == MovieEnrichmentData(description="A movie")
    mock_source.fetch_movie_detail.assert_awaited_once_with(slug="the-odyssey")


@pytest.mark.asyncio
async def test_fetch_movie_detail_returns_none(
    mock_source: NonCallableMagicMock,
) -> None:
    """Verify None when source returns None."""
    mock_source.fetch_movie_detail.return_value = None

    adapter = CineplexAdapter(mock_source)
    result = await adapter.fetch_movie_detail("non-existent")

    assert result is None
