"""Tests for cinema update CLI command."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, create_autospec

import pytest

from conftest import make_cinema_data, mock_use_case, patch_questionary
from marquise import (
    CinemaNotFoundError,
    GetCinemaQuery,
    ListCinemasQuery,
    UpdateCinemaCommand,
)
from marquise_cli.cinema_commands.update_command import run_update


@pytest.fixture
def mock_update_command() -> MagicMock:
    """Provide a mocked UpdateCinemaCommand that returns the cinema's ID."""
    command = mock_use_case(UpdateCinemaCommand)
    command.execute.return_value = UpdateCinemaCommand.OutputData(cinema_id="cin-001")
    return command


@pytest.fixture
def mock_get_cinema_query() -> MagicMock:
    """Provide a mocked query that reads the updated cinema back."""
    query = create_autospec(GetCinemaQuery, instance=True)
    query.execute = AsyncMock(
        return_value=GetCinemaQuery.OutputData(
            id="cin-001",
            name="Updated Name",
            address="456 New Ave",
            city="Montreal",
            website="https://example.com",
        )
    )
    query.InputData = GetCinemaQuery.InputData
    return query


def _update_setup(
    mock_factory: MagicMock,
    mock_list_cinemas_query: MagicMock,
    mock_update_command: MagicMock,
    cinema: ListCinemasQuery.CinemaData | None = None,
) -> ListCinemasQuery.CinemaData:
    """Wire update command collaborators with one cinema."""
    cinema = cinema or make_cinema_data()
    mock_list_cinemas_query.execute.return_value = ListCinemasQuery.OutputData(
        cinemas=[cinema], total=1
    )
    mock_factory.cinemas.list_cinemas_query = mock_list_cinemas_query
    mock_factory.cinemas.update_cinema_command = mock_update_command
    return cinema


