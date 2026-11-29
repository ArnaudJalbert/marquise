"""Command: replace every field of an existing cinema."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from marquise.application.exceptions import CinemaNotFoundError
from marquise.application.repositories import CinemaRepository
from marquise.domain.entities import Cinema
from marquise.domain.value_objects import CinemaId

logger = logging.getLogger(__name__)


class UpdateCinemaCommand:
    """Replace every field of an existing cinema identified by its ID."""

    @dataclass(frozen=True, slots=True)
    class InputData:
        """Input data for updating a cinema.

        Attributes:
            cinema_id: Unique identifier of the cinema to update.
            name: New display name (required, non-empty).
            address: New street address (optional).
            city: New city (optional).
            website: New website URL (optional).
        """

        cinema_id: str
        name: str
        address: str | None = None
        city: str | None = None
        website: str | None = None

        def __post_init__(self) -> None:
            """Validate input data.

            Raises:
                TypeError: If a field is not a string, or not None when optional.
                ValueError: If cinema_id or name is empty, or if an optional
                    field is provided but whitespace-only.
            """
            if not isinstance(self.cinema_id, str):
                raise TypeError("cinema_id must be a string")
            if not isinstance(self.name, str):
                raise TypeError("name must be a string")
            if not isinstance(self.address, str | None):
                raise TypeError("address must be a string or None")
            if not isinstance(self.city, str | None):
                raise TypeError("city must be a string or None")
            if not isinstance(self.website, str | None):
                raise TypeError("website must be a string or None")
            if not self.cinema_id.strip():
                raise ValueError("cinema_id must not be empty")
            if not self.name.strip():
                raise ValueError("name must not be empty")
            if self.address is not None and not self.address.strip():
                raise ValueError("address must not be empty when provided")
            if self.city is not None and not self.city.strip():
                raise ValueError("city must not be empty when provided")
            if self.website is not None and not self.website.strip():
                raise ValueError("website must not be empty when provided")

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """Output data returned after a successful update.

        Attributes:
            cinema_id: The unique identifier of the updated cinema.
        """

        cinema_id: str

    def __init__(self, cinema_repository: CinemaRepository) -> None:
        """Initialize the command.

        Args:
            cinema_repository: A repository for cinema persistence.
        """
        self._cinema_repository = cinema_repository

    async def execute(self, input_data: InputData) -> OutputData:
        """Replace every field of an existing cinema.

        Args:
            input_data: The ID of the cinema and its new details.

        Returns:
            The ID of the updated cinema.

        Raises:
            CinemaNotFoundError: If no cinema with the given ID exists.
        """
        cinema = Cinema(
            id=CinemaId(value=input_data.cinema_id),
            name=input_data.name,
            address=input_data.address,
            city=input_data.city,
            website=input_data.website,
        )
        updated = await self._update_existing(cinema)
        logger.info("Updated cinema %s", updated.id.value)
        return self.OutputData(cinema_id=updated.id.value)

    async def _update_existing(self, cinema: Cinema) -> Cinema:
        updated = await self._cinema_repository.update(cinema)
        if updated is None:
            raise CinemaNotFoundError(
                f"A cinema with ID '{cinema.id.value}' was not found"
            )
        return updated
