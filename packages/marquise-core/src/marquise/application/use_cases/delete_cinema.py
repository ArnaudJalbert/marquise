"""Command: delete a cinema by its ID."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from marquise.application.exceptions import CinemaNotFoundError
from marquise.application.repositories import CinemaRepository
from marquise.domain.value_objects import CinemaId

logger = logging.getLogger(__name__)


class DeleteCinemaCommand:
    """Delete an existing cinema identified by its ID."""

    @dataclass(frozen=True, slots=True)
    class InputData:
        """Input data for deleting a cinema.

        Attributes:
            cinema_id: The unique identifier of the cinema to delete.
        """

        cinema_id: str

        def __post_init__(self) -> None:
            """Validate input data.

            Raises:
                TypeError: If the cinema_id is not a string.
                ValueError: If the cinema_id is empty or whitespace-only.
            """
            if not isinstance(self.cinema_id, str):
                raise TypeError("cinema_id must be a string")
            if not self.cinema_id.strip():
                raise ValueError("cinema_id must not be empty")

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """Output data returned after a successful deletion.

        Attributes:
            cinema_id: The ID of the deleted cinema.
        """

        cinema_id: str

    def __init__(self, cinema_repository: CinemaRepository) -> None:
        """Initialize the command.

        Args:
            cinema_repository: A repository for cinema persistence.
        """
        self._cinema_repository = cinema_repository

    async def execute(self, input_data: InputData) -> OutputData:
        """Delete an existing cinema.

        Args:
            input_data: The ID of the cinema to delete.

        Returns:
            The ID of the deleted cinema.

        Raises:
            CinemaNotFoundError: If no cinema with the given ID exists.
        """
        cinema_id = CinemaId(value=input_data.cinema_id)
        await self._delete_existing(cinema_id)
        logger.info("Deleted cinema %s", cinema_id.value)
        return self.OutputData(cinema_id=cinema_id.value)

    async def _delete_existing(self, cinema_id: CinemaId) -> None:
        deleted = await self._cinema_repository.delete(cinema_id)
        if not deleted:
            raise CinemaNotFoundError(
                f"A cinema with ID '{cinema_id.value}' was not found"
            )
