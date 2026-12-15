"""Database connection + a vector column type that works on two databases.

Production uses PostgreSQL with the pgvector extension (fast similarity search
inside the database). For quick local runs and tests without Docker we also
support SQLite: vectors are then stored as JSON text and compared in Python.
The rest of the code never needs to know which one is in use.
"""
from __future__ import annotations

import json

import numpy as np
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import Text, TypeDecorator

from .config import settings

try:  # pgvector is only needed when talking to PostgreSQL
    from pgvector.sqlalchemy import Vector
except Exception:  # pragma: no cover
    Vector = None


class Base(DeclarativeBase):
    pass


class Embedding(TypeDecorator):
    """A list of floats. PostgreSQL -> pgvector `vector(dim)`; SQLite -> JSON text."""

    impl = Text
    cache_ok = True

    def __init__(self, dim: int = 768):
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql" and Vector is not None:
            return dialect.type_descriptor(Vector(self.dim))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        values = [float(x) for x in value]
        if dialect.name == "postgresql":
            return values  # pgvector's own type turns the list into '[..]'
        return json.dumps(values)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            value = json.loads(value)
        return np.asarray(value, dtype=np.float32)


def make_engine(url: str):
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
        eng = create_engine(url, **kwargs)

        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_conn, _):  # enforce foreign keys in SQLite too
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        return eng
    return create_engine(url, pool_pre_ping=True)


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    """Create the pgvector extension (Postgres only) and all tables."""
    from . import models  # noqa: F401  (registers the tables)

    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    _add_missing_columns()


def _add_missing_columns() -> None:
    """Tiny automatic migration: `create_all` makes new tables but never adds new columns to
    existing ones. For every model column missing in the database, run ALTER TABLE ADD COLUMN
    (only columns that may be empty or have a database default, so existing rows stay valid)."""
    from sqlalchemy import inspect

    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            existing = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing or not (col.nullable or col.server_default is not None):
                    continue
                ddl = f'ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(engine.dialect)}'
                if col.server_default is not None:
                    default = col.server_default.arg
                    default = default.compile(engine) if hasattr(default, "compile") else default
                    ddl += f" DEFAULT {default}"
                conn.execute(text(ddl))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
