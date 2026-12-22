"""Each planted bug must really be in the code and give the wrong answer that we say it gives."""

import pytest
from planted_bugs import BUGS, SOLVER, Bug, answer, plant


@pytest.mark.parametrize("bug", BUGS, ids=lambda bug: bug.name)
def test_every_planted_bug_gives_its_wrong_answer(bug: Bug) -> None:
    code = SOLVER.read_text()
    assert answer(code, bug.example) == bug.right
    assert answer(plant(code, bug), bug.example) == bug.wrong


def test_a_bug_that_does_not_fit_the_code_is_an_error() -> None:
    with pytest.raises(ValueError, match="exactly once"):
        plant("other code", BUGS[0])
