"""Tests for AssignSourceCommand."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions import (
    CinemaNotFoundError,
    CinemaSourceAssignmentAlreadyExistsError,
    SourceNotFoundError,
)
from marquise.application.repositories import (
    CinemaRepository,
    CinemaSourceAssignmentRepository,
    SourceDefinitionRepository,
)
from marquise.application.use_cases.assign_source import AssignSourceCommand
from marquise.domain.entities import Cinema, CinemaSourceAssignment, SourceDefinition
from marquise.domain.value_objects import CinemaId, SourceName

CINEMA = Cinema(id=CinemaId(value="cin-001"), name="Test Cinema")
SOURCE = SourceDefinition(name=SourceName(value="cineplex"), display_name="Cineplex")


@pytest.fixture
def cinema_repository() -> CinemaRepository:
    """Provide a repository that finds the cinema."""
    cinema_repository = create_autospec(CinemaRepository, instance=True)
    cinema_repository.find_by_id.return_value = CINEMA
    return cinema_repository


@pytest.fixture
def source_definition_repository() -> SourceDefinitionRepository:
    """Provide a repository that finds the source."""
    source_definition_repository = create_autospec(
        SourceDefinitionRepository, instance=True
    )
    source_definition_repository.find_by_name.return_value = SOURCE
    return source_definition_repository


@pytest.fixture
def assignment_repository() -> CinemaSourceAssignmentRepository:
    """Provide a repository where the cinema has no source yet."""
    assignment_repository = create_autospec(
        CinemaSourceAssignmentRepository, instance=True
    )
    assignment_repository.find_by_cinema_id.return_value = None
    assignment_repository.assign.side_effect = lambda assignment: assignment
    return assignment_repository


@pytest.fixture
def command(
    cinema_repository: CinemaRepository,
    source_definition_repository: SourceDefinitionRepository,
    assignment_repository: CinemaSourceAssignmentRepository,
) -> AssignSourceCommand:
    """Provide the command over the mocked repositories."""
    return AssignSourceCommand(
        cinema_repository=cinema_repository,
        source_definition_repository=source_definition_repository,
        assignment_repository=assignment_repository,
    )


@pytest.mark.asyncio
async def test_assign_source_saves_assignment_and_returns_its_ids(
    command: AssignSourceCommand,
    assignment_repository: CinemaSourceAssignmentRepository,
) -> None:
    """The command saves the cinema-source pair and returns only their IDs."""
    result = await command.execute(
        command.InputData(cinema_id="cin-001", source_name="cineplex")
    )

    assignment_repository.assign.assert_awaited_once_with(
        CinemaSourceAssignment(cinema=CINEMA, source=SOURCE)
    )
    assert result == AssignSourceCommand.OutputData(
        cinema_id="cin-001", source_name="cineplex"
    )


@pytest.mark.asyncio
async def test_assign_source_raises_when_cinema_not_found(
    command: AssignSourceCommand,
    cinema_repository: CinemaRepository,
    assignment_repository: CinemaSourceAssignmentRepository,
) -> None:
    """A cinema the repository lacks raises CinemaNotFoundError before saving."""
    cinema_repository.find_by_id.return_value = None

    with pytest.raises(
        CinemaNotFoundError, match=r"^A cinema with ID 'cin-missing' was not found$"
    ):
        await command.execute(
            command.InputData(cinema_id="cin-missing", source_name="cineplex")
        )

    assignment_repository.assign.assert_not_awaited()


@pytest.mark.asyncio
async def test_assign_source_raises_when_source_not_found(
    command: AssignSourceCommand,
    source_definition_repository: SourceDefinitionRepository,
    assignment_repository: CinemaSourceAssignmentRepository,
) -> None:
    """A source the repository lacks raises SourceNotFoundError before saving."""
    source_definition_repository.find_by_name.return_value = None

    with pytest.raises(
        SourceNotFoundError, match=r"^A source with name 'missing' was not found$"
    ):
        await command.execute(
            command.InputData(cinema_id="cin-001", source_name="missing")
        )

    assignment_repository.assign.assert_not_awaited()


@pytest.mark.asyncio
async def test_assign_source_raises_when_cinema_already_has_a_source(
    command: AssignSourceCommand,
    assignment_repository: CinemaSourceAssignmentRepository,
) -> None:
    """A cinema that already has a source keeps it, and the command raises."""
    existing_source = SourceDefinition(
        name=SourceName(value="cinema_du_parc"), display_name="Cinema du Parc"
    )
    assignment_repository.find_by_cinema_id.return_value = CinemaSourceAssignment(
        cinema=CINEMA, source=existing_source
    )

    with pytest.raises(
        CinemaSourceAssignmentAlreadyExistsError,
        match=r"^Source 'cinema_du_parc' is already assigned to cinema 'cin-001'$",
    ):
        await command.execute(
            command.InputData(cinema_id="cin-001", source_name="cineplex")
        )

    assignment_repository.assign.assert_not_awaited()


@pytest.mark.parametrize(
    ("cinema_id", "source_name", "message"),
    [
        ("", "cineplex", "cinema_id must not be empty"),
        ("   ", "cineplex", "cinema_id must not be empty"),
        ("cin-001", "", "source_name must not be empty"),
        ("cin-001", "   ", "source_name must not be empty"),
    ],
)
@pytest.mark.asyncio
async def test_assign_source_rejects_blank_input(
    command: AssignSourceCommand,
    cinema_repository: CinemaRepository,
    assignment_repository: CinemaSourceAssignmentRepository,
    cinema_id: str,
    source_name: str,
    message: str,
) -> None:
    """A blank cinema ID or source name is rejected before any lookup."""
    with pytest.raises(ValueError, match=message):
        await command.execute(
            command.InputData(cinema_id=cinema_id, source_name=source_name)
        )

    cinema_repository.find_by_id.assert_not_awaited()
    assignment_repository.assign.assert_not_awaited()


@pytest.mark.parametrize(
    ("cinema_id", "source_name", "message"),
    [
        (1, "cineplex", "cinema_id must be a string"),
        ("cin-001", None, "source_name must be a string"),
    ],
)
@pytest.mark.asyncio
async def test_assign_source_rejects_non_string_input(
    command: AssignSourceCommand,
    cinema_repository: CinemaRepository,
    assignment_repository: CinemaSourceAssignmentRepository,
    cinema_id: object,
    source_name: object,
    message: str,
) -> None:
    """A cinema ID or source name that is not a string raises TypeError."""
    with pytest.raises(TypeError, match=message):
        await command.execute(
            command.InputData(cinema_id=cinema_id, source_name=source_name)  # type: ignore[arg-type]
        )

    cinema_repository.find_by_id.assert_not_awaited()
    assignment_repository.assign.assert_not_awaited()
