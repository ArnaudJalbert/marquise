"""Creating, updating, moving and skipping screenings in a batch."""

from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions.screening import (
    ScreeningImportRetryExhaustedError,
    ScreeningWriteConflictError,
)
from marquise.application.repositories import ScreeningRepository
from marquise.application.use_cases.create_screenings import CreateScreeningsCommand
from marquise.domain.entities import Cinema, Movie, Screening
from marquise.domain.value_objects import CinemaId, MovieId, ScreeningId, Showtime

ScreeningInput = CreateScreeningsCommand.ScreeningInput
Outcome = CreateScreeningsCommand.ScreeningOutcome
SHOWTIME = datetime(2026, 10, 7, 17, tzinfo=UTC)
MOVED = datetime(2026, 10, 7, 19, tzinfo=UTC)


def _input(**changes: object) -> ScreeningInput:
    fields: dict = {
        "movie_id": "movie",
        "movie_title": "Film",
        "cinema_id": "cin",
        "cinema_name": "Cinema",
        "showtime": SHOWTIME,
        "external_id": "native",
        "source_name": "cineplex",
    }
    return ScreeningInput(**(fields | changes))


def _stored(**changes: object) -> Screening:
    stored = Screening(
        id=ScreeningId("stored"),
        movie=Movie(id=MovieId("movie"), title="Film"),
        cinema=Cinema(id=CinemaId("cin"), name="Cinema"),
        showtime=Showtime(SHOWTIME),
        external_id="native",
        source_name="cineplex",
        ticket_url="https://old",
        room="old",
        language="VF",
    )
    return replace(stored, **changes)


@pytest.fixture
def screening_repository() -> ScreeningRepository:
    """A repository with no stored screenings that commits what it is given."""
    screening_repository = create_autospec(ScreeningRepository, instance=True)
    screening_repository.read_import_candidates.return_value = ()
    screening_repository.commit_import.side_effect = (
        lambda proposed, incoming, expected: proposed
    )
    return screening_repository


@pytest.fixture
def command(screening_repository: ScreeningRepository) -> CreateScreeningsCommand:
    """The command under test."""
    return CreateScreeningsCommand(screening_repository)


async def _run(
    command: CreateScreeningsCommand, *screenings: ScreeningInput
) -> CreateScreeningsCommand.OutputData:
    return await command.execute(command.InputData(screenings))


def _committed(screening_repository: ScreeningRepository) -> Screening:
    return screening_repository.commit_import.await_args.args[0]


