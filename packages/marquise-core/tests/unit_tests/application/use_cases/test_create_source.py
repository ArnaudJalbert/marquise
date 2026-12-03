"""Tests for CreateSourceCommand."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from marquise.application.exceptions import SourceAlreadyExistsError
from marquise.application.repositories import SourceDefinitionRepository
from marquise.application.use_cases.create_source import CreateSourceCommand
from marquise.domain.entities import SourceDefinition
from marquise.domain.value_objects import SourceName


@pytest.fixture
def source_repository() -> SourceDefinitionRepository:
    """Provide a repository with no source yet, saving whatever it receives."""
    source_repository = create_autospec(SourceDefinitionRepository, instance=True)
    source_repository.find_by_name.return_value = None
    source_repository.save.side_effect = lambda source: source
    return source_repository


@pytest.fixture
def command(source_repository: SourceDefinitionRepository) -> CreateSourceCommand:
    """Provide the command over the mocked repository."""
    return CreateSourceCommand(source_repository=source_repository)


@pytest.mark.asyncio
async def test_create_source_saves_and_returns_its_name(
    command: CreateSourceCommand, source_repository: SourceDefinitionRepository
) -> None:
    """The command saves the new source and returns only its name."""
    result = await command.execute(
        command.InputData(
            name="cineplex", display_name="Cineplex", description="Cineplex cinemas"
        )
    )

    source_repository.save.assert_awaited_once_with(
        SourceDefinition(
            name=SourceName(value="cineplex"),
            display_name="Cineplex",
            description="Cineplex cinemas",
        )
    )
    assert result == CreateSourceCommand.OutputData(source_name="cineplex")


@pytest.mark.asyncio
async def test_create_source_raises_when_name_already_exists(
    command: CreateSourceCommand, source_repository: SourceDefinitionRepository
) -> None:
    """A source name already registered raises before saving anything."""
    source_repository.find_by_name.return_value = SourceDefinition(
        name=SourceName(value="cineplex"), display_name="Cineplex"
    )

    with pytest.raises(
        SourceAlreadyExistsError,
        match=r"^A source with name 'cineplex' already exists$",
    ):
        await command.execute(
            command.InputData(name="cineplex", display_name="Cineplex")
        )

    source_repository.find_by_name.assert_awaited_once_with(
        SourceName(value="cineplex")
    )
    source_repository.save.assert_not_awaited()


@pytest.mark.parametrize(
    ("name", "display_name", "message"),
    [
        ("", "Display", "name must not be empty"),
        ("   ", "Display", "name must not be empty"),
        ("source", "", "display_name must not be empty"),
        ("source", "   ", "display_name must not be empty"),
    ],
)
@pytest.mark.asyncio
async def test_create_source_rejects_blank_fields(
    command: CreateSourceCommand,
    source_repository: SourceDefinitionRepository,
    name: str,
    display_name: str,
    message: str,
) -> None:
    """An empty or whitespace-only name or display name is rejected first."""
    with pytest.raises(ValueError, match=f"^{message}$"):
        await command.execute(command.InputData(name=name, display_name=display_name))

    source_repository.find_by_name.assert_not_awaited()
    source_repository.save.assert_not_awaited()


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"name": 1, "display_name": "Source"}, "name must be a string"),
        ({"name": "source", "display_name": 1}, "display_name must be a string"),
        (
            {"name": "source", "display_name": "Source", "description": 1},
            "description must be a string or None",
        ),
    ],
)
@pytest.mark.asyncio
async def test_create_source_rejects_wrong_field_types(
    command: CreateSourceCommand,
    source_repository: SourceDefinitionRepository,
    fields: dict[str, object],
    message: str,
) -> None:
    """A field of the wrong type is rejected before touching the repository."""
    with pytest.raises(TypeError, match=f"^{message}$"):
        await command.execute(command.InputData(**fields))  # type: ignore[arg-type]

    source_repository.find_by_name.assert_not_awaited()
    source_repository.save.assert_not_awaited()
