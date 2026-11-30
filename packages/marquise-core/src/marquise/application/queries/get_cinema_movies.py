"""Get a cinema's distinct movies within a date range query."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from marquise.application.exceptions import CinemaNotFoundError
from marquise.application.readers import CinemaReader
from marquise.application.readers.screening_movie_reader import ScreeningMovieReader

logger = logging.getLogger(__name__)


class GetCinemaMoviesQuery:
    """Query the distinct movies screening at a cinema."""

    @dataclass(frozen=True, slots=True)
    class InputData:
        """Input data for fetching a cinema's distinct movies.

        Attributes:
            cinema_id: The cinema to fetch movies for.
            start_date: Timezone-aware start of the range (inclusive).
            end_date: Timezone-aware end of the range (inclusive).
            page: Page number (1-based).
            size: Max number of movies per page.
        """

        cinema_id: str
        start_date: datetime
        end_date: datetime
        page: int
        size: int

        def __post_init__(self) -> None:
            """Validate input data.

            Raises:
                ValueError: If cinema_id is empty, either date is naive, the
                    range is inverted, size is not positive,
                    or page is less than 1.
            """
            if not self.cinema_id.strip():
                raise ValueError("cinema_id must not be empty")
            self._validate_date_range()
            if self.size < 1:
                raise ValueError("size must be positive")
            if self.page < 1:
                raise ValueError("page must be at least 1")

        def _validate_date_range(self) -> None:
            if self.start_date.utcoffset() is None:
                raise ValueError("start_date must be timezone-aware")
            if self.end_date.utcoffset() is None:
                raise ValueError("end_date must be timezone-aware")
            if self.start_date > self.end_date:
                raise ValueError("start_date must not be after end_date")

    @dataclass(frozen=True, slots=True)
    class MovieData:
        """A single movie's output data.

        Attributes:
            id: Unique identifier of the movie.
            title: Official title of the movie.
            release_year: Theatrical release year (optional).
            directors: Director names (optional).
            cast: Cast member names (optional).
            duration_minutes: Runtime in minutes (optional).
            description: Plot synopsis (optional).
            poster_url: URL to the poster image (optional).
            trailer_url: URL to the trailer (optional).
            genres: Genre names (optional).
            original_title: Original title (optional).
            rating: Content rating (optional).
            origin_countries: Production country names (optional).
        """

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

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """Output data containing the cinema's distinct movies.

        Attributes:
            cinema_id: The cinema's ID.
            cinema_name: The cinema's display name.
            movies: The matching page of distinct movies.
            total: Total number of distinct movies matching the cinema and
                date range, ignoring limit/offset.
        """

        cinema_id: str
        cinema_name: str
        movies: list[GetCinemaMoviesQuery.MovieData]
        total: int

    def __init__(
        self,
        cinema_reader: CinemaReader,
        screening_movie_reader: ScreeningMovieReader,
    ) -> None:
        """Initialize the query.

        Args:
            cinema_reader: A reader for cinema display data.
            screening_movie_reader: A reader for movies with screenings.
        """
        self._cinema_reader = cinema_reader
        self._screening_movie_reader = screening_movie_reader

    async def execute(self, input_data: InputData) -> OutputData:
        """List a cinema's distinct movies within the requested date range.

        Args:
            input_data: The input data with cinema ID, date range, and
                pagination parameters.

        Returns:
            The output data with the cinema, its page of distinct movies, and
            the total count.

        Raises:
            CinemaNotFoundError: If no cinema with the given ID exists.
        """
        cinema = await self._require_cinema(input_data.cinema_id)
        page = await self._screening_movie_reader.find_by_cinema(
            ScreeningMovieReader.CinemaMoviesRequest(
                cinema_id=input_data.cinema_id,
                start=input_data.start_date,
                end=input_data.end_date,
                page=input_data.page,
                size=input_data.size,
            )
        )
        movies = [self._to_movie_data(movie) for movie in page.items]
        logger.debug(
            "Listed %d of %d movies for cinema %s on page %d (size %d)",
            len(movies),
            page.total,
            cinema.id,
            input_data.page,
            input_data.size,
        )
        return self.OutputData(
            cinema_id=cinema.id,
            cinema_name=cinema.name,
            movies=movies,
            total=page.total,
        )

    async def _require_cinema(self, cinema_id: str) -> CinemaReader.CinemaData:
        cinema = await self._cinema_reader.find_by_id(cinema_id)
        if cinema is None:
            raise CinemaNotFoundError(f"A cinema with ID '{cinema_id}' was not found")
        return cinema

    @staticmethod
    def _to_movie_data(
        movie: ScreeningMovieReader.CinemaMovieData,
    ) -> GetCinemaMoviesQuery.MovieData:
        return GetCinemaMoviesQuery.MovieData(
            id=movie.id,
            title=movie.title,
            release_year=movie.release_year,
            directors=movie.directors,
            cast=movie.cast,
            duration_minutes=movie.duration_minutes,
            description=movie.description,
            poster_url=movie.poster_url,
            trailer_url=movie.trailer_url,
            genres=movie.genres,
            original_title=movie.original_title,
            rating=movie.rating,
            origin_countries=movie.origin_countries,
        )
