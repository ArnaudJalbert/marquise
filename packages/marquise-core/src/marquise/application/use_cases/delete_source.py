"""Command: delete a registered showtime source by its name."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from marquise.application.exceptions import SourceNotFoundError
from marquise.application.repositories import SourceDefinitionRepository
from marquise.domain.value_objects import SourceName

logger = logging.getLogger(__name__)


class DeleteSourceCommand:
    """Delete a registered showtime source identified by its name."""

    @dataclass(frozen=True, slots=True)
    class InputData:
        """Input data for deleting a source.

        Attributes:
            source_name: The unique machine name of the source to delete.
        """

        source_name: str

        def __post_init__(self) -> None:
            """Validate input data.

            Raises:
                TypeError: If the source_name is not a string.
                ValueError: If the source_name is empty or whitespace-only.
            """
            if not isinstance(self.source_name, str):
                raise TypeError("source_name must be a string")
            if not self.source_name.strip():
                raise ValueError("source_name must not be empty")

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """Output data returned after a successful deletion.

        Attributes:
            source_name: The name of the deleted source.
        """

        source_name: str

    def __init__(self, source_repository: SourceDefinitionRepository) -> None:
        """Initialize the command.

        Args:
            source_repository: A repository for source definition persistence.
        """
        self._source_repository = source_repository

    async def execute(self, input_data: InputData) -> OutputData:
        """Delete a registered source.

        Args:
            input_data: The name of the source to delete.

        Returns:
            The name of the deleted source.

        Raises:
            SourceNotFoundError: If no source with the given name exists.
        """
        source_name = SourceName(value=input_data.source_name)
        await self._delete_existing(source_name)
        logger.info("Deleted source %s", source_name.value)
        return self.OutputData(source_name=source_name.value)

    async def _delete_existing(self, source_name: SourceName) -> None:
        deleted = await self._source_repository.delete(source_name)
        if not deleted:
            raise SourceNotFoundError(
                f"A source with name '{source_name.value}' was not found"
            )
