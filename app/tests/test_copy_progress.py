import hashlib
from pathlib import Path

import psycopg
import pytest
from copy_progress import COLUMNS, BadCopyError, check_copy, copy_progress

from stock_app.progress import Progress


def connect(settings: dict[str, str]) -> psycopg.Connection:
    return psycopg.connect(host=settings["PGHOST"], user="game", dbname="postgres")


@pytest.fixture
def copy(progress: Progress, settings: dict[str, str], tmp_path: Path) -> Path:
    for day in (1, 2, 3):
        progress.finish_day("ana", day)
    progress.finish_day('strange "name", with\nnew line', 1)
    with connect(settings) as connection:
        return copy_progress(connection, tmp_path)


def test_a_checked_copy_brings_everything_back(copy: Path, settings: dict[str, str]) -> None:
    everything = "SELECT * FROM game.finished_days ORDER BY player, day"
    assert check_copy(copy) == 4
    with connect(settings) as connection:
        before = connection.execute(everything).fetchall()
        connection.execute("DELETE FROM game.finished_days")
        with connection.cursor().copy(
            f"COPY game.finished_days ({COLUMNS}) FROM STDIN (FORMAT csv, HEADER)"
        ) as back:
            back.write(copy.read_bytes())
        assert connection.execute(everything).fetchall() == before
    assert len(before) == 4


def test_a_second_copy_keeps_the_first(copy: Path, settings: dict[str, str]) -> None:
    with connect(settings) as connection:
        second = copy_progress(connection, copy.parent)
    assert second != copy
    assert check_copy(copy) == check_copy(second) == 4


def test_a_copy_without_players_is_fine(
    progress: Progress, settings: dict[str, str], tmp_path: Path
) -> None:
    with connect(settings) as connection:
        assert check_copy(copy_progress(connection, tmp_path)) == 0


def test_a_cut_off_copy_is_refused(copy: Path) -> None:
    lines = copy.read_bytes().splitlines(keepends=True)
    copy.write_bytes(b"".join(lines[:-1]))
    with pytest.raises(BadCopyError, match="changed or cut off"):
        check_copy(copy)


def test_a_copy_that_was_never_finished_is_refused(copy: Path) -> None:
    copy.with_suffix(".sha256").unlink()
    with pytest.raises(BadCopyError, match="never finished"):
        check_copy(copy)


def test_a_missing_day_is_refused_and_older_copies_stay(
    copy: Path, settings: dict[str, str]
) -> None:
    with connect(settings) as connection:
        connection.execute("DELETE FROM game.finished_days WHERE player = 'ana' AND day = 2")
        with pytest.raises(BadCopyError, match="missing day"):
            copy_progress(connection, copy.parent)
    assert check_copy(copy) == 4
    assert len(list(copy.parent.glob("*.sha256"))) == 1


def test_a_half_written_file_is_never_marked_as_good(
    copy: Path, settings: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    write = Path.write_bytes
    monkeypatch.setattr(Path, "write_bytes", lambda file, content: write(file, content[:-9]))
    with connect(settings) as connection, pytest.raises(BadCopyError, match="changed or cut off"):
        copy_progress(connection, copy.parent)
    assert check_copy(copy) == 4
    assert len(list(copy.parent.glob("*.sha256"))) == 1


def test_another_column_order_in_the_table_changes_nothing(
    progress: Progress, settings: dict[str, str], tmp_path: Path
) -> None:
    with connect(settings) as connection:
        connection.execute("DROP TABLE game.finished_days")
        connection.execute(
            "CREATE TABLE game.finished_days (finished_at timestamptz DEFAULT now(), level integer,"
            " day integer, game integer, player text)"
        )
        connection.execute(
            "INSERT INTO game.finished_days (player, game, level, day) VALUES ('ana', 1, 2, 1)"
        )
        rows = copy_progress(connection, tmp_path).read_text().splitlines()
    assert rows[0] == "player,game,level,day,finished_at"
    assert rows[1].startswith("ana,1,2,1,")


def test_a_wrong_first_line_is_refused(copy: Path) -> None:
    content = copy.read_bytes().replace(b"game,level", b"level,game", 1)
    copy.write_bytes(content)
    copy.with_suffix(".sha256").write_text(hashlib.sha256(content).hexdigest())
    with pytest.raises(BadCopyError, match="first line"):
        check_copy(copy)


def test_the_restore_steps_name_the_same_columns() -> None:
    readme = (Path(__file__).parents[1] / "README.md").read_text()
    assert f"\\copy game.finished_days ({COLUMNS}) FROM" in readme
