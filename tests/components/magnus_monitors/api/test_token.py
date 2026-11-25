"""Token helper tests."""

import base64
import json

import pytest

from custom_components.magnus_monitors.api import account_id, normalize_token


def _jwt(claims: dict[str, object]) -> str:
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"eyJhbGciOiJIUzI1NiJ9.{body}.sig"


@pytest.mark.parametrize(
    "pasted",
    [
        "abc.def.ghi",
        "Bearer abc.def.ghi",
        "bearer   abc.def.ghi",
        "  abc.def\n.ghi \r\n",
        "\tBEARER abc.def.ghi\n",
    ],
)
def test_normalize(pasted: str) -> None:
    assert normalize_token(pasted) == "abc.def.ghi"


def test_account_id_from_sub() -> None:
    assert account_id(_jwt({"sub": "ADF072"})) == "ADF072"
    assert account_id(_jwt({"sub": 42})) == "42"


@pytest.mark.parametrize("token", ["not-a-jwt", "a.b.c", _jwt({"nosub": 1}), _jwt({"sub": ""})])
def test_account_id_fallback(token: str) -> None:
    result = account_id(token)
    assert len(result) == 16
    assert result == account_id(token)
