"""The Compose files must not fall back to a well-known Postgres password."""

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("name", ["docker-compose.yml", "deployment/docker-compose.prod.yml"])
def test_postgres_password_is_required(name):
    path = REPO / name
    if not path.exists():
        pytest.skip(f"{path} not in this checkout")
    uses = re.findall(r"\$\{?POSTGRES_PASSWORD[^}\s]*", path.read_text())
    assert uses
    assert all(use.startswith("${POSTGRES_PASSWORD:?") for use in uses), uses


@pytest.mark.parametrize("name", [".env.example", "deployment/.env.example"])
def test_example_env_has_no_postgres_password(name):
    path = REPO / name
    if not path.exists():
        pytest.skip(f"{path} not in this checkout")
    assert re.search(r"^POSTGRES_PASSWORD=$", path.read_text(), re.MULTILINE)
