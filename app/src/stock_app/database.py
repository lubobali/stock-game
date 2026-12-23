"""Connects to the Postgres database: Lakebase on Databricks, a local one on our own computer."""

from collections.abc import Mapping

from databricks.sdk import WorkspaceClient
from psycopg_pool import ConnectionPool


def password_for(settings: Mapping[str, str]) -> str | None:
    """Lakebase has no fixed password. Each new one is valid for one hour."""
    endpoint = settings.get("LAKEBASE_ENDPOINT")
    if endpoint is None:
        return None
    return WorkspaceClient().postgres.generate_database_credential(endpoint=endpoint).token


def open_pool(settings: Mapping[str, str]) -> ConnectionPool:
    """Keep a few open connections. With no players there are none, so the database can sleep."""
    login = {
        "host": settings["PGHOST"],
        "port": settings.get("PGPORT", "5432"),
        "dbname": settings["PGDATABASE"],
        "user": settings["PGUSER"],
        "sslmode": settings.get("PGSSLMODE", "prefer"),
        # Every save is one statement, so it is safe without the extra trips of a transaction.
        "autocommit": True,
    }
    return ConnectionPool(
        # A function, so every new connection logs in with a fresh password.
        kwargs=lambda: {**login, "password": password_for(settings)},
        min_size=0,
        max_size=5,
        max_idle=60,
        timeout=20,
        # The database may have slept in the meantime: test a connection before using it.
        check=ConnectionPool.check_connection,
        open=False,
    )
