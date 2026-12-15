"""Disposable PostgreSQL fixtures for application database tests."""

import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
import socket
from uuid import uuid4

from alembic import command
from alembic.config import Config
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
import pytest

from sqlalchemy.ext.asyncio import async_sessionmaker

from bebshax.data.database import create_engine, database_url


@pytest.fixture
def alembic_config():
    return Config(str(Path(__file__).resolve().parents[2] / "bebshax/data/alembic.ini"))


@pytest.fixture
def disposable_database(monkeypatch):
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        pytest.skip("DATABASE_URL is required (make test-integration)")
    if not conninfo_to_dict(dsn).get("dbname", "").endswith("_test"):
        pytest.skip("Application migration tests require a dedicated *_test database")
    name = f"app_baseline_{uuid4().hex}_test"
    identifier = sql.Identifier(name)
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(identifier))
        try:
            isolated_dsn = database_url(dsn).set(
                drivername="postgresql", database=name
            ).render_as_string(hide_password=False)
            monkeypatch.setenv("DATABASE_URL", isolated_dsn)
            yield isolated_dsn
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(identifier))


@pytest.fixture
def baseline_sessions(disposable_database, alembic_config):
    command.upgrade(alembic_config, "head")

    @asynccontextmanager
    async def sessions():
        engine = create_engine()
        try:
            yield async_sessionmaker(engine)
        finally:
            await engine.dispose()

    return sessions


@pytest.fixture
def resolve_source_fixture_host(monkeypatch):
    """Stub fixture DNS without intercepting PostgreSQL's hostname lookup."""

    def install():
        loop = asyncio.get_running_loop()
        getaddrinfo = loop.getaddrinfo

        async def resolve(host, port, **kwargs):
            if host == "content.example":
                return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("8.8.8.8", port))]
            return await getaddrinfo(host, port, **kwargs)

        monkeypatch.setattr(loop, "getaddrinfo", resolve)

    return install
