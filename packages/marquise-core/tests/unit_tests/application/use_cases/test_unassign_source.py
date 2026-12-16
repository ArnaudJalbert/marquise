"""Tests for UnassignSourceCommand."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions import CinemaSourceAssignmentNotFoundError
from marquise.application.repositories import CinemaSourceAssignmentRepository
from marquise.application.use_cases.unassign_source import UnassignSourceCommand
from marquise.domain.value_objects import CinemaId


@pytest.fixture
def assignment_repository() -> CinemaSourceAssignmentRepository:
    """Provide a repository where the cinema has a source assigned."""
    assignment_repository = create_autospec(
        CinemaSourceAssignmentRepository, instance=True
    )
    assignment_repository.unassign.return_value = True
    return assignment_repository


@pytest.fixture
def command(
    assignment_repository: CinemaSourceAssignmentRepository,
) -> UnassignSourceCommand:
    """Provide the command over the mocked repository."""
    return UnassignSourceCommand(assignment_repository=assignment_repository)


@pytest.mark.asyncio
async def test_unassign_source_removes_assignment_and_returns_cinema_id(
    command: UnassignSourceCommand,
    assignment_repository: CinemaSourceAssignmentRepository,
) -> None:
    """The command removes the cinema's assignment and returns only its ID."""
    result = await command.execute(command.InputData(cinema_id="cin-001"))

    assignment_repository.unassign.assert_awaited_once_with(CinemaId(value="cin-001"))
    assert result == UnassignSourceCommand.OutputData(cinema_id="cin-001")


@pytest.mark.asyncio
async def test_unassign_source_raises_when_no_assignment_exists(
    command: UnassignSourceCommand,
    assignment_repository: CinemaSourceAssignmentRepository,
) -> None:
    """A cinema with no source raises CinemaSourceAssignmentNotFoundError."""
    assignment_repository.unassign.return_value = False

    with pytest.raises(
        CinemaSourceAssignmentNotFoundError,
        match=r"^No source assignment found for cinema 'cin-001'$",
    ):
        await command.execute(command.InputData(cinema_id="cin-001"))


@pytest.mark.asyncio
@pytest.mark.parametrize("cinema_id", ["", "   "])
async def test_unassign_source_rejects_empty_cinema_id(
    command: UnassignSourceCommand,
    assignment_repository: CinemaSourceAssignmentRepository,
    cinema_id: str,
) -> None:
    """An empty or blank cinema ID raises ValueError before any removal."""
    with pytest.raises(ValueError, match=r"^cinema_id must not be empty$"):
        await command.execute(command.InputData(cinema_id=cinema_id))

    assignment_repository.unassign.assert_not_awaited()


@pytest.mark.asyncio
async def test_unassign_source_rejects_non_string_cinema_id(
    command: UnassignSourceCommand,
    assignment_repository: CinemaSourceAssignmentRepository,
) -> None:
    """A cinema ID that is not a string raises TypeError before any removal."""
    with pytest.raises(TypeError, match=r"^cinema_id must be a string$"):
        await command.execute(command.InputData(cinema_id=1))  # type: ignore[arg-type]

    assignment_repository.unassign.assert_not_awaited()
