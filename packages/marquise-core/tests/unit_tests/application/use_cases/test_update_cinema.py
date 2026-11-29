"""Tests for UpdateCinemaCommand."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions import CinemaNotFoundError
from marquise.application.repositories import CinemaRepository
from marquise.application.use_cases.update_cinema import UpdateCinemaCommand
from marquise.domain.entities import Cinema


@pytest.fixture
def cinema_repository() -> CinemaRepository:
    """Provide a repository that finds the cinema and returns what it updates."""
    cinema_repository = create_autospec(CinemaRepository, instance=True)
    cinema_repository.update.side_effect = lambda cinema: cinema
    return cinema_repository


@pytest.fixture
def command(cinema_repository: CinemaRepository) -> UpdateCinemaCommand:
    """Provide the command over the mocked repository."""
    return UpdateCinemaCommand(cinema_repository=cinema_repository)


@pytest.fixture
def input_data() -> UpdateCinemaCommand.InputData:
    """Provide input that replaces every field of cinema cin-001."""
    return UpdateCinemaCommand.InputData(
        cinema_id="cin-001",
        name="Updated Name",
        address="456 New Ave",
        city="Quebec",
        website="https://new.example.com",
    )


@pytest.mark.asyncio
async def test_update_cinema_replaces_fields_and_returns_its_id(
    command: UpdateCinemaCommand,
    cinema_repository: CinemaRepository,
    input_data: UpdateCinemaCommand.InputData,
) -> None:
    """The command replaces every field of the cinema and returns only its ID."""
    result = await command.execute(input_data)

    updated = cinema_repository.update.await_args.args[0]
    assert updated == Cinema(
        id=updated.id,
        name="Updated Name",
        address="456 New Ave",
        city="Quebec",
        website="https://new.example.com",
    )
    assert updated.id.value == "cin-001"
    assert result == UpdateCinemaCommand.OutputData(cinema_id="cin-001")


@pytest.mark.asyncio
async def test_update_cinema_clears_absent_optional_fields(
    command: UpdateCinemaCommand, cinema_repository: CinemaRepository
) -> None:
    """An update with only a name clears the address, city and website."""
    await command.execute(command.InputData(cinema_id="cin-001", name="Name"))

    updated = cinema_repository.update.await_args.args[0]
    assert (updated.address, updated.city, updated.website) == (None, None, None)


@pytest.mark.asyncio
async def test_update_cinema_raises_not_found_when_cinema_missing(
    command: UpdateCinemaCommand,
    cinema_repository: CinemaRepository,
    input_data: UpdateCinemaCommand.InputData,
) -> None:
    """Updating a cinema the repository does not have raises CinemaNotFoundError."""
    cinema_repository.update.side_effect = None
    cinema_repository.update.return_value = None

    with pytest.raises(
        CinemaNotFoundError, match=r"^A cinema with ID 'cin-001' was not found$"
    ):
        await command.execute(input_data)


@pytest.mark.parametrize("field", ["cinema_id", "name", "address", "city", "website"])
@pytest.mark.asyncio
async def test_update_cinema_rejects_blank_field(
    command: UpdateCinemaCommand,
    cinema_repository: CinemaRepository,
    field: str,
) -> None:
    """A blank ID or name, or a blank optional field when given, is rejected."""
    fields = {"cinema_id": "cin-001", "name": "Name", field: "   "}

    with pytest.raises(ValueError, match=f"{field} must not be empty"):
        await command.execute(command.InputData(**fields))

    cinema_repository.update.assert_not_awaited()


@pytest.mark.parametrize("field", ["cinema_id", "name", "address", "city", "website"])
@pytest.mark.asyncio
async def test_update_cinema_rejects_non_string_field(
    command: UpdateCinemaCommand, field: str
) -> None:
    """A field that is not a string is rejected."""
    fields = {"cinema_id": "cin-001", "name": "Name", field: 42}

    with pytest.raises(TypeError, match=f"{field} must be a string"):
        await command.execute(command.InputData(**fields))
