"""Tests for DeleteSourceCommand."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions import SourceNotFoundError
from marquise.application.repositories import SourceDefinitionRepository
from marquise.application.use_cases.delete_source import DeleteSourceCommand
from marquise.domain.value_objects import SourceName


@pytest.fixture
def source_repository() -> SourceDefinitionRepository:
    """Provide a repository that finds and deletes the source."""
    source_repository = create_autospec(SourceDefinitionRepository, instance=True)
    source_repository.delete.return_value = True
    return source_repository


@pytest.fixture
def command(source_repository: SourceDefinitionRepository) -> DeleteSourceCommand:
    """Provide the command over the mocked repository."""
    return DeleteSourceCommand(source_repository=source_repository)


@pytest.mark.asyncio
async def test_delete_source_deletes_and_returns_its_name(
    command: DeleteSourceCommand, source_repository: SourceDefinitionRepository
) -> None:
    """The command deletes the source and returns only its name."""
    result = await command.execute(command.InputData(source_name="cineplex"))

    source_repository.delete.assert_awaited_once_with(SourceName(value="cineplex"))
    assert result == DeleteSourceCommand.OutputData(source_name="cineplex")


@pytest.mark.asyncio
async def test_delete_source_raises_not_found_when_source_missing(
    command: DeleteSourceCommand, source_repository: SourceDefinitionRepository
) -> None:
    """Deleting a source the repository does not have raises SourceNotFoundError."""
    source_repository.delete.return_value = False

    with pytest.raises(
        SourceNotFoundError, match=r"^A source with name 'missing' was not found$"
    ):
        await command.execute(command.InputData(source_name="missing"))


@pytest.mark.parametrize("source_name", ["", "   "])
@pytest.mark.asyncio
async def test_delete_source_rejects_blank_name(
    command: DeleteSourceCommand,
    source_repository: SourceDefinitionRepository,
    source_name: str,
) -> None:
    """An empty or whitespace-only source name is rejected before deleting."""
    with pytest.raises(ValueError, match="source_name must not be empty"):
        await command.execute(command.InputData(source_name=source_name))

    source_repository.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_source_rejects_non_string_name(
    command: DeleteSourceCommand, source_repository: SourceDefinitionRepository
) -> None:
    """A source name that is not a string is rejected before deleting."""
    with pytest.raises(TypeError, match="source_name must be a string"):
        await command.execute(command.InputData(source_name=42))  # type: ignore[arg-type]

    source_repository.delete.assert_not_awaited()
