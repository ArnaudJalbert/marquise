"""List movies query."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from marquise.application.exceptions import TooManyMovieIdsError
from marquise.application.page import Page, calculate_page_offset
from marquise.application.readers import MovieReader

logger = logging.getLogger(__name__)

MAX_MOVIE_IDS = 100


class ListMoviesQuery:
    """Query movies, optionally filtered by title or fetched in bulk by IDs."""

    @dataclass(frozen=True, slots=True)
    class InputData:
        """Input data for listing movies.

        Attributes:
            title: Optional title filter (substring, case-insensitive). May
                be combined with ids, in which case both filters apply (AND).
            ids: Optional list of movie IDs to fetch in bulk. May be
                combined with title. At most MAX_MOVIE_IDS ids, and the
                count must not exceed size.
            page: Page number (1-based). Must be 1 when ids is provided.
            size: Max number of items per page.
        """

        page: int
        size: int
        title: str | None = None
        ids: tuple[str, ...] | None = None

        def __post_init__(self) -> None:
            """Validate input data.

            Raises:
                ValueError: If title is provided but empty or whitespace-only,
                    if size is not positive, if page is less than 1, or if
                    ids is invalid.
                TooManyMovieIdsError: If more than MAX_MOVIE_IDS ids are
                    requested.
            """
            if self.title is not None and not self.title.strip():
                raise ValueError("title must not be empty when provided")
            if self.size < 1:
                raise ValueError("size must be positive")
            if self.page < 1:
                raise ValueError("page must be at least 1")
            if self.ids is not None:
                self._validate_ids(self.ids)

        def _validate_ids(self, ids: tuple[str, ...]) -> None:
            """Validate a bulk ID lookup.

            Raises:
                ValueError: If an id is empty or whitespace-only, if ids is
                    empty, if its count exceeds size, or if page is not 1.
                TooManyMovieIdsError: If more than MAX_MOVIE_IDS ids are
                    requested.
            """
            self._validate_id_count(ids)
            if self.page != 1:
                raise ValueError("page must be 1 when ids is provided")
            if any(not movie_id.strip() for movie_id in ids):
                raise ValueError("ids must not contain an empty id")

        def _validate_id_count(self, ids: tuple[str, ...]) -> None:
            if len(ids) == 0:
                raise ValueError("ids must not be empty when provided")
            if len(ids) > MAX_MOVIE_IDS:
                raise TooManyMovieIdsError(
                    f"At most {MAX_MOVIE_IDS} ids may be requested at"
                    f" once, got {len(ids)}"
                )
            if len(ids) > self.size:
                raise ValueError("ids count must not exceed size")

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
            tmdb_rating: TMDB user score out of ten (optional).
            tmdb_vote_count: Number of TMDB user votes (optional).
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
        tmdb_rating: float | None = None
        tmdb_vote_count: int | None = None

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """Output data containing the list of movies.

        Attributes:
            movies: The page of matching movies.
            total: Total number of movies matching the filter, ignoring
                limit/offset.
        """

        movies: list[ListMoviesQuery.MovieData]
        total: int

    def __init__(self, movie_reader: MovieReader) -> None:
        """Initialize the query.

        Args:
            movie_reader: A reader for movie display data.
        """
        self._movie_reader = movie_reader

    async def execute(self, input_data: InputData) -> OutputData:
        """List movies, optionally filtered by title/ids and paginated.

        Args:
            input_data: The input data containing optional title or ids filter
                and pagination parameters.

        Returns:
            The output data containing the matching page of movies and the
            total count.
        """
        if input_data.ids is not None:
            return await self._list_by_ids(input_data.ids, input_data.title)
        return await self._search(input_data)

    async def _list_by_ids(
        self, movie_ids: tuple[str, ...], title: str | None
    ) -> OutputData:
        movies = await self._movie_reader.find_by_ids(list(movie_ids))
        if title is not None:
            needle = title.lower()
            movies = [movie for movie in movies if needle in movie.title.lower()]
        logger.debug("Listed %d movies by id", len(movies))
        movie_data = [self._to_movie_data(movie) for movie in movies]
        return self.OutputData(movies=movie_data, total=len(movie_data))

    async def _search(self, input_data: InputData) -> OutputData:
        page = await self._movie_reader.search(
            title_filter=input_data.title,
            limit=input_data.size,
            offset=calculate_page_offset(input_data.page, input_data.size),
        )
        self._log_search(input_data, page)
        movies = [self._to_movie_data(movie) for movie in page.items]
        return self.OutputData(movies=movies, total=page.total)

    @staticmethod
    def _log_search(
        input_data: ListMoviesQuery.InputData, page: Page[MovieReader.MovieData]
    ) -> None:
        logger.debug(
            "Listed %d of %d movies on page %d (size %d, title filter: %s)",
            len(page.items),
            page.total,
            input_data.page,
            input_data.size,
            input_data.title is not None,
        )

    @staticmethod
    def _to_movie_data(movie: MovieReader.MovieData) -> ListMoviesQuery.MovieData:
        return ListMoviesQuery.MovieData(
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
            tmdb_rating=movie.tmdb_rating,
            tmdb_vote_count=movie.tmdb_vote_count,
        )
