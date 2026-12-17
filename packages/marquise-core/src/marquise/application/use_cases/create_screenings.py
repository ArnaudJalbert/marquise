"""Command use case: create or update a batch of screenings."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from marquise.application.exceptions import (
    ScreeningExternalIdConflictError,
    ScreeningUpdateNotFoundError,
)
from marquise.application.exceptions.screening import (
    ScreeningImportRetryExhaustedError,
    ScreeningWriteConflictError,
)
from marquise.application.repositories import ScreeningRepository
from marquise.domain.entities import Cinema, Movie, Screening
from marquise.domain.value_objects import CinemaId, MovieId, ScreeningId, Showtime

logger = logging.getLogger(__name__)


class CreateScreeningsCommand:
    """Create or update screenings for every row in a batch.

    Each input carries its Movie and Cinema identity. Persisted candidates
    determine updates and eligible moves. Native-key conflicts are skipped
    per row; stale writes reload and reevaluate with bounded retries.
    """

    _MAX_ATTEMPTS = 3
    _IDENTITY_TAKEN = "A screening already exists for the rescheduled identity"

    @dataclass(frozen=True, slots=True)
    class ScreeningInput:
        movie_id: str
        movie_title: str
        cinema_id: str
        cinema_name: str
        showtime: datetime
        external_id: str | None = None
        source_name: str | None = None
        ticket_url: str | None = None
        room: str | None = None
        language: str | None = None

        def __post_init__(self) -> None:
            for name in ("movie_id", "movie_title", "cinema_id", "cinema_name"):
                if not isinstance(getattr(self, name), str):
                    raise TypeError(f"{name} must be a string")
            if not isinstance(self.showtime, datetime):
                raise TypeError("showtime must be a datetime")
            optional = ("external_id", "source_name", "ticket_url", "room", "language")
            for name in optional:
                if not isinstance(getattr(self, name), str | None):
                    raise TypeError(f"{name} must be a string or None")
            if not self.movie_id.strip():
                raise ValueError("movie_id must not be empty")
            if not self.movie_title.strip():
                raise ValueError("movie_title must not be empty")
            if not self.cinema_id.strip():
                raise ValueError("cinema_id must not be empty")
            if not self.cinema_name.strip():
                raise ValueError("cinema_name must not be empty")
            if self.showtime.tzinfo is None:
                raise ValueError("showtime must be timezone-aware")

    @dataclass(frozen=True, slots=True)
    class InputData:
        screenings: tuple[CreateScreeningsCommand.ScreeningInput, ...]

        def __post_init__(self) -> None:
            if not isinstance(self.screenings, tuple):
                raise TypeError("screenings must be a tuple")
            for screening in self.screenings:
                if not isinstance(screening, CreateScreeningsCommand.ScreeningInput):
                    raise TypeError("screenings must only contain ScreeningInput")

    @dataclass(frozen=True, slots=True)
    class ScreeningOutcome:
        """What happened to one input screening.

        Attributes:
            status: Created new, updated in place, moved to a new showtime, or
                skipped because of a native-key conflict.
            screening_id: The ID of the stored screening, or None when skipped.
        """

        status: Literal["created", "updated", "rescheduled", "skipped"]
        screening_id: str | None

    @dataclass(frozen=True, slots=True)
    class OutputData:
        """One outcome per input screening, in input order."""

        screenings: tuple[CreateScreeningsCommand.ScreeningOutcome, ...]

    @dataclass(frozen=True, slots=True)
    class NativeKey:
        cinema_id: CinemaId
        external_id: str

    @dataclass(frozen=True, slots=True)
    class Performance:
        movie_id: MovieId
        showtime: datetime
        source_name: str | None

    @dataclass(frozen=True, slots=True)
    class PlannedWrite:
        proposed: Screening
        status: Literal["created", "updated", "rescheduled"]

    def __init__(self, screening_repository: ScreeningRepository) -> None:
        self._screening_repository = screening_repository

    async def execute(self, input_data: InputData) -> OutputData:
        """Create or update each screening, skipping native-key conflicts.

        Rows run concurrently. Every row finishes before an unexpected failure
        propagates, so running the batch again is safe.

        Args:
            input_data: The screenings to save, each with its movie and cinema.

        Returns:
            One outcome per input screening, in input order.

        Raises:
            ScreeningImportRetryExhaustedError: If a row keeps losing checked
                writes to concurrent changes.
        """
        screenings = tuple(
            Screening(
                id=ScreeningId(value=uuid4().hex),
                movie=Movie(id=MovieId(value=row.movie_id), title=row.movie_title),
                cinema=Cinema(id=CinemaId(value=row.cinema_id), name=row.cinema_name),
                showtime=Showtime(value=row.showtime),
                external_id=row.external_id,
                source_name=row.source_name,
                ticket_url=row.ticket_url,
                room=row.room,
                language=row.language,
            )
            for row in input_data.screenings
        )
        logger.info("Processing %d screening inputs", len(screenings))
        ambiguous_keys = self._find_ambiguous_keys(screenings)
        outcomes = await self._save_all(screenings, ambiguous_keys)
        self._log_summary(outcomes)
        return self.OutputData(screenings=outcomes)

    @classmethod
    def _find_ambiguous_keys(
        cls, screenings: tuple[Screening, ...]
    ) -> frozenset[NativeKey]:
        """Find native keys the batch gives to more than one performance."""
        performances: dict[
            CreateScreeningsCommand.NativeKey, set[CreateScreeningsCommand.Performance]
        ] = {}
        for screening in screenings:
            if screening.external_id:
                key = cls.NativeKey(screening.cinema.id, screening.external_id)
                performances.setdefault(key, set()).add(cls._performance(screening))
        return frozenset(key for key, found in performances.items() if len(found) > 1)

    @classmethod
    def _performance(cls, screening: Screening) -> Performance:
        return cls.Performance(
            movie_id=screening.movie.id,
            showtime=screening.showtime.value.astimezone(UTC),
            source_name=screening.source_name,
        )

    async def _save_all(
        self,
        screenings: tuple[Screening, ...],
        ambiguous_keys: frozenset[NativeKey],
    ) -> tuple[ScreeningOutcome, ...]:
        """Save every row, then raise the first unexpected failure in input order."""
        results = await asyncio.gather(
            *(
                self._save_or_skip(screening, ambiguous_keys)
                for screening in screenings
            ),
            return_exceptions=True,
        )
        return self._raise_first_failure(results)

    @staticmethod
    def _raise_first_failure(
        results: list[ScreeningOutcome | BaseException],
    ) -> tuple[ScreeningOutcome, ...]:
        """Raise the first failure in input order, or return every outcome."""
        for result in results:
            if isinstance(result, BaseException):
                raise result
        return tuple(
            result for result in results if not isinstance(result, BaseException)
        )

    async def _save_or_skip(
        self, screening: Screening, ambiguous_keys: frozenset[NativeKey]
    ) -> ScreeningOutcome:
        """Save one row, or skip it when its native key conflicts."""
        try:
            self._reject_ambiguous(screening, ambiguous_keys)
            return await self._save(screening)
        except (
            ScreeningExternalIdConflictError,
            ScreeningUpdateNotFoundError,
        ) as error:
            self._log_skip(screening, error)
            return self.ScreeningOutcome(status="skipped", screening_id=None)

    @classmethod
    def _reject_ambiguous(
        cls, screening: Screening, ambiguous_keys: frozenset[NativeKey]
    ) -> None:
        if not screening.external_id:
            return
        if cls.NativeKey(screening.cinema.id, screening.external_id) in ambiguous_keys:
            raise ScreeningExternalIdConflictError(
                "Ambiguous external-ID ownership in incoming batch"
            )

    async def _save(self, screening: Screening) -> ScreeningOutcome:
        """Commit one row, reloading and reevaluating after a stale write."""
        candidates: tuple[Screening, ...] = ()
        for _ in range(self._MAX_ATTEMPTS):
            candidates = await self._read_candidates(screening, candidates)
            outcome = await self._try_commit(screening, candidates)
            if outcome is not None:
                return outcome
        raise ScreeningImportRetryExhaustedError(
            f"Screening import exhausted {self._MAX_ATTEMPTS} checked-write attempts"
        )

    async def _read_candidates(
        self, screening: Screening, previous: tuple[Screening, ...]
    ) -> tuple[Screening, ...]:
        """Read the stored rows this row may update, refusing vanished ones."""
        candidates = await self._screening_repository.read_import_candidates(screening)
        if previous and not candidates:
            raise ScreeningUpdateNotFoundError(
                "Screening disappeared or changed ownership before import commit"
            )
        return candidates

    async def _try_commit(
        self, screening: Screening, candidates: tuple[Screening, ...]
    ) -> ScreeningOutcome | None:
        """Commit the planned write, or return None when stored rows changed."""
        planned = self._plan_write(screening, candidates)
        try:
            saved = await self._screening_repository.commit_import(
                planned.proposed, incoming=screening, expected=candidates
            )
        except ScreeningWriteConflictError:
            logger.debug("Stored screenings changed, retrying %s", screening)
            return None
        return self.ScreeningOutcome(status=planned.status, screening_id=saved.id.value)

    @classmethod
    def _plan_write(
        cls, screening: Screening, candidates: tuple[Screening, ...]
    ) -> PlannedWrite:
        """Decide whether the row creates, updates or moves a screening."""
        owner = cls._find_native_owner(screening, candidates)
        match = cls._find_identity_match(screening, candidates)
        if owner is not None and match is not None and owner.id != match.id:
            raise ScreeningExternalIdConflictError(cls._IDENTITY_TAKEN)
        if match is not None:
            return cls.PlannedWrite(cls._merge_metadata(screening, match), "updated")
        if owner is not None:
            return cls._plan_reschedule(screening, owner)
        return cls.PlannedWrite(cls._new_screening(screening), "created")

    @classmethod
    def _find_native_owner(
        cls, screening: Screening, candidates: tuple[Screening, ...]
    ) -> Screening | None:
        owners = tuple(
            stored
            for stored in candidates
            if screening.external_id and stored.external_id == screening.external_id
        )
        return cls._at_most_one(owners)

    @classmethod
    def _find_identity_match(
        cls, screening: Screening, candidates: tuple[Screening, ...]
    ) -> Screening | None:
        matches = tuple(
            stored
            for stored in candidates
            if stored.movie.id == screening.movie.id
            and stored.cinema.id == screening.cinema.id
            and stored.showtime.value.astimezone(UTC)
            == screening.showtime.value.astimezone(UTC)
        )
        return cls._at_most_one(matches)

    @staticmethod
    def _at_most_one(stored: tuple[Screening, ...]) -> Screening | None:
        if len(stored) > 1:
            raise ScreeningExternalIdConflictError("Ambiguous ownership")
        return stored[0] if stored else None

    @classmethod
    def _plan_reschedule(cls, screening: Screening, owner: Screening) -> PlannedWrite:
        if not owner.can_reschedule_to(screening):
            raise ScreeningExternalIdConflictError(
                "Reschedule refused: Movie, native ID, source provenance "
                "or Montreal calendar day differs"
            )
        return cls.PlannedWrite(cls._merge_metadata(screening, owner), "rescheduled")

    @staticmethod
    def _new_screening(screening: Screening) -> Screening:
        """Store an empty native ID as no native ID."""
        return replace(screening, external_id=screening.external_id or None)

    @classmethod
    def _merge_metadata(cls, screening: Screening, stored: Screening) -> Screening:
        """Apply supplied metadata to the stored row, keeping what is omitted."""
        cls._require_same_source(screening, stored)
        return replace(
            stored,
            showtime=screening.showtime,
            external_id=screening.external_id or stored.external_id,
            source_name=cls._merged_source_name(screening, stored),
            ticket_url=screening.ticket_url
            if screening.ticket_url is not None
            else stored.ticket_url,
            room=screening.room if screening.room is not None else stored.room,
            language=screening.language
            if screening.language is not None
            else stored.language,
        )

    @staticmethod
    def _require_same_source(screening: Screening, stored: Screening) -> None:
        if (
            screening.source_name is not None
            and stored.source_name is not None
            and screening.source_name != stored.source_name
        ):
            raise ScreeningExternalIdConflictError(
                "Metadata update refused: source provenance differs"
            )

    @staticmethod
    def _merged_source_name(screening: Screening, stored: Screening) -> str | None:
        """Keep native-ID provenance: a new native ID drops an unknown source."""
        if not screening.external_id:
            return stored.source_name
        if screening.source_name is not None:
            return screening.source_name
        if screening.external_id != stored.external_id:
            return None
        return stored.source_name

    @staticmethod
    def _log_skip(screening: Screening, reason: Exception) -> None:
        logger.warning(
            "Skipped screening: cinema_id=%s movie_id=%s showtime=%s "
            "external_id=%r reason=%s",
            screening.cinema.id.value,
            screening.movie.id.value,
            screening.showtime.value.isoformat(),
            screening.external_id,
            reason,
        )

    @staticmethod
    def _log_summary(outcomes: tuple[ScreeningOutcome, ...]) -> None:
        skipped = sum(1 for outcome in outcomes if outcome.status == "skipped")
        logger.info(
            "Screenings: %d created or updated, %d skipped",
            len(outcomes) - skipped,
            skipped,
        )
