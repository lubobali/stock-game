"""Prove that a normal player can only play.

rights_test.py OWNER_PROFILE PLAYER_PROFILE

The player tries to read forbidden things. The owner does the same first, to prove that the names
are right. Only a clear "permission denied" counts as refused: any other error stops the test.
Running the jobs and stopping the app would hit the live game, so for these we only look up the
rights. That the player can still play is checked by hand in a browser: Databricks doesn't let a
player into the app with the login of the command line.
"""

import base64
import json
import sys
from collections.abc import Callable
from typing import Any

import psycopg
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import PermissionDenied

ENDPOINT = "projects/stock-game/branches/production/endpoints/primary"
COPIES = "/Volumes/workspace/stock_game_backup/progress"
PRICES = "/Volumes/workspace/stock_game_prices/files"
AI_MOVES = "/Volumes/workspace/stock_game_prices/ai_moves"
SCHEMA = "workspace.stock_game_prices"
TABLES = ("silver", "level_prices", "perfect_answers", "ai_results")
PIPELINE = "stock-game-prices"
JOBS = (
    "stock-game-nightly",
    "stock-game-keep-on",
    "stock-game-prices",
    "stock-game-ai",
    "stock-game-library",
)


class NoAnswerError(Exception):
    """This says nothing about the rights, for example because of an outage."""


def refused(action: Callable[[], object]) -> bool:
    try:
        action()
    except PermissionDenied:
        return True
    except Exception as error:
        if isinstance(error, psycopg.OperationalError) and "authentication failed" in str(error):
            return True
        raise NoAnswerError(f"{type(error).__name__}: {error}") from error
    return False


def may(rights: dict[str, set[str]], person: str, groups: list[str]) -> set[str]:
    """What this person may do. Everybody is in the group `users`."""
    return set().union(*(rights.get(name, set()) for name in [person, "users", *groups]))


def rights_of(answer: Any) -> dict[str, set[str]]:  # noqa: ANN401
    return {
        entry.user_name or entry.group_name or entry.service_principal_name: {
            permission.permission_level.value for permission in entry.all_permissions
        }
        for entry in answer.access_control_list
    }


def token(who: WorkspaceClient) -> str:
    return who.config.authenticate()["Authorization"].removeprefix("Bearer ")


def email(who: WorkspaceClient) -> str:
    """Read it from the login itself: a player may not even ask Databricks for the own name."""
    middle = token(who).split(".")[1]
    return json.loads(base64.urlsafe_b64decode(middle + "=" * (-len(middle) % 4)))["sub"]


def main(owner_profile: str, player_profile: str) -> None:
    owner, player = WorkspaceClient(profile=owner_profile), WorkspaceClient(profile=player_profile)
    name = email(player)
    if owner.config.host != player.config.host or email(owner) == name:
        sys.exit("I need two different people in the same workspace.")
    host = owner.postgres.get_endpoint(name=ENDPOINT).status.hosts.host
    jobs = {job.settings.name: job.job_id for job in owner.jobs.list() if job.settings}
    copy = next(f.path for f in owner.files.list_directory_contents(COPIES) if "sha256" in f.path)
    release = next(iter(owner.files.list_directory_contents(PRICES))).path
    prices = next(iter(owner.files.list_directory_contents(f"{release}/prices"))).path
    found = owner.pipelines.list_pipelines(filter=f"name LIKE '{PIPELINE}'")
    pipeline = next(iter(found)).pipeline_id

    def open_database(who: WorkspaceClient) -> psycopg.Connection:
        return psycopg.connect(
            host=host,
            user=email(who),
            password=token(who),
            dbname="databricks_postgres",
            sslmode="require",
            connect_timeout=60,
        )

    def read_database(who: WorkspaceClient) -> None:
        with open_database(who) as connection:
            connection.execute("SELECT count(*) FROM game.days").fetchone()

    forbidden: dict[str, Callable[[WorkspaceClient], object]] = {
        "get a database password": lambda who: who.postgres.generate_database_credential(
            endpoint=ENDPOINT
        ),
        "read the database": read_database,
        "list the copies": lambda who: list(who.files.list_directory_contents(COPIES)),
        "read a copy": lambda who: who.files.download(copy).contents.read(),
        "list the price files": lambda who: list(who.files.list_directory_contents(release)),
        "read a price file": lambda who: who.files.download(prices).contents.read(),
        "list the moves of the AIs": lambda who: list(who.files.list_directory_contents(AI_MOVES)),
        **{
            f"see the table {name}": lambda who, name=name: who.tables.get(f"{SCHEMA}.{name}")
            for name in TABLES
        },
        "see the pipeline": lambda who: who.pipelines.get(pipeline),
        **{f"see the job {job}": lambda who, i=jobs[job]: who.jobs.get(i) for job in JOBS},
        "see the app rights": lambda who: who.apps.get_permissions("stock-game"),
    }
    bad = []
    for what, action in forbidden.items():
        action(owner)  # Works, or the test stops here.
        good = refused(lambda action=action: action(player))
        print(f"{'refused' if good else 'ALLOWED'}: {what}")
        bad += [] if good else [what]

    person = next(owner.users.list(filter=f'userName eq "{name}"'))
    groups = [group.display for group in person.groups or []]
    with open_database(owner) as connection:
        role = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [name]).fetchone()
    looked_up = {
        f"job {job}": (
            may(rights_of(owner.jobs.get_permissions(str(jobs[job]))), name, groups),
            set(),
        )
        for job in JOBS
    } | {
        "app": (
            may(rights_of(owner.apps.get_permissions("stock-game")), name, groups),
            {"CAN_USE"},
        ),
        "pipeline": (
            may(rights_of(owner.pipelines.get_permissions(pipeline)), name, groups),
            set(),
        ),
        "groups": (set(groups), set()),
        "database login": ({"yes"} if role else set(), set()),
    }
    for what, (found, wanted) in looked_up.items():
        print(f"{'right' if found == wanted else 'WRONG'}: {what}: {sorted(found) or 'nothing'}")
        bad += [] if found == wanted else [what]
    sys.exit("FAILED: " + ", ".join(bad) if bad else 0)


if __name__ == "__main__":
    main(*sys.argv[1:])
