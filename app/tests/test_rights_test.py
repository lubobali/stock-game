import psycopg
import pytest
from databricks.sdk import errors
from rights_test import NoAnswerError, may, refused


def failing(error: Exception) -> object:
    raise error


@pytest.mark.parametrize(
    "error",
    [
        errors.PermissionDenied("no"),
        psycopg.OperationalError("FATAL: password authentication failed for user 'x'"),
    ],
)
def test_a_clear_no_is_a_refusal(error: Exception) -> None:
    assert refused(lambda: failing(error))


@pytest.mark.parametrize(
    "error",
    [
        errors.TemporarilyUnavailable("down"),
        errors.Unauthenticated("wrong login"),
        errors.NotFound("wrong name"),
        errors.DeadlineExceeded("slow"),
        psycopg.OperationalError("connection timeout expired"),
        OSError("no network"),
    ],
)
def test_any_other_error_proves_nothing(error: Exception) -> None:
    with pytest.raises(NoAnswerError):
        refused(lambda: failing(error))


def test_an_action_that_works_is_not_refused() -> None:
    assert not refused(lambda: "secret")


def test_what_a_person_may_do() -> None:
    rights = {"admins": {"CAN_MANAGE"}, "users": {"CAN_USE"}, "ana": {"IS_OWNER"}}
    assert may(rights, "ben", []) == {"CAN_USE"}
    assert may(rights, "ana", []) == {"CAN_USE", "IS_OWNER"}
    assert may(rights, "ben", ["admins"]) == {"CAN_USE", "CAN_MANAGE"}
