"""Creating one movie per film."""

from unittest.mock import create_autospec

import pytest

from marquise.application.repositories import MovieRepository
from marquise.application.use_cases.create_movies import CreateMoviesCommand
from marquise.domain.entities import Movie
from marquise.domain.value_objects import MovieId

MovieInput = CreateMoviesCommand.MovieInput


@pytest.fixture
def movie_repository() -> MovieRepository:
    """A repository that saves whatever it is given."""
    movie_repository = create_autospec(MovieRepository, instance=True)
    movie_repository.create_or_reuse.side_effect = lambda movie: movie
    return movie_repository


@pytest.fixture
def command(movie_repository: MovieRepository) -> CreateMoviesCommand:
    """The command under test."""
    return CreateMoviesCommand(movie_repository)


@pytest.mark.asyncio
async def test_creates_a_movie_with_every_detail(
    command: CreateMoviesCommand, movie_repository: MovieRepository
) -> None:
    """The saved movie uses the saved title and every source detail."""
    output = await command.execute(
        command.InputData(
            (
                MovieInput(
                    "Dune (2021)",
                    "tmdb:7",
                    tmdb_id="7",
                    release_year=2021,
                    description="Sand",
                    directors=("Denis Villeneuve",),
                    cast=("Zendaya",),
                    duration_minutes=155,
                    poster_url="https://posters/dune.jpg",
                    trailer_url="https://trailers/dune",
                    genres=("Science Fiction",),
                    original_title="Dune",
                    rating="13+",
                    origin_countries=("US",),
                ),
            )
        )
    )

    saved_movie = movie_repository.create_or_reuse.await_args.args[0]
    assert saved_movie.title == "Dune (2021)"
    assert saved_movie.tmdb_id == "7"
    assert saved_movie.release_year == 2021
    assert saved_movie.description == "Sand"
    assert saved_movie.directors == ("Denis Villeneuve",)
    assert saved_movie.cast == ("Zendaya",)
    assert saved_movie.duration_minutes == 155
    assert saved_movie.poster_url == "https://posters/dune.jpg"
    assert saved_movie.trailer_url == "https://trailers/dune"
    assert saved_movie.genres == ("Science Fiction",)
    assert saved_movie.original_title == "Dune"
    assert saved_movie.rating == "13+"
    assert saved_movie.origin_countries == ("US",)
    assert output.movie_ids == (saved_movie.id.value,)


@pytest.mark.asyncio
async def test_returns_the_reused_movie_id(
    command: CreateMoviesCommand, movie_repository: MovieRepository
) -> None:
    """A film already stored returns the stored ID, not the new one."""
    movie_repository.create_or_reuse.side_effect = None
    movie_repository.create_or_reuse.return_value = Movie(
        id=MovieId(value="stored-id"), title="Dune", tmdb_id="7"
    )

    output = await command.execute(
        command.InputData((MovieInput("Dune", "tmdb:7", tmdb_id="7"),))
    )

    assert output.movie_ids == ("stored-id",)


@pytest.mark.asyncio
async def test_sources_sharing_a_key_create_one_movie(
    command: CreateMoviesCommand, movie_repository: MovieRepository
) -> None:
    """Two source movies of one film create it once, and return one ID."""
    output = await command.execute(
        command.InputData(
            (
                MovieInput("Doomsday", "tmdb:7", tmdb_id="7"),
                MovieInput("Docteur Doom", "tmdb:7", tmdb_id="7"),
            )
        )
    )

    movie_repository.create_or_reuse.assert_awaited_once()
    assert len(output.movie_ids) == 1


@pytest.mark.asyncio
async def test_each_key_creates_its_own_movie(
    command: CreateMoviesCommand, movie_repository: MovieRepository
) -> None:
    """Different films each get a movie and an ID."""
    output = await command.execute(
        command.InputData(
            (
                MovieInput("Dune", "tmdb:7", tmdb_id="7"),
                MovieInput("Fjord", "title:fjord"),
            )
        )
    )

    saved_titles = {
        call.args[0].title for call in movie_repository.create_or_reuse.await_args_list
    }
    assert saved_titles == {"Dune", "Fjord"}
    assert len(output.movie_ids) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("matched_first", [True, False])
async def test_the_movie_with_an_identity_wins_its_key(
    command: CreateMoviesCommand,
    movie_repository: MovieRepository,
    matched_first: bool,
) -> None:
    """Whatever the order, the created movie carries the TMDB identity."""
    matched = MovieInput("Fjord", "tmdb:7", tmdb_id="7")
    unmatched = MovieInput("Fjord (VOSTA)", "tmdb:7")
    pair = (matched, unmatched) if matched_first else (unmatched, matched)

    await command.execute(command.InputData(pair))

    assert movie_repository.create_or_reuse.await_args.args[0].tmdb_id == "7"


@pytest.mark.asyncio
async def test_first_unmatched_movie_wins_its_key(
    command: CreateMoviesCommand, movie_repository: MovieRepository
) -> None:
    """Among movies without an identity, the first one is created."""
    await command.execute(
        command.InputData(
            (
                MovieInput("First", "title:same"),
                MovieInput("Second", "title:same"),
            )
        )
    )

    assert movie_repository.create_or_reuse.await_args.args[0].title == "First"


@pytest.mark.asyncio
async def test_invalid_duplicate_stops_before_saving(
    command: CreateMoviesCommand, movie_repository: MovieRepository
) -> None:
    """Every source movie is checked, even one its key would drop."""
    with pytest.raises(ValueError, match="duration"):
        await command.execute(
            command.InputData(
                (
                    MovieInput("Fjord", "tmdb:7", tmdb_id="7"),
                    MovieInput("Fjord (VOSTA)", "tmdb:7", duration_minutes=0),
                )
            )
        )

    movie_repository.create_or_reuse.assert_not_awaited()


@pytest.mark.asyncio
async def test_repository_failure_propagates(
    command: CreateMoviesCommand, movie_repository: MovieRepository
) -> None:
    """A storage failure raises instead of returning a partial result."""
    movie_repository.create_or_reuse.side_effect = ConnectionError("offline")

    with pytest.raises(ConnectionError):
        await command.execute(command.InputData((MovieInput("Dune", "tmdb:7"),)))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "fields",
    [
        {"saved_title": 1, "key": "title:film"},
        {"saved_title": "Film", "key": 1},
        {"saved_title": "Film", "key": "k", "tmdb_id": 7},
        {"saved_title": "Film", "key": "k", "directors": ["One"]},
        {"saved_title": "Film", "key": "k", "release_year": "2026"},
    ],
)
async def test_rejects_a_movie_with_wrong_types(
    command: CreateMoviesCommand, movie_repository: MovieRepository, fields: dict
) -> None:
    """Input is the one place types are checked, before anything is saved."""
    with pytest.raises(TypeError):
        await command.execute(command.InputData((MovieInput(**fields),)))

    movie_repository.create_or_reuse.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("movies", [["Film"], ("Film",)])
async def test_rejects_a_batch_with_wrong_types(
    command: CreateMoviesCommand, movie_repository: MovieRepository, movies: object
) -> None:
    """The batch must be a tuple of movie inputs."""
    with pytest.raises(TypeError):
        await command.execute(command.InputData(movies=movies))

    movie_repository.create_or_reuse.assert_not_awaited()
