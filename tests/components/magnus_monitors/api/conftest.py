"""Fixtures for API client tests."""

import json
from pathlib import Path
from typing import Any

import pytest


@pytest.fixture
def mytanks() -> dict[str, Any]:
    """An /integration/mytanks response with two tanks."""
    path = Path(__file__).parents[1] / "fixtures" / "mytanks.json"
    return json.loads(path.read_text())
