# Architecture rules

Read when adding a use case, repository, gateway, adapter or endpoint, moving code across layers, wiring dependencies, or changing what delivery apps import.

The layer rules, boundaries, injection and review gate come from the shared `coding-clean-architecture` skill. This file maps them onto Marquise.

## Layers

| Layer | Path |
|---|---|
| Domain | `packages/marquise-core/src/marquise/domain/` |
| Application | `packages/marquise-core/src/marquise/application/` |
| Interface adapters | `packages/marquise-core/src/marquise/interface_adapters/` |
| Infrastructure | `packages/marquise-core/src/marquise/infrastructure/` |
| Composition root | `packages/marquise-core/src/marquise/infrastructure/di/` |
| Delivery | `apps/marquise-api`, `apps/marquise-cli` |

Inside `application/` are `use_cases/` (commands, `*Command`), `queries/` (`*Query`), `repositories/` (storage ports), `readers/` (read-model ports), `sources/` (the `SourceRegistry` port, `ShowtimeRow`, `MovieEnrichmentData`), `exceptions/`, and `page.py` (`Page[ItemT]`, `calculate_page_offset`). The metadata contracts live in `repositories/metadata_repository.py` and `repositories/movie_metadata_repository.py` ([docs/metadata-contracts.md](../../metadata-contracts.md)).

## Adapter layout

Group adapters by the application port they implement. Put a new adapter in the folder named after its port.

| Folder under `interface_adapters/` | Holds | Implements |
|---|---|---|
| `gateways/` | Every gateway `Protocol`, `GatewayError`, `GatewayPage`, conflict errors | Nothing. Infrastructure implements these |
| `repositories/` | `Postgres*Repository`, flat | `application/repositories/` |
| `readers/` | `Postgres*Reader` | `application/readers/` |
| `sources/` | `ScraperSourceRegistry`, one showtime adapter per source, the shared showtime parser | `application/sources/` |
| `metadata/` | The TMDB adapter | `application/repositories/metadata_repository.py` |
| `mappers.py` | Shared public mappers from gateway rows to entities and read models | |

Infrastructure implements the gateway protocols: `infrastructure/postgres/` (config, pool, database, `gateways/`), `infrastructure/sources/<name>.py` (one scraper each), `infrastructure/metadata/tmdb.py`, and `infrastructure/di/`.

- Gateway protocols live in `interface_adapters/gateways/`. Infrastructure imports contracts from there and nowhere else. Exception until moved: `CinemaReadGateway` and `SourceDefinitionReadGateway` still sit in `interface_adapters/readers/`.
- Gateways take `asyncpg.Pool` and a `schema: str` with no default. Only `infrastructure/` imports `asyncpg`. **Enforced:** `test_import_boundary.py`.
- Each scraper has its own protocol in `gateways/<name>_scraper.py` with its real arguments. See [docs/sources.md](../../sources.md).

### Reader pattern

A reader adapter in `readers/` wraps one injected read gateway, which returns plain rows. The adapter maps rows to the reader's DTOs through `mappers.py`. No SQL lives in `interface_adapters/`. The SQL lives in the matching class under `infrastructure/postgres/gateways/`.

### Reader DTOs

A reader port nests its DTOs, so each DTO is named through its reader: `CinemaReader.CinemaData`, `CinemaSourceAssignmentReader.CinemaSourceAssignmentData`. Do not declare a reader DTO at module level.

## Third-party packages

`domain/` and `application/` import the standard library, `marquise` and `rapidfuzz`, nothing else. Only `application/use_cases/match_movies.py` uses it: it calls `rapidfuzz.distance.DamerauLevenshtein` directly, with no wrapper port, and `domain/` imports no third-party package today. **Enforced:** `packages/marquise-core/tests/unit_tests/test_import_boundary.py`, whose allowlist holds `rapidfuzz` only.

## Public facade

Apps reach core only through `packages/marquise-core/src/marquise/__init__.py` (`__all__`):

```python
from marquise import create_factory_session

async with create_factory_session() as factory:
    query = factory.cinemas.get_cinema_query
    result = await query.execute(query.InputData(cinema_id="..."))
```

- Apps import only `marquise`, never `marquise.domain`, `marquise.application`, `marquise.interface_adapters` or `marquise.infrastructure`. **Enforced:** `packages/marquise-core/tests/unit_tests/test_import_boundary.py`.
- `interface_adapters/` never imports `asyncpg`. **Enforced:** the same test.
- Changing the facade means updating its snapshot. **Enforced:** `packages/marquise-core/tests/unit_tests/test_public_api.py`.
