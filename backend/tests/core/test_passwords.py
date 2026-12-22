import bcrypt
import pytest

from app.core import security
from app.core.security import hash_password, password_problem, verify_password

LONGEST = "a" * 72
ACCENTED = "\u00e9" * 37


@pytest.mark.parametrize(
    ("password", "problem"),
    [
        ("a" * 9, "use at least 10 characters"),
        ("a" * 10, None),
        (LONGEST, None),
        (LONGEST + "a", "use a shorter password, up to 72 characters"),
        ("\u00e9" * 36, None),
        (ACCENTED, "use a shorter password, up to 72 characters"),
    ],
)
def test_a_password_is_ten_characters_to_seventy_two_bytes(password, problem):
    assert password_problem(password) == problem


@pytest.mark.parametrize("stored", [hash_password(LONGEST), None])
def test_a_password_over_seventy_two_bytes_is_simply_not_correct(stored):
    assert verify_password(LONGEST + "a", stored) is False


def test_the_right_password_is_accepted_and_a_wrong_one_is_not():
    stored = hash_password(LONGEST)
    assert verify_password(LONGEST, stored) is True
    assert verify_password("another-password", stored) is False


def test_an_unknown_account_takes_the_same_password_check_as_a_known_one(monkeypatch):
    costs = []
    check = bcrypt.checkpw

    def counted(password: bytes, hashed: bytes) -> bool:
        costs.append(hashed.split(b"$")[2])
        return check(password, hashed)

    monkeypatch.setattr(security.bcrypt, "checkpw", counted)
    verify_password("some-password", hash_password("another-password"))
    verify_password("some-password", None)

    assert costs[0] == costs[1]
