"""Parse scraper output into the application's typed source rows.

Every showtime adapter passes its scraper's plain dicts through here, so
one place decides how a raw row becomes a ``ShowtimeRow`` and a raw detail
becomes ``MovieEnrichmentData``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from marquise.application.sources import MovieEnrichmentData, ShowtimeRow
from marquise.interface_adapters.mappers import to_aware_utc


# Any: scrapers return untyped JSON-like dicts; this module is where they get typed.
def to_showtime_rows(raw_rows: list[dict[str, Any]]) -> list[ShowtimeRow]:
    """Convert scraper rows to ``ShowtimeRow``s.

    Rows with no showtime or a blank movie title are skipped.

    Args:
        raw_rows: Plain dicts returned by a scraper.

    Returns:
        One ``ShowtimeRow`` per listed row, in scraper order.

    Raises:
        ValueError: If a showtime string cannot be parsed.
    """
    return [_to_showtime_row(row) for row in raw_rows if _is_listed(row)]


def to_movie_enrichment(raw_detail: dict[str, Any]) -> MovieEnrichmentData:
    """Convert a scraper movie detail dict to ``MovieEnrichmentData``.

    Args:
        raw_detail: A non-empty plain dict returned by a scraper.

    Returns:
        The typed enrichment, with list fields as tuples.
    """
    return MovieEnrichmentData(
        description=raw_detail.get("description"),
        directors=_to_names(raw_detail.get("directors")),
        cast=_to_names(raw_detail.get("cast")),
        duration_minutes=raw_detail.get("duration_minutes"),
        release_year=raw_detail.get("release_year"),
        origin_countries=_to_names(raw_detail.get("origin_countries")),
        poster_url=raw_detail.get("poster_url"),
        trailer_url=raw_detail.get("trailer_url"),
        genres=_to_names(raw_detail.get("genres")),
        rating=raw_detail.get("rating"),
        original_title=raw_detail.get("original_title"),
        identity_title=raw_detail.get("identity_title"),
    )


def _is_listed(row: dict[str, Any]) -> bool:
    """Return whether a scraper row has a showtime and a non-blank title."""
    title = row.get("movie_title")
    return bool(row.get("showtime")) and bool(title and title.strip())


def _to_showtime_row(row: dict[str, Any]) -> ShowtimeRow:
    """Convert one listed scraper row to a ``ShowtimeRow``."""
    room = row.get("room")
    return ShowtimeRow(
        movie_title=row["movie_title"],
        showtime=_parse_showtime(row["showtime"]),
        identifier=row.get("identifier"),
        external_id=row.get("external_id"),
        ticket_url=row.get("ticket_url"),
        room=None if room is None else str(room),
        language=row.get("language"),
    )


def _parse_showtime(raw: str) -> datetime:
    """Parse ISO 8601 or ``YYYY-MM-DDTH:MM AM/PM`` into an aware UTC datetime.

    Naive input is taken as UTC.
    """
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        parsed = datetime.strptime(raw, "%Y-%m-%dT%I:%M %p")
    return to_aware_utc(parsed)


def _to_names(value: object) -> tuple[str, ...] | None:
    """Convert a scraper name list to a stripped tuple, or ``None`` when empty."""
    if not isinstance(value, (list, tuple)):
        return None
    names = tuple(str(name).strip() for name in value if name)
    return names or None
