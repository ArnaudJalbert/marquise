"""Tests for source-management DI wiring."""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec

from marquise.application.repositories import CinemaRepository
from marquise.application.use_cases.assign_source import AssignSourceUseCase
from marquise.application.use_cases.create_source import CreateSourceUseCase
from marquise.application.use_cases.delete_source import DeleteSourceCommand
from marquise.application.use_cases.unassign_source import UnassignSourceUseCase
from marquise.infrastructure.di.source_management import (
    build_assign_source_use_case,
    build_create_source_use_case,
    build_delete_source_command,
    build_unassign_source_use_case,
)


def test_source_definition_builders_use_supplied_pool_and_schema() -> None:
    """Source definition use cases share explicit pool and schema inputs."""
    pool = MagicMock()

    create_source = build_create_source_use_case(pool, "test_schema")
    delete_source = build_delete_source_command(pool, "test_schema")

    assert isinstance(create_source, CreateSourceUseCase)
    assert isinstance(delete_source, DeleteSourceCommand)
    repositories = (
        create_source.source_repository,
        delete_source._source_repository,
    )
    for repository in repositories:
        gateway = repository._gateway
        assert gateway._pool is pool
        assert gateway._table == '"test_schema".source_definitions'
    pool.acquire.assert_not_called()


def test_assignment_builders_wire_explicit_collaborators() -> None:
    """Assignment use cases receive supplied cinema repository, pool, and schema."""
    pool = MagicMock()
    cinema_repository = create_autospec(CinemaRepository, instance=True)

    assign = build_assign_source_use_case(pool, "test_schema", cinema_repository)
    unassign = build_unassign_source_use_case(pool, "test_schema")

    assert isinstance(assign, AssignSourceUseCase)
    assert isinstance(unassign, UnassignSourceUseCase)
    assert assign.cinema_repository is cinema_repository
    assert assign.source_definition_repository._gateway._pool is pool
    for use_case in (assign, unassign):
        assert use_case.assignment_repository._gateway._pool is pool
        assert use_case.assignment_repository._gateway._schema == "test_schema"
    pool.acquire.assert_not_called()
