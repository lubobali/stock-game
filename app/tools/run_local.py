"""Try the page on this computer, with its own small database: python tools/run_local.py"""

from pathlib import Path

from local_postgres import local_postgres

from stock_app.__main__ import start

DATA = Path(__file__).parent.parent / ".local" / "postgres"

if __name__ == "__main__":
    DATA.parent.mkdir(exist_ok=True)
    with local_postgres(DATA) as settings:
        start(settings, local_player="me")
