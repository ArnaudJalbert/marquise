# Showtime sources

How scrapers, adapters, and the registry fit together. Per-source detail lives
in each `infrastructure/sources/<name>.py` module docstring.

See also the [architecture rules](agents/rules/architecture.md).

---

## Pattern

Each source has three parts:

1. **Scraper** (`packages/marquise-core/src/marquise/infrastructure/sources/<name>.py`)
   — HTTP/API I/O, returns plain dict rows (`ShowtimeRow` shape).
2. **Scraper protocol** (`packages/marquise-core/src/marquise/interface_adapters/gateways/<name>_scraper.py`)
   — a `<Name>Scraper` `Protocol` with that scraper's real `fetch_showtimes` and
   `fetch_movie_detail` arguments. Each adapter depends on its own protocol, so
   the type checker flags argument drift between adapter and scraper.
3. **Adapter** (`packages/marquise-core/src/marquise/interface_adapters/sources/<name>.py`)
   — implements `SourceAdapter` protocol; delegates to the scraper gateway and
   returns `list[ShowtimeRow]` and `MovieEnrichmentData | None`. Every adapter
   parses scraper dicts with the shared parser in
   `interface_adapters/sources/showtime_parser.py`, which skips rows with no
   showtime or a blank title.

The **registry** port is `SourceRegistry` in `application/sources/`, beside
`ShowtimeRow` and `MovieEnrichmentData`. `ScraperSourceRegistry`
(`interface_adapters/sources/scraper_source_registry.py`) implements it. It only
registers adapters by source name and looks them up. Dedicated wiring in
`infrastructure/di/source_registry.py` registers adapters at startup.

Use cases call the `SourceRegistry` port — they never import scrapers directly.

---

## Current sources

| Name | Scraper | Protocol | Adapter |
|------|---------|----------|---------|
| `cineplex` | `infrastructure/sources/cineplex.py` | `interface_adapters/gateways/cineplex_scraper.py` | `interface_adapters/sources/cineplex.py` |
| `cinemacinema` | `infrastructure/sources/cinemacinema.py` | `interface_adapters/gateways/cinemacinema_scraper.py` | `interface_adapters/sources/cinemacinema.py` |
| `cinemapublic` | `infrastructure/sources/cinemapublic.py` | `interface_adapters/gateways/cinemapublic_scraper.py` | `interface_adapters/sources/cinemapublic.py` |
| `cinestarz` | `infrastructure/sources/cinestarz.py` | `interface_adapters/gateways/cinestarz_scraper.py` | `interface_adapters/sources/cinestarz.py` |
| `cinemamoderne` | `infrastructure/sources/cinemamoderne.py` | `interface_adapters/gateways/cinemamoderne_scraper.py` | `interface_adapters/sources/cinemamoderne.py` |
| `cinematheque` | `infrastructure/sources/cinematheque.py` | `interface_adapters/gateways/cinematheque_scraper.py` | `interface_adapters/sources/cinematheque.py` |
| `outremont` | `infrastructure/sources/outremont.py` | `interface_adapters/gateways/outremont_scraper.py` | `interface_adapters/sources/outremont.py` |

All paths relative to `packages/marquise-core/src/marquise/`. TMDB is a movie metadata provider, not a showtime source, so it lives under `metadata/` ([docs/providers/tmdb-metadata.md](providers/tmdb-metadata.md)).

Showtimes must emit UTC ISO 8601 timestamps — use
`infrastructure/sources/_timezone.py` for Montreal-local sources.

---

## Adding a source

1. Add scraper as `infrastructure/sources/<name>.py`.
2. Add its protocol as `interface_adapters/gateways/<name>_scraper.py`,
   mirroring the scraper's method arguments.
3. Add adapter under `interface_adapters/sources/<name>.py`
   implementing `SourceAdapter` (see `base.py`) and taking the protocol. Pass
   scraper output through `to_showtime_rows` and `to_movie_enrichment` from `showtime_parser.py`.
4. Register in `infrastructure/di/source_registry.py`. This wiring is the only
   check that the scraper matches its protocol: `ty check` in CI fails there on
   drift.
5. Unit-test the adapter with `create_autospec(<Name>Scraper, instance=True)`.
   This checks the adapter against the protocol, not the real scraper.
6. Add integration coverage only if the scraper needs real network validation.

Do not put HTTP or SQL in use cases or repository adapters.