@pytest.mark.asyncio
async def test_new_screening_is_created_with_every_detail(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """A row with no stored candidate is inserted and its new ID returned."""
    output = await _run(
        command,
        _input(ticket_url="https://tickets", room="1", language="VOSTFR"),
    )

    created = _committed(screening_repository)
    assert output.screenings == (Outcome("created", created.id.value),)
    assert (created.movie.id, created.cinema.id) == (MovieId("movie"), CinemaId("cin"))
    assert created.showtime == Showtime(SHOWTIME)
    assert (created.external_id, created.source_name) == ("native", "cineplex")
    assert (created.ticket_url, created.room, created.language) == (
        "https://tickets",
        "1",
        "VOSTFR",
    )


@pytest.mark.asyncio
async def test_empty_native_id_is_stored_as_none(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """An empty native ID never becomes a stored deduplication key."""
    await _run(command, _input(external_id=""))

    assert _committed(screening_repository).external_id is None


@pytest.mark.asyncio
async def test_matching_screening_is_updated_keeping_omitted_metadata(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """Supplied metadata replaces stored values, and omitted values are kept."""
    stored = _stored()
    screening_repository.read_import_candidates.return_value = (stored,)

    output = await _run(command, _input(room="new"))

    updated = _committed(screening_repository)
    assert output.screenings == (Outcome("updated", "stored"),)
    assert updated.id == stored.id
    assert (updated.room, updated.ticket_url, updated.language) == (
        "new",
        "https://old",
        "VF",
    )
    assert screening_repository.commit_import.await_args.kwargs["expected"] == (stored,)


@pytest.mark.asyncio
async def test_same_day_native_owner_is_rescheduled(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """A verified native owner moves to the new showtime and keeps its ID."""
    screening_repository.read_import_candidates.return_value = (_stored(),)

    output = await _run(command, _input(showtime=MOVED))

    moved = _committed(screening_repository)
    assert output.screenings == (Outcome("rescheduled", "stored"),)
    assert moved.showtime == Showtime(MOVED)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("candidates", "incoming"),
    [
        pytest.param((_stored(source_name="other"),), _input(), id="other-source"),
        pytest.param(
            (_stored(source_name=None),), _input(showtime=MOVED), id="unknown-source"
        ),
        pytest.param(
            (_stored(),),
            _input(showtime=datetime(2026, 10, 8, 19, tzinfo=UTC)),
            id="other-day",
        ),
        pytest.param(
            (
                _stored(),
                _stored(
                    id=ScreeningId("target"), external_id=None, showtime=Showtime(MOVED)
                ),
            ),
            _input(showtime=MOVED),
            id="target-taken",
        ),
        pytest.param(
            (_stored(), _stored(id=ScreeningId("twin"), showtime=Showtime(MOVED))),
            _input(),
            id="two-owners",
        ),
    ],
)
async def test_refused_write_is_skipped_without_committing(
    command: CreateScreeningsCommand,
    screening_repository: ScreeningRepository,
    candidates: tuple[Screening, ...],
    incoming: ScreeningInput,
) -> None:
    """Unverified ownership or a taken identity skips the row and writes nothing."""
    screening_repository.read_import_candidates.return_value = candidates

    output = await _run(command, incoming)

    assert output.screenings == (Outcome("skipped", None),)
    screening_repository.commit_import.assert_not_awaited()


@pytest.mark.asyncio
async def test_native_id_given_to_two_performances_skips_both(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """A batch that reuses one native ID is ambiguous, so neither row is read."""
    output = await _run(
        command,
        _input(),
        _input(showtime=MOVED),
        _input(external_id="other"),
    )

    assert [outcome.status for outcome in output.screenings] == [
        "skipped",
        "skipped",
        "created",
    ]
    screening_repository.read_import_candidates.assert_awaited_once()


@pytest.mark.asyncio
async def test_new_native_id_without_source_drops_stored_source(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """A native ID from an unknown source cannot keep the stored provenance."""
    screening_repository.read_import_candidates.return_value = (
        _stored(external_id="old"),
    )

    await _run(command, _input(source_name=None))

    updated = _committed(screening_repository)
    assert (updated.external_id, updated.source_name) == ("native", None)


@pytest.mark.asyncio
async def test_same_native_id_without_source_keeps_stored_source(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """The stored native ID already proves the source, so it is kept."""
    screening_repository.read_import_candidates.return_value = (_stored(),)

    await _run(command, _input(source_name=None))

    assert _committed(screening_repository).source_name == "cineplex"


@pytest.mark.asyncio
async def test_missing_native_id_keeps_stored_provenance(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """A row without a native ID keeps the stored ID and source."""
    screening_repository.read_import_candidates.return_value = (_stored(),)

    await _run(command, _input(external_id=None, source_name=None))

    updated = _committed(screening_repository)
    assert (updated.external_id, updated.source_name) == ("native", "cineplex")


@pytest.mark.asyncio
async def test_stale_write_rereads_and_commits(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """A checked write that loses a race reloads candidates and tries again."""
    screening_repository.commit_import.side_effect = [
        ScreeningWriteConflictError("changed"),
        _stored(id=ScreeningId("new")),
    ]

    output = await _run(command, _input())

    assert output.screenings == (Outcome("created", "new"),)
    assert screening_repository.read_import_candidates.await_count == 2


@pytest.mark.asyncio
async def test_three_stale_writes_raise(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """A row that keeps losing races raises instead of being skipped."""
    screening_repository.commit_import.side_effect = ScreeningWriteConflictError("x")

    with pytest.raises(ScreeningImportRetryExhaustedError):
        await _run(command, _input())

    assert screening_repository.commit_import.await_count == 3


@pytest.mark.asyncio
async def test_candidate_that_vanishes_before_retry_is_skipped(
    command: CreateScreeningsCommand, screening_repository: ScreeningRepository
) -> None:
    """A stored row deleted mid-write is never recreated under a new ID."""
    screening_repository.read_import_candidates.side_effect = [(_stored(),), ()]
    screening_repository.commit_import.side_effect = ScreeningWriteConflictError("x")

    output = await _run(command, _input(showtime=MOVED))

    assert output.screenings == (Outcome("skipped", None),)
    assert screening_repository.commit_import.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["read_import_candidates", "commit_import"])
async def test_unexpected_failure_raises_after_every_row_finishes(
    command: CreateScreeningsCommand,
    screening_repository: ScreeningRepository,
    operation: str,
) -> None:
    """A storage failure aborts the batch instead of becoming a skipped row."""
    getattr(screening_repository, operation).side_effect = RuntimeError("offline")

    with pytest.raises(RuntimeError, match="offline"):
        await _run(command, _input(), _input(external_id="other"))

    assert screening_repository.read_import_candidates.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"movie_id": 1}, TypeError),
        ({"showtime": "2026-10-07"}, TypeError),
        ({"room": 1}, TypeError),
        ({"movie_id": " "}, ValueError),
        ({"movie_title": ""}, ValueError),
        ({"cinema_id": ""}, ValueError),
        ({"cinema_name": ""}, ValueError),
        ({"showtime": datetime(2026, 10, 7, 17)}, ValueError),
    ],
)
async def test_invalid_input_stops_before_any_read(
    command: CreateScreeningsCommand,
    screening_repository: ScreeningRepository,
    changes: dict,
    error: type[Exception],
) -> None:
    """Invalid screening input raises before storage is touched."""
    with pytest.raises(error):
        await command.execute(command.InputData((_input(**changes),)))

    screening_repository.read_import_candidates.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("screenings", [[], ("not a screening",)])
async def test_screenings_must_be_a_tuple_of_inputs(
    command: CreateScreeningsCommand,
    screening_repository: ScreeningRepository,
    screenings: object,
) -> None:
    """The batch must be a tuple of ScreeningInput."""
    with pytest.raises(TypeError):
        await command.execute(command.InputData(screenings))

    screening_repository.read_import_candidates.assert_not_awaited()
