"""Movie-first read port for screening cards, daily volume and cinema movies."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime

from marquise.application.page import Page
from marquise.application.readers.screening_reader import ScreeningReader
from marquise.domain.value_objects import HourFilter


class ScreeningMovieReader(ABC):
    """Read screenings by movie or by day, or one cinema's distinct movies."""

    @dataclass(frozen=True, slots=True)
    class SearchRequest:
        """All bounds and filters for one movie-first page."""

        start: datetime
        end: datetime | None
        now: datetime
        page: int
        size: int
        title: str | None = None
        cinemas: tuple[str, ...] = ()
        languages: tuple[str, ...] = ()
        hours: HourFilter | None = None
        excluded_cinemas: tuple[str, ...] = ()

    @dataclass(frozen=True, slots=True)
    class DayCountRequest:
        """The listing's bounds and filters, without pagination."""

        start: datetime
        end: datetime
        now: datetime
        title: str | None = None
        cinemas: tuple[str, ...] = ()
        languages: tuple[str, ...] = ()
        hours: HourFilter | None = None
        excluded_cinemas: tuple[str, ...] = ()

    @dataclass(frozen=True, slots=True)
    class DayCount:
        """Matching screening occurrences on one Montréal date."""

        date: date
        screenings: int

    @dataclass(frozen=True, slots=True)
    class MovieData:
        """Movie metadata and up to three qualifying screenings in order."""

        id: str
        title: str
        release_year: int | None
        directors: tuple[str, ...] | None
        duration_minutes: int | None
        description: str | None
        poster_url: str | None
        screenings: tuple[ScreeningReader.ScreeningData, ...]
        tmdb_rating: float | None = None
        tmdb_vote_count: int | None = None

    @dataclass(frozen=True, slots=True)
    class CinemaMoviesRequest:
        """One cinema, inclusive showtime bounds and pagination."""

        cinema_id: str
        start: datetime
        end: datetime
        page: int
        size: int

    @dataclass(frozen=True, slots=True)
    class CinemaMovieData:
        """Metadata of one movie screening at a cinema."""

        id: str
        title: str
        release_year: int | None = None
        directors: tuple[str, ...] | None = None
        cast: tuple[str, ...] | None = None
        duration_minutes: int | None = None
        description: str | None = None
        poster_url: str | None = None
        trailer_url: str | None = None
        genres: tuple[str, ...] | None = None
        original_title: str | None = None
        rating: str | None = None
        origin_countries: tuple[str, ...] | None = None

    @abstractmethod
    async def search(self, request: SearchRequest) -> Page[MovieData]:
        """Return one movie page within inclusive bounds, strictly after now."""
        ...

    @abstractmethod
    async def count_days(self, request: DayCountRequest) -> list[DayCount]:
        """Count matching screenings per Montréal date, omitting empty dates."""
        ...

    @abstractmethod
    async def find_by_cinema(
        self, request: CinemaMoviesRequest
    ) -> Page[CinemaMovieData]:
        """Return one title-ordered page of a cinema's distinct movies, plus the total.

        A movie qualifies when it has a screening at the cinema within the
        inclusive bounds.
        """
        ...
