"""Fixtures for API client tests."""

import json
from pathlib import Path
from typing import Any

import pytest


@pytest.fixture
def mytanks() -> list[dict[str, Any]]:
    """A /mytanks response with two 2G tanks."""
    path = Path(__file__).parents[1] / "fixtures" / "mytanks.json"
    return json.loads(path.read_text())
