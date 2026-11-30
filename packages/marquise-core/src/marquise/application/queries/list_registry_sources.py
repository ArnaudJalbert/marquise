"""List registry sources query.

Lists showtime source gateways registered in the code-level
``SourceRegistry``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from marquise.application.sources import SourceRegistry

logger = logging.getLogger(__name__)


class ListRegistrySourcesQuery:
    """Query the source gateways available in the code-level registry."""

    @dataclass(frozen=True, slots=True)
    class InputData:
        """Input data for listing registry sources (no parameters)."""

    @dataclass(frozen=True, slots=True)
    class SourceEntry:
        """A single source entry from the registry.

        Attributes:
            name: Unique machine name (e.g. ``"cinemacinema"``).
        """

        name: str

        def __post_init__(self) -> None:
            if not self.name.strip():
                raise ValueError("name must not be empty")

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """Output data containing the list of registry sources.

        Attributes:
            sources: The sources available in the registry, sorted by name.
        """

        sources: list[ListRegistrySourcesQuery.SourceEntry]

    def __init__(self, registry: SourceRegistry) -> None:
        """Initialize with the registry of available source gateways."""
        self._registry = registry

    async def execute(self, input_data: InputData) -> OutputData:
        """List all sources available in the code-level registry.

        Args:
            input_data: The input data (no parameters).

        Returns:
            The registry source entries, sorted by name.
        """
        names = sorted(self._registry.list_available())
        logger.debug("Listed %d registry sources", len(names))
        return self.OutputData(sources=[self.SourceEntry(name=name) for name in names])
