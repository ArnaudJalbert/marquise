"""Command: register a new showtime source under a unique name."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from marquise.application.exceptions import SourceAlreadyExistsError
from marquise.application.repositories import SourceDefinitionRepository
from marquise.domain.entities import SourceDefinition
from marquise.domain.value_objects import SourceName

logger = logging.getLogger(__name__)


class CreateSourceCommand:
    """Register a new showtime source unless its name is already taken."""

    @dataclass(frozen=True, slots=True)
    class InputData:
        """Input data for creating a new source.

        Attributes:
            name: Unique machine name for the source (e.g. 'cineplex').
            display_name: Human-readable label (e.g. 'Cineplex').
            description: Optional longer description.
        """

        name: str
        display_name: str
        description: str | None = None

        def __post_init__(self) -> None:
            """Validate input data.

            Raises:
                TypeError: If a field is not a string, or not None when optional.
                ValueError: If name or display_name is empty or whitespace-only.
            """
            if not isinstance(self.name, str):
                raise TypeError("name must be a string")
            if not isinstance(self.display_name, str):
                raise TypeError("display_name must be a string")
            if not isinstance(self.description, str | None):
                raise TypeError("description must be a string or None")
            if not self.name.strip():
                raise ValueError("name must not be empty")
            if not self.display_name.strip():
                raise ValueError("display_name must not be empty")

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """Output data returned after a successful creation.

        Attributes:
            source_name: The unique machine name of the created source.
        """

        source_name: str

    def __init__(self, source_repository: SourceDefinitionRepository) -> None:
        """Initialize the command.

        Args:
            source_repository: A repository for persisting source definitions.
        """
        self._source_repository = source_repository

    async def execute(self, input_data: InputData) -> OutputData:
        """Register a new source unless its name is already taken.

        Args:
            input_data: The name and details of the source to create.

        Returns:
            The name of the created source.

        Raises:
            SourceAlreadyExistsError: If a source with the same name already exists.
        """
        source = SourceDefinition(
            name=SourceName(value=input_data.name),
            display_name=input_data.display_name,
            description=input_data.description,
        )
        await self._require_unused_name(source.name)
        saved = await self._source_repository.save(source)
        logger.info("Created source %s", saved.name.value)
        return self.OutputData(source_name=saved.name.value)

    async def _require_unused_name(self, source_name: SourceName) -> None:
        existing = await self._source_repository.find_by_name(source_name)
        if existing is not None:
            raise SourceAlreadyExistsError(
                f"A source with name '{source_name.value}' already exists"
            )
