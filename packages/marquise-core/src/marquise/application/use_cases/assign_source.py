"""Command: assign a showtime source to a cinema."""

from __future__ import annotations

import logging
from dataclasses import dataclass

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
from marquise.domain.entities import Cinema, CinemaSourceAssignment, SourceDefinition
from marquise.domain.value_objects import CinemaId, SourceName

logger = logging.getLogger(__name__)


class AssignSourceCommand:
    """Assign a showtime source to a cinema that has none yet."""

    @dataclass(frozen=True, slots=True)
    class InputData:
        """Input data for assigning a source to a cinema.

        Attributes:
            cinema_id: The ID of the cinema to assign a source to.
            source_name: The name of the source to assign.
        """

        cinema_id: str
        source_name: str

        def __post_init__(self) -> None:
            """Validate input data.

            Raises:
                TypeError: If cinema_id or source_name is not a string.
                ValueError: If cinema_id or source_name is empty.
            """
            if not isinstance(self.cinema_id, str):
                raise TypeError("cinema_id must be a string")
            if not isinstance(self.source_name, str):
                raise TypeError("source_name must be a string")
            if not self.cinema_id.strip():
                raise ValueError("cinema_id must not be empty")
            if not self.source_name.strip():
                raise ValueError("source_name must not be empty")

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """Output data returned after a successful assignment.

        Attributes:
            cinema_id: The ID of the cinema.
            source_name: The name of the assigned source.
        """

        cinema_id: str
        source_name: str

    def __init__(
        self,
        cinema_repository: CinemaRepository,
        source_definition_repository: SourceDefinitionRepository,
        assignment_repository: CinemaSourceAssignmentRepository,
    ) -> None:
        """Initialize the command.

        Args:
            cinema_repository: Repository for cinema lookups.
            source_definition_repository: Repository for source definition lookups.
            assignment_repository: Repository for assignment persistence.
        """
        self._cinema_repository = cinema_repository
        self._source_definition_repository = source_definition_repository
        self._assignment_repository = assignment_repository

    async def execute(self, input_data: InputData) -> OutputData:
        """Assign a source to a cinema that has none yet.

        Args:
            input_data: The cinema ID and the name of the source to assign.

        Returns:
            The IDs of the cinema and the assigned source.

        Raises:
            CinemaNotFoundError: If the cinema does not exist.
            SourceNotFoundError: If the source does not exist.
            CinemaSourceAssignmentAlreadyExistsError: If the cinema
                already has a source assigned.
        """
        cinema = await self._require_cinema(CinemaId(value=input_data.cinema_id))
        source = await self._require_source(SourceName(value=input_data.source_name))
        await self._require_no_assignment(cinema.id)
        await self._assignment_repository.assign(
            CinemaSourceAssignment(cinema=cinema, source=source)
        )
        logger.info("Assigned source %s to cinema %s", source.name, cinema.id)
        return self.OutputData(cinema_id=cinema.id.value, source_name=source.name.value)

    async def _require_cinema(self, cinema_id: CinemaId) -> Cinema:
        cinema = await self._cinema_repository.find_by_id(cinema_id)
        if cinema is None:
            raise CinemaNotFoundError(
                f"A cinema with ID '{cinema_id.value}' was not found"
            )
        return cinema

    async def _require_source(self, source_name: SourceName) -> SourceDefinition:
        source = await self._source_definition_repository.find_by_name(source_name)
        if source is None:
            raise SourceNotFoundError(
                f"A source with name '{source_name.value}' was not found"
            )
        return source

    async def _require_no_assignment(self, cinema_id: CinemaId) -> None:
        existing = await self._assignment_repository.find_by_cinema_id(cinema_id)
        if existing is not None:
            raise CinemaSourceAssignmentAlreadyExistsError(
                f"Source '{existing.source.name}' is already assigned to"
                f" cinema '{cinema_id.value}'"
            )
