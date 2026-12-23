"""Start the page, on this computer or on Databricks: python -m stock_app"""

import os
from collections.abc import Mapping

import uvicorn

from stock_app.web import create_app


def address(settings: Mapping[str, str]) -> tuple[str, int]:
    """Databricks says which port to use. On our own computer nobody else can open the page."""
    port = settings.get("DATABRICKS_APP_PORT")
    return ("127.0.0.1", 8123) if port is None else ("0.0.0.0", int(port))


if __name__ == "__main__":
    host, port = address(os.environ)
    uvicorn.run(create_app(), host=host, port=port)
