"""Try to do forbidden things as a normal player.

rights_test.py OWNER_PROFILE PLAYER_PROFILE

First the owner does the same things, to prove that the names are right and the checks work.
That the player can still play is checked by hand in a browser: Databricks doesn't let a player
into the app with the login of the command line.
"""

import base64
import json
import sys
from collections.abc import Callable

import psycopg
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import DatabricksError

ENDPOINT = "projects/stock-game/branches/production/endpoints/primary"
COPIES = "/Volumes/workspace/stock_game_backup/progress"
JOBS = ("stock-game-nightly", "stock-game-keep-on")


def token(who: WorkspaceClient) -> str:
    return who.config.authenticate()["Authorization"].removeprefix("Bearer ")


def email(who: WorkspaceClient) -> str:
    """Read it from the login itself: a player may not even ask Databricks for the own name."""
    middle = token(who).split(".")[1]
    return json.loads(base64.urlsafe_b64decode(middle + "=" * (-len(middle) % 4)))["sub"]


def main(owner_profile: str, player_profile: str) -> None:
    owner, player = WorkspaceClient(profile=owner_profile), WorkspaceClient(profile=player_profile)
    host = owner.postgres.get_endpoint(name=ENDPOINT).status.hosts.host
    jobs = {job.settings.name: job.job_id for job in owner.jobs.list() if job.settings}

    def read_database(who: WorkspaceClient, password: str) -> object:
        with psycopg.connect(
            host=host,
            user=email(who),
            password=password,
            dbname="databricks_postgres",
            sslmode="require",
            connect_timeout=30,
        ) as connection:
            return connection.execute("SELECT count(*) FROM game.finished_days").fetchone()

    def database_password(who: WorkspaceClient) -> str:
        return who.postgres.generate_database_credential(endpoint=ENDPOINT).token

    forbidden: dict[str, Callable[[WorkspaceClient], object]] = {
        "get a database password": lambda who: bool(database_password(who)),
        "open the database": lambda who: read_database(who, token(who)),
        "list the copies": lambda who: len(list(who.files.list_directory_contents(COPIES))),
        **{
            f"see the job {name}": lambda who, i=jobs[name]: who.jobs.get(i).job_id for name in JOBS
        },
        "see the app settings": lambda who: who.apps.get_permissions("stock-game").object_id,
    }
    only_player = {
        f"run the job {name}": lambda who, i=jobs[name]: who.jobs.run_now(i).run_id for name in JOBS
    } | {"stop the app": lambda who: who.apps.stop("stock-game").response.name}

    print(f"owner {email(owner)}, player {email(player)}")
    bad = 0
    for name, action in forbidden.items():
        print(f"owner  can      {name}: {action(owner)}")
    for name, action in (forbidden | only_player).items():
        try:
            result = action(player)
        except (DatabricksError, psycopg.OperationalError) as error:
            print(f"player refused  {name}: {type(error).__name__} {str(error).strip()[-110:]}")
        else:
            bad += 1
            print(f"PLAYER CAN      {name}: {result}")
    sys.exit(f"{bad} forbidden things worked" if bad else 0)


if __name__ == "__main__":
    main(*sys.argv[1:])
