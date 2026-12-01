# Metadata workflow contracts

Issue #358 defines the shared seam for parent #349. Imports, movie refresh and
movie merge use these contracts: `infrastructure/di/import_use_cases.py` wires
TmdbMetadataAdapter (`interface_adapters/metadata/tmdb.py`), `MarquiseFactory` exposes `refresh_movies_use_case` and
`merge_movies_use_case`, and the CLI runs `movie refresh`, `movie merge-preview`
and `movie merge-apply`.

## Ownership and signatures

Each contract lives with the code that owns it. Apps reach these types through
the `marquise` facade, which exports the two repository ports, or through a use
case's nested `InputData` and `OutputData`.

| Contract | Home |
|---|---|
| `MetadataRepository`, with nested `ProviderIdentity`, `PersonFact`, `TitleFact`, `LocalizedMovieMetadata`, `MovieMedia`, `MovieCertification`, `MetadataMovie`, `MetadataBatch` and `MatchReason` | `application/repositories/metadata_repository.py` |
| `MovieMetadataRepository`, with nested `Values`, `Snapshot`, `MergeRequest` and `MergeResult` | `application/repositories/movie_metadata_repository.py` |
| Per-movie enrichment policy, as private methods | `EnrichMoviesUseCase` and `RefreshMoviesUseCase` each own a copy. Refresh skips the already-enriched check |
| Enrich `MovieInput`, `InputData`, `OutputData` and `MovieResult` | Nested in `EnrichMoviesUseCase` |
| Refresh `InputData`, `OutputData` and `MovieResult` | Nested in `RefreshMoviesUseCase` |
| `MovieWorkflowConflictError` | `application/exceptions/movie.py` |

- `MetadataRepository` methods `search_movies(title, year=None)`,
  `search_people(name)`, `directed_movies(person)` and `movie_details(identity)`
  are async and return `MetadataBatch`. Adapters retrieve all relevant pages
  internally, preserve provider order and report incomplete retrieval. Details
  contain zero or one movie. Missing detail is an incomplete batch with a
  not_found failure.
- `MovieMetadataRepository` is a separate persistence port. It stays apart from
  `MovieRepository` and does not extend it. It uses string movie IDs and
  immutable snapshots. It supports get, explicit TMDB lookup, stable ordered TMDB
  enumeration, atomic metadata patches and guarded merge requests.
- `MergeMoviesUseCase` takes a `MovieMetadataRepository.MergeRequest` and returns
  a `MovieMetadataRepository.MergeResult`. It has no nested DTOs yet, so it stays
  in the `test_use_case_architecture.py` allowlist.

ProviderIdentity scopes opaque IDs, including person IDs. Titles include verified
translations. Person aliases belong to the identified person. Tuple order always
preserves provider order. Use cases own discovery sequencing, deduplication,
eligibility, ranking and locale/media/certification selection. There is no
fr-FR fallback or documented-rerelease exception in this contract.

MetadataBatch completeness covers the requested operation, including its pages
and requested facts, not the provider's entire catalogue. Missing optional facts
are empty tuples or None. Unknown/zero runtime remains raw evidence for policy
to assess. Failed pages may retain partial facts but cannot claim completeness.
An empty complete batch is genuine absence. MetadataFailure subclasses distinguish
unavailable, refused, rate limited, not found and invalid data failures. The use
case, not the failure, decides retryability: only outages and rate limits retry.

Match outcomes distinguish matched, unmatched, failed and incomplete. Only matched
carries an identity. No unmatched result authorizes metadata replacement.
During matching only unavailable and rate_limited stop the cinema. A candidate
whose details are not_found or invalid_data is set aside; a clear match among
the other candidates still wins, otherwise the movie is incomplete and imports
without an identity. A search that fails with not_found or invalid_data leaves
that movie incomplete too. Enrichment skips and logs only not_found and
invalid_data misses. Outages and unexpected errors propagate and stop the run.
Title conflicts retry with the release year appended and log the Movie ID and
conflicting title. Source
metadata and the original screening mapping title remain available to callers.
Provider facts never imply permission to assign a non-TMDB ID to tmdb_id.

Each cinema import reports its incomplete movies as skipped and its unmatched
movies as unmatched, with the raw title and a reason from a fixed list
(MatchReason): the failure class name for the failed TMDB check
(`MetadataPaginationError`, `MetadataMalformedJsonError`,
`MetadataEndpointCheckError`, `MetadataDetailMappingError`),
`MetadataNotFoundError`, `MetadataInvalidDataError` when no check is named,
`uncertain` when no failure explains an incomplete match, and `no_match` for
unmatched movies. `marquise import all` prints that report in the job log for each cinema with any, then once for the
run, each as counts by reason followed by the skipped and unmatched lists. The
job exits with an error only when a cinema fails outright, never because movies
were skipped or unmatched.

Movie.tmdb_id means confirmed TMDB identity. Movie.metadata_enriched_at is the
last successful enrichment timestamp, defaulting to None for existing callers.
A failed refresh preserves both existing values and the last successful stamp.
No per-field provenance or generic identity tables are introduced.

MovieMetadataRepository.Values is a selected patch, with None meaning preserve. Callers
select usable values before persistence. update_metadata atomically checks the
expected revision, updates stable-ID fields and records successful enrichment.
Stale/conflicting writes raise MovieWorkflowConflictError. Revisions must change
when metadata or references change. Missing get/identity lookup returns None.
Refresh selects one movie or all confirmed TMDB movies and returns ordered
per-movie outcomes. An unlinked or missing explicit target is an application
error, never a successful empty refresh.

A MergeRequest without approved_snapshot is a dry run. Its snapshot must
include the survivor and every duplicate. Apply rechecks the approved state,
all references and screening collisions in one transaction. Preserve the linked
survivor and screening IDs, move all references, then delete unreferenced
movies. A missing/stale/conflicting target or unresolved reference returns blocked
with reasons and no writes. This contract grants no live merge approval.

## Verification

Imports, factory composition and CLI commands use these contracts. Offline tests
can copy the autospec examples in
`packages/marquise-core/tests/unit_tests/application/repositories/` and
`packages/marquise-core/tests/unit_tests/application/use_cases/test_movie_enrichment.py`.
No live provider or database is needed to exercise those seams.
