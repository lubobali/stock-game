from collections.abc import Iterator

import pytest
from local_postgres import local_postgres

from stock_app.database import open_pool
from stock_app.progress import Progress


@pytest.fixture(scope="session")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, str]]:
    with local_postgres(tmp_path_factory.mktemp("postgres") / "data") as settings:
        yield settings


@pytest.fixture
def progress(settings: dict[str, str]) -> Iterator[Progress]:
    """Progress in a real database that is empty before every test."""
    with open_pool(settings) as pool:
        with pool.connection() as connection:
            connection.execute("DROP SCHEMA IF EXISTS game CASCADE")
        progress = Progress(pool)
        progress.create_table()
        yield progress
