"""Tests for DeleteCinemaCommand."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions import CinemaNotFoundError
from marquise.application.repositories import CinemaRepository
from marquise.application.use_cases.delete_cinema import DeleteCinemaCommand
from marquise.domain.value_objects import CinemaId


@pytest.fixture
def cinema_repository() -> CinemaRepository:
    """Provide a repository that finds and deletes the cinema."""
    cinema_repository = create_autospec(CinemaRepository, instance=True)
    cinema_repository.delete.return_value = True
    return cinema_repository


@pytest.fixture
def command(cinema_repository: CinemaRepository) -> DeleteCinemaCommand:
    """Provide the command over the mocked repository."""
    return DeleteCinemaCommand(cinema_repository=cinema_repository)


@pytest.mark.asyncio
async def test_delete_cinema_deletes_and_returns_its_id(
    command: DeleteCinemaCommand, cinema_repository: CinemaRepository
) -> None:
    """The command deletes the cinema and returns only its ID."""
    result = await command.execute(command.InputData(cinema_id="cin-001"))

    cinema_repository.delete.assert_awaited_once_with(CinemaId(value="cin-001"))
    assert result == DeleteCinemaCommand.OutputData(cinema_id="cin-001")


@pytest.mark.asyncio
async def test_delete_cinema_raises_not_found_when_cinema_missing(
    command: DeleteCinemaCommand, cinema_repository: CinemaRepository
) -> None:
    """Deleting a cinema the repository does not have raises CinemaNotFoundError."""
    cinema_repository.delete.return_value = False

    with pytest.raises(
        CinemaNotFoundError, match=r"^A cinema with ID 'cin-missing' was not found$"
    ):
        await command.execute(command.InputData(cinema_id="cin-missing"))


@pytest.mark.parametrize("cinema_id", ["", "   "])
@pytest.mark.asyncio
async def test_delete_cinema_rejects_blank_id(
    command: DeleteCinemaCommand,
    cinema_repository: CinemaRepository,
    cinema_id: str,
) -> None:
    """An empty or whitespace-only cinema ID is rejected before deleting."""
    with pytest.raises(ValueError, match="cinema_id must not be empty"):
        await command.execute(command.InputData(cinema_id=cinema_id))

    cinema_repository.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_cinema_rejects_non_string_id(
    command: DeleteCinemaCommand, cinema_repository: CinemaRepository
) -> None:
    """A cinema ID that is not a string is rejected before deleting."""
    with pytest.raises(TypeError, match="cinema_id must be a string"):
        await command.execute(command.InputData(cinema_id=42))  # type: ignore[arg-type]

    cinema_repository.delete.assert_not_awaited()
