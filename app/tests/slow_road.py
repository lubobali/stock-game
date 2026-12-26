"""A long road between the game and its database, like the one from a computer to the cloud."""

import socket
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from queue import SimpleQueue
from threading import Thread
from time import monotonic, sleep


def _carry(start: socket.socket, end: socket.socket, seconds: float) -> None:
    """Everything arrives a bit later. Things that are sent together also arrive together."""
    road: SimpleQueue[tuple[float, bytes]] = SimpleQueue()

    def arrive() -> None:
        with suppress(OSError):  # The other side has closed the connection.
            while True:
                at, data = road.get()
                sleep(max(0.0, at - monotonic()))
                if not data:
                    end.shutdown(socket.SHUT_WR)
                    return
                end.sendall(data)

    last = Thread(target=arrive, daemon=True)
    last.start()
    data = b"start"
    while data:
        try:
            data = start.recv(65536)
        except OSError:
            data = b""
        road.put((monotonic() + seconds, data))
    last.join()


def _connect(game: socket.socket, database: socket.socket, seconds: float) -> None:
    with game, database:
        answers = Thread(target=_carry, args=(database, game, seconds), daemon=True)
        answers.start()
        _carry(game, database, seconds)
        answers.join()


@contextmanager
def slow_road(settings: dict[str, str], seconds: float) -> Iterator[dict[str, str]]:
    """The settings of the same database, `seconds` away: there and back together."""
    port = settings.get("PGPORT", "5432")
    with socket.create_server(("127.0.0.1", 0)) as door:

        def welcome() -> None:
            with suppress(OSError):  # The door is closed.
                while True:
                    game, _ = door.accept()
                    game.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    database = socket.socket(socket.AF_UNIX)
                    database.connect(str(Path(settings["PGHOST"]) / f".s.PGSQL.{port}"))
                    ends = (game, database, seconds / 2)
                    Thread(target=_connect, args=ends, daemon=True).start()

        Thread(target=welcome, daemon=True).start()
        far = {"PGHOST": "127.0.0.1", "PGPORT": str(door.getsockname()[1])}
        yield {**settings, **far, "PGSSLMODE": "disable"}
