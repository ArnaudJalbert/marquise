"""Registry mapping source names to concrete SourceAdapter implementations.

Wired by the dependency injection container at startup.  Each adapter
translates ``Cinema`` entities into source-specific parameters and returns
typed rows; the registry only registers and looks adapters up.
"""

from __future__ import annotations

from datetime import datetime

from marquise.application.sources import (
    MovieEnrichmentData,
    ShowtimeRow,
    SourceRegistry,
)
from marquise.domain.entities import Cinema, SourceDefinition
from marquise.interface_adapters.sources.base import (
    SourceAdapter,
)


class ScraperSourceRegistry(SourceRegistry):
    """Maps source names to concrete ``SourceAdapter`` instances.

    Typical wiring in the DI container::

        registry = ScraperSourceRegistry()
        registry.register("cinemacinema", CinemaCinemaAdapter())
    """

    def __init__(self) -> None:
        """Initialize an empty registry."""
        self._adapters: dict[str, SourceAdapter] = {}

    def register(self, name: str, adapter: SourceAdapter) -> None:
        """Register a source adapter under a given name.

        Args:
            name: The unique source name (e.g. ``"cinemacinema"``).
            adapter: A ``SourceAdapter`` implementor.

        Raises:
            ValueError: If an adapter with the given ``name`` is already
                registered.
        """
        if name in self._adapters:
            raise ValueError(f"A source with name '{name}' is already registered")
        self._adapters[name] = adapter

    def list_available(self) -> list[str]:
        """Return the names of all registered sources.

        Returns:
            Unique machine names in registration order.
        """
        return list(self._adapters)

    async def fetch_showtimes(
        self,
        cinema: Cinema,
        source_definition: SourceDefinition,
        start_date: datetime,
        end_date: datetime,
    ) -> list[ShowtimeRow]:
        """Fetch showtimes from a registered source.

        Args:
            cinema: The cinema to fetch showtimes for.
            source_definition: The source definition identifying which
                registered source to use.
            start_date: Start of date range (inclusive).
            end_date: End of date range (inclusive).

        Returns:
            A list of ``ShowtimeRow`` instances.

        Raises:
            KeyError: If no source is registered for the given
                ``source_definition`` name.
        """
        adapter = self._adapters[str(source_definition.name)]
        return await adapter.fetch_showtimes(
            cinema=cinema,
            start_date=start_date,
            end_date=end_date,
        )

    async def fetch_movie_detail(
        self,
        source_name: str,
        identifier: str,
    ) -> MovieEnrichmentData | None:
        """Fetch enriched movie metadata from a registered source.

        Args:
            source_name: The name of the registered source.
            identifier: A source-specific identifier for the film.

        Returns:
            A ``MovieEnrichmentData`` if the source returns data, else
            ``None``.

        Raises:
            KeyError: If no source is registered for ``source_name``.
        """
        adapter = self._adapters[source_name]
        return await adapter.fetch_movie_detail(identifier=identifier)
