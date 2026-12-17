"""Command: remove the showtime source assigned to a cinema."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from marquise.application.exceptions import CinemaSourceAssignmentNotFoundError
from marquise.application.repositories import CinemaSourceAssignmentRepository
from marquise.domain.value_objects import CinemaId

logger = logging.getLogger(__name__)


class UnassignSourceCommand:
    """Remove the showtime source assigned to a cinema."""

    @dataclass(frozen=True, slots=True)
    class InputData:
        """Input data for unassigning a source from a cinema.

        Attributes:
            cinema_id: The ID of the cinema to remove the assignment from.
        """

        cinema_id: str

        def __post_init__(self) -> None:
            """Validate input data.

            Raises:
                TypeError: If cinema_id is not a string.
                ValueError: If cinema_id is empty or whitespace-only.
            """
            if not isinstance(self.cinema_id, str):
                raise TypeError("cinema_id must be a string")
            if not self.cinema_id.strip():
                raise ValueError("cinema_id must not be empty")

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """Output data returned after a successful unassignment.

        Attributes:
            cinema_id: The ID of the cinema that was unassigned.
        """

        cinema_id: str

    def __init__(self, assignment_repository: CinemaSourceAssignmentRepository) -> None:
        """Initialize the command.

        Args:
            assignment_repository: Repository for assignment persistence.
        """
        self._assignment_repository = assignment_repository

    async def execute(self, input_data: InputData) -> OutputData:
        """Remove the source assigned to a cinema.

        Args:
            input_data: The ID of the cinema to unassign.

        Returns:
            The ID of the unassigned cinema.

        Raises:
            CinemaSourceAssignmentNotFoundError: If no assignment exists
                for the given cinema.
        """
        cinema_id = CinemaId(value=input_data.cinema_id)
        await self._remove_assignment(cinema_id)
        logger.info("Unassigned source from cinema %s", cinema_id)
        return self.OutputData(cinema_id=cinema_id.value)

    async def _remove_assignment(self, cinema_id: CinemaId) -> None:
        removed = await self._assignment_repository.unassign(cinema_id)
        if not removed:
            raise CinemaSourceAssignmentNotFoundError(
                f"No source assignment found for cinema '{cinema_id.value}'"
            )
