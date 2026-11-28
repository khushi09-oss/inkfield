"""Schemas and their immutable versions. There is deliberately no update or delete."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, NoReturn

from sqlalchemy import (
    Column,
    Connection,
    DateTime,
    Engine,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    func,
    insert,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError

metadata = MetaData(naming_convention={"pk": "pk_%(table_name)s"})

schema_table = Table(
    "schema",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid.uuid4),
    Column("name", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("name", name="uq_schema_name"),
)

version_table = Table(
    "schema_version",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid.uuid4),
    Column(
        "schema_id",
        Uuid,
        ForeignKey("schema.id", name="fk_schema_version_schema_id"),
        nullable=False,
    ),
    Column("version", Integer, nullable=False),
    Column("definition", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("schema_id", "version", name="uq_schema_version_schema_id_version"),
)

_UNIQUE_VIOLATION = "23505"


class SchemaNotFound(Exception):
    pass


class SchemaConflict(Exception):
    """The name is taken, or another save took the same version number first."""


@dataclass(frozen=True)
class SchemaSummary:
    name: str
    latest_version: int


@dataclass(frozen=True)
class VersionInfo:
    version: int
    created_at: datetime


@dataclass(frozen=True)
class SchemaVersion:
    name: str
    version: int
    definition: dict[str, Any]
    created_at: datetime


def create_schema(engine: Engine, name: str, definition: dict[str, Any]) -> SchemaVersion:
    """Create a schema and its version 1 together, or neither."""
    schema_id = uuid.uuid4()
    try:
        with engine.begin() as connection:
            connection.execute(insert(schema_table).values(id=schema_id, name=name))
            return _insert_version(connection, schema_id, name, 1, definition)
    except IntegrityError as error:
        _raise_conflict(error)


def add_version(engine: Engine, name: str, definition: dict[str, Any]) -> SchemaVersion:
    """Add the next version. The unique constraint settles simultaneous saves."""
    try:
        with engine.begin() as connection:
            schema_id = _schema_id(connection, name)
            latest = connection.execute(
                select(func.max(version_table.c.version)).where(
                    version_table.c.schema_id == schema_id
                )
            ).scalar_one()
            return _insert_version(connection, schema_id, name, latest + 1, definition)
    except IntegrityError as error:
        _raise_conflict(error)


def list_schemas(engine: Engine) -> list[SchemaSummary]:
    query = (
        select(schema_table.c.name, func.max(version_table.c.version))
        .join(version_table)
        .group_by(schema_table.c.name)
        .order_by(schema_table.c.name)
    )
    with engine.connect() as connection:
        return [SchemaSummary(name, latest) for name, latest in connection.execute(query)]


def list_versions(engine: Engine, name: str) -> list[VersionInfo]:
    with engine.connect() as connection:
        schema_id = _schema_id(connection, name)
        query = (
            select(version_table.c.version, version_table.c.created_at)
            .where(version_table.c.schema_id == schema_id)
            .order_by(version_table.c.version)
        )
        return [VersionInfo(version, created) for version, created in connection.execute(query)]


def get_version(engine: Engine, name: str, number: int | None = None) -> SchemaVersion:
    """Return one version, or the latest when no number is given."""
    query = (
        select(
            version_table.c.version,
            version_table.c.definition,
            version_table.c.created_at,
        )
        .join(schema_table)
        .where(schema_table.c.name == name)
        .order_by(version_table.c.version.desc())
        .limit(1)
    )
    if number is not None:
        query = query.where(version_table.c.version == number)
    with engine.connect() as connection:
        row = connection.execute(query).one_or_none()
    if row is None:
        raise SchemaNotFound
    return SchemaVersion(name, row.version, row.definition, row.created_at)


def _schema_id(connection: Connection, name: str) -> uuid.UUID:
    found: uuid.UUID | None = connection.execute(
        select(schema_table.c.id).where(schema_table.c.name == name)
    ).scalar_one_or_none()
    if found is None:
        raise SchemaNotFound
    return found


def _insert_version(
    connection: Connection,
    schema_id: uuid.UUID,
    name: str,
    number: int,
    definition: dict[str, Any],
) -> SchemaVersion:
    created = connection.execute(
        insert(version_table)
        .values(schema_id=schema_id, version=number, definition=definition)
        .returning(version_table.c.created_at)
    ).scalar_one()
    return SchemaVersion(name, number, definition, created)


def _raise_conflict(error: IntegrityError) -> NoReturn:
    if getattr(error.orig, "sqlstate", None) == _UNIQUE_VIOLATION:
        raise SchemaConflict from error
    raise error