@pytest.mark.asyncio
async def test_cinema_update_success(
    mock_factory: MagicMock,
    mock_list_cinemas_query: MagicMock,
    mock_update_command: MagicMock,
    mock_get_cinema_query: MagicMock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Cinema update runs the command, then prints the cinema read back by ID."""
    cinema = _update_setup(mock_factory, mock_list_cinemas_query, mock_update_command)
    mock_factory.cinemas.get_cinema_query = mock_get_cinema_query
    with patch_questionary("marquise_cli.cinema_commands.update_command") as mock_q:
        mock_q.select.return_value.ask_async = AsyncMock(return_value=cinema)
        mock_q.checkbox.return_value.ask_async = AsyncMock(
            return_value=["name", "address"]
        )
        mock_q.text.return_value.ask_async = AsyncMock(
            side_effect=["Updated Name", "456 New Ave"]
        )
        await run_update(mock_factory)

    captured = capsys.readouterr()
    assert "Cinema updated:" in captured.out
    assert "ID:      cin-001" in captured.out
    assert "Name:    Updated Name" in captured.out
    assert "Address: 456 New Ave" in captured.out
    mock_get_cinema_query.execute.assert_awaited_once_with(
        GetCinemaQuery.InputData(cinema_id="cin-001")
    )
    mock_list_cinemas_query.execute.assert_awaited_once_with(
        ListCinemasQuery.InputData(page=1, size=100)
    )
    mock_update_command.execute.assert_awaited_once_with(
        UpdateCinemaCommand.InputData(
            "cin-001", "Updated Name", "456 New Ave", "Montreal", "https://example.com"
        )
    )


@pytest.mark.asyncio
async def test_cinema_update_clear_optional_field(
    mock_factory: MagicMock,
    mock_list_cinemas_query: MagicMock,
    mock_update_command: MagicMock,
    mock_get_cinema_query: MagicMock,
) -> None:
    """Verify cinema update supports clearing optional fields."""
    cinema = _update_setup(mock_factory, mock_list_cinemas_query, mock_update_command)
    mock_factory.cinemas.get_cinema_query = mock_get_cinema_query
    with patch_questionary("marquise_cli.cinema_commands.update_command") as mock_q:
        mock_q.select.return_value.ask_async = AsyncMock(return_value=cinema)
        mock_q.checkbox.return_value.ask_async = AsyncMock(return_value=["address"])
        mock_q.text.return_value.ask_async = AsyncMock(return_value="")
        await run_update(mock_factory)

    mock_update_command.execute.assert_awaited_once_with(
        UpdateCinemaCommand.InputData(
            "cin-001", "Test Cinema", None, "Montreal", "https://example.com"
        )
    )


@pytest.mark.parametrize("selection", [None, "__exit__"])
@pytest.mark.asyncio
async def test_cinema_update_cancelled_at_select(
    selection: str | None,
    mock_factory: MagicMock,
    mock_list_cinemas_query: MagicMock,
    mock_update_command: MagicMock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify cinema selection cancellation performs no update."""
    _update_setup(mock_factory, mock_list_cinemas_query, mock_update_command)
    with patch_questionary("marquise_cli.cinema_commands.update_command") as mock_q:
        mock_q.select.return_value.ask_async = AsyncMock(return_value=selection)
        await run_update(mock_factory)

    captured = capsys.readouterr()
    assert "Cancelled." in captured.out
    mock_update_command.execute.assert_not_awaited()


@pytest.mark.parametrize("fields", [None, []])
@pytest.mark.asyncio
async def test_cinema_update_cancelled_at_fields(
    fields: list[str] | None,
    mock_factory: MagicMock,
    mock_list_cinemas_query: MagicMock,
    mock_update_command: MagicMock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify empty field selection performs no update."""
    cinema = _update_setup(mock_factory, mock_list_cinemas_query, mock_update_command)
    with patch_questionary("marquise_cli.cinema_commands.update_command") as mock_q:
        mock_q.select.return_value.ask_async = AsyncMock(return_value=cinema)
        mock_q.checkbox.return_value.ask_async = AsyncMock(return_value=fields)
        await run_update(mock_factory)

    captured = capsys.readouterr()
    assert "No fields selected. Cancelled." in captured.out
    mock_update_command.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_cinema_update_cancelled_at_value(
    mock_factory: MagicMock,
    mock_list_cinemas_query: MagicMock,
    mock_update_command: MagicMock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify field-value cancellation performs no update."""
    cinema = _update_setup(mock_factory, mock_list_cinemas_query, mock_update_command)
    with patch_questionary("marquise_cli.cinema_commands.update_command") as mock_q:
        mock_q.select.return_value.ask_async = AsyncMock(return_value=cinema)
        mock_q.checkbox.return_value.ask_async = AsyncMock(return_value=["name"])
        mock_q.text.return_value.ask_async = AsyncMock(return_value=None)
        await run_update(mock_factory)

    captured = capsys.readouterr()
    assert "Cancelled." in captured.out
    mock_update_command.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_cinema_update_no_cinemas(
    mock_factory: MagicMock,
    mock_list_cinemas_query: MagicMock,
    mock_update_command: MagicMock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify empty cinema list is reported clearly."""
    mock_list_cinemas_query.execute.return_value = ListCinemasQuery.OutputData(
        cinemas=[], total=0
    )
    mock_factory.cinemas.list_cinemas_query = mock_list_cinemas_query
    mock_factory.cinemas.update_cinema_command = mock_update_command

    await run_update(mock_factory)

    captured = capsys.readouterr()
    assert "No cinemas available." in captured.out
    mock_update_command.execute.assert_not_awaited()


@pytest.mark.parametrize(
    "error",
    [ValueError("name must not be empty"), CinemaNotFoundError("cinema was not found")],
)
@pytest.mark.asyncio
async def test_cinema_update_failure(
    error: Exception,
    mock_factory: MagicMock,
    mock_list_cinemas_query: MagicMock,
    mock_update_command: MagicMock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify documented update errors reach stderr with exit code one."""
    cinema = _update_setup(mock_factory, mock_list_cinemas_query, mock_update_command)
    mock_update_command.execute.side_effect = error
    with (
        patch_questionary("marquise_cli.cinema_commands.update_command") as mock_q,
        pytest.raises(SystemExit),
    ):
        mock_q.select.return_value.ask_async = AsyncMock(return_value=cinema)
        mock_q.checkbox.return_value.ask_async = AsyncMock(return_value=["name"])
        mock_q.text.return_value.ask_async = AsyncMock(return_value="New Name")
        await run_update(mock_factory)

    captured = capsys.readouterr()
    assert f"Failed to update cinema: {error}" in captured.err


@pytest.mark.asyncio
async def test_cinema_update_unexpected_failure_propagates(
    mock_factory: MagicMock,
    mock_list_cinemas_query: MagicMock,
    mock_update_command: MagicMock,
) -> None:
    """Verify unexpected update failures propagate."""
    cinema = _update_setup(mock_factory, mock_list_cinemas_query, mock_update_command)
    mock_update_command.execute.side_effect = RuntimeError("database unavailable")
    with (
        patch_questionary("marquise_cli.cinema_commands.update_command") as mock_q,
        pytest.raises(RuntimeError, match="database unavailable"),
    ):
        mock_q.select.return_value.ask_async = AsyncMock(return_value=cinema)
        mock_q.checkbox.return_value.ask_async = AsyncMock(return_value=["name"])
        mock_q.text.return_value.ask_async = AsyncMock(return_value="New Name")
        await run_update(mock_factory)


@pytest.mark.asyncio
async def test_cinema_update_read_back_failure_propagates(
    mock_factory: MagicMock,
    mock_list_cinemas_query: MagicMock,
    mock_update_command: MagicMock,
    mock_get_cinema_query: MagicMock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A failed read-back raises after one update and prints no cinema."""
    cinema = _update_setup(mock_factory, mock_list_cinemas_query, mock_update_command)
    mock_get_cinema_query.execute.side_effect = RuntimeError("database unavailable")
    mock_factory.cinemas.get_cinema_query = mock_get_cinema_query
    with (
        patch_questionary("marquise_cli.cinema_commands.update_command") as mock_q,
        pytest.raises(RuntimeError, match="database unavailable"),
    ):
        mock_q.select.return_value.ask_async = AsyncMock(return_value=cinema)
        mock_q.checkbox.return_value.ask_async = AsyncMock(return_value=["name"])
        mock_q.text.return_value.ask_async = AsyncMock(return_value="New Name")
        await run_update(mock_factory)

    mock_update_command.execute.assert_awaited_once()
    assert "Cinema updated:" not in capsys.readouterr().out
