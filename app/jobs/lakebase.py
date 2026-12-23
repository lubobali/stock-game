"""Open the game's database from a job, with a password that is valid for one hour."""

import psycopg
from databricks.sdk import WorkspaceClient


def open_database(databricks: WorkspaceClient, endpoint: str) -> psycopg.Connection:
    return psycopg.connect(
        host=databricks.postgres.get_endpoint(name=endpoint).status.hosts.host,
        user=databricks.current_user.me().user_name,
        password=databricks.postgres.generate_database_credential(endpoint=endpoint).token,
        dbname="databricks_postgres",
        sslmode="require",
        connect_timeout=60,
    )
