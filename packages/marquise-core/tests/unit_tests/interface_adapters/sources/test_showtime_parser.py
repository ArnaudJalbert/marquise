"""Every showtime adapter parses scraper output into typed rows."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from unittest.mock import create_autospec

import pytest

from marquise.application.sources import MovieEnrichmentData, ShowtimeRow
from marquise.domain.entities import Cinema
from marquise.domain.value_objects import CinemaId
from marquise.interface_adapters.gateways.cinemacinema_scraper import (
    CinemaCinemaScraper,
)
from marquise.interface_adapters.gateways.cinemamoderne_scraper import (
    CinemaModerneScraper,
)
from marquise.interface_adapters.gateways.cinemapublic_scraper import (
    CinemaPublicScraper,
)
from marquise.interface_adapters.gateways.cinematheque_scraper import (
    CinemathequeScraper,
)
from marquise.interface_adapters.gateways.cineplex_scraper import CineplexScraper
from marquise.interface_adapters.gateways.cinestarz_scraper import CineStarzScraper
from marquise.interface_adapters.gateways.outremont_scraper import OutremontScraper
from marquise.interface_adapters.sources.base import SourceAdapter
from marquise.interface_adapters.sources.cinemacinema import CinemaCinemaAdapter
from marquise.interface_adapters.sources.cinemamoderne import CinemaModerneAdapter
from marquise.interface_adapters.sources.cinemapublic import CinemaPublicAdapter
from marquise.interface_adapters.sources.cinematheque import CinemathequeAdapter
from marquise.interface_adapters.sources.cineplex import CineplexAdapter
from marquise.interface_adapters.sources.cinestarz import CineStarzAdapter
from marquise.interface_adapters.sources.outremont import OutremontAdapter

_ADAPTERS: list[tuple[Callable[..., SourceAdapter], type, str]] = [
    (CinemaCinemaAdapter, CinemaCinemaScraper, "Cinéma Beaubien"),
    (CinemaModerneAdapter, CinemaModerneScraper, "Cinéma Moderne"),
    (CinemaPublicAdapter, CinemaPublicScraper, "Cinéma Public"),
    (CinemathequeAdapter, CinemathequeScraper, "Cinémathèque québécoise"),
    (CineplexAdapter, CineplexScraper, "Cinéma Banque Scotia Montréal"),
    (CineStarzAdapter, CineStarzScraper, "Ciné Starz Côte-des-Neiges"),
    (OutremontAdapter, OutremontScraper, "Théâtre Outremont"),
]
_START = datetime(2026, 6, 7, tzinfo=UTC)
_END = datetime(2026, 6, 7, 23, 59, 59, tzinfo=UTC)


@pytest.mark.parametrize(("adapter_type", "scraper_type", "cinema_name"), _ADAPTERS)
@pytest.mark.asyncio
async def test_fetch_showtimes_returns_typed_rows_and_skips_incomplete_ones(
    adapter_type: Callable[..., SourceAdapter], scraper_type: type, cinema_name: str
) -> None:
    """A scraper row becomes a ShowtimeRow; rows lacking a showtime or title drop."""
    source = create_autospec(scraper_type, instance=True)
    source.fetch_showtimes.return_value = [
        {
            "movie_title": "Movie A",
            "showtime": "2026-06-07T19:30:00",
            "identifier": "movie-a",
            "external_id": "123",
            "ticket_url": "https://tickets/123",
            "room": 4,
            "language": "VOSTF",
        },
        {"movie_title": "Movie B", "showtime": "2026-06-07T9:05 PM"},
        {"movie_title": "No showtime"},
        {"movie_title": "Empty showtime", "showtime": ""},
        {"movie_title": "   ", "showtime": "2026-06-07T19:30:00"},
        {"showtime": "2026-06-07T19:30:00"},
    ]
    cinema = Cinema(id=CinemaId(value="cin-1"), name=cinema_name)

    rows = await adapter_type(source).fetch_showtimes(cinema, _START, _END)

    assert rows == [
        ShowtimeRow(
            movie_title="Movie A",
            showtime=datetime(2026, 6, 7, 19, 30, tzinfo=UTC),
            identifier="movie-a",
            external_id="123",
            ticket_url="https://tickets/123",
            room="4",
            language="VOSTF",
        ),
        ShowtimeRow(
            movie_title="Movie B",
            showtime=datetime(2026, 6, 7, 21, 5, tzinfo=UTC),
        ),
    ]


@pytest.mark.parametrize(("adapter_type", "scraper_type", "cinema_name"), _ADAPTERS)
@pytest.mark.asyncio
async def test_fetch_movie_detail_returns_typed_enrichment(
    adapter_type: Callable[..., SourceAdapter], scraper_type: type, cinema_name: str
) -> None:
    """A scraper detail dict becomes MovieEnrichmentData with tuple lists."""
    source = create_autospec(scraper_type, instance=True)
    source.fetch_movie_detail.return_value = {
        "description": "A film",
        "directors": [" Agnès Varda ", ""],
        "cast": [],
        "duration_minutes": 98,
        "release_year": 1976,
        "origin_countries": ["France"],
        "poster_url": "https://img/p.jpg",
        "trailer_url": "https://video/t",
        "genres": ["Drama"],
        "rating": "13+",
        "original_title": "Cléo de 5 à 7",
        "identity_title": "Cléo",
    }

    detail = await adapter_type(source).fetch_movie_detail("film-id")

    assert detail == MovieEnrichmentData(
        description="A film",
        directors=("Agnès Varda",),
        cast=None,
        duration_minutes=98,
        release_year=1976,
        origin_countries=("France",),
        poster_url="https://img/p.jpg",
        trailer_url="https://video/t",
        genres=("Drama",),
        rating="13+",
        original_title="Cléo de 5 à 7",
        identity_title="Cléo",
    )


@pytest.mark.parametrize("raw_detail", [None, {}])
@pytest.mark.parametrize(("adapter_type", "scraper_type", "cinema_name"), _ADAPTERS)
@pytest.mark.asyncio
async def test_fetch_movie_detail_returns_none_without_detail(
    adapter_type: Callable[..., SourceAdapter],
    scraper_type: type,
    cinema_name: str,
    raw_detail: dict[str, str] | None,
) -> None:
    """A scraper that finds no detail yields None."""
    source = create_autospec(scraper_type, instance=True)
    source.fetch_movie_detail.return_value = raw_detail

    assert await adapter_type(source).fetch_movie_detail("film-id") is None
