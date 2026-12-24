import pytest
from stock_engine.errors import BadRoundError

from stock_pipeline.errors import safe_message
from stock_pipeline.publish import GateError
from stock_pipeline.release import WrongFilesError, compare


def caught(problem: Exception) -> str:
    try:
        raise problem
    except Exception as error:
        return safe_message(error)


def test_an_unexpected_error_shows_the_place_but_never_its_text() -> None:
    for problem in (BadRoundError("price is 987654"), ValueError("987654"), KeyError("987654")):
        text = caught(problem)
        assert "987654" not in text
        assert type(problem).__name__ in text
        assert "test_errors.py:" in text


def test_the_name_of_an_unknown_file_is_counted_but_not_shown() -> None:
    with pytest.raises(WrongFilesError) as problem:
        compare({"moves.csv": "1"}, {"moves.csv": "1", "note-987654.txt": "2"})
    text = caught(problem.value)
    assert "987654" not in text
    assert "not expected: 1 file" in text


def test_our_own_messages_stay() -> None:
    assert "volume is over 0" in caught(GateError("checks failed: volume is over 0"))
    assert "missing: prices/AAA.csv" in caught(WrongFilesError("missing: prices/AAA.csv"))
