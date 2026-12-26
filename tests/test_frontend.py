import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import load_database_urls  # noqa: E402
from app.main import create_app  # noqa: E402

_URLS = load_database_urls()
TEST_DATABASE_URL = _URLS.test_database_url

if TEST_DATABASE_URL is None:
    pytest.skip(
        "TEST_DATABASE_URL is not set; skipping frontend tests",
        allow_module_level=True,
    )

if _URLS.database_url is not None and TEST_DATABASE_URL == _URLS.database_url:
    raise RuntimeError(
        "TEST_DATABASE_URL equals DATABASE_URL; refusing to run tests against "
        "the application database"
    )


@pytest.fixture
def client() -> Any:
    with TestClient(create_app(TEST_DATABASE_URL)) as test_client:
        yield test_client


def test_get_root_returns_frontend_page(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert "The Tribunal" in body
    assert "/style.css" in body
    assert "/app.js" in body


def test_static_files_are_served(client: TestClient) -> None:
    script = client.get("/app.js")
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]

    style = client.get("/style.css")
    assert style.status_code == 200
    assert "text/css" in style.headers["content-type"]


def test_javascript_contains_no_tally_or_majority_logic() -> None:
    source = (ROOT / "static" / "app.js").read_text(encoding="utf-8").lower()
    forbidden = ["majority", "tally", "2 to 1", "2-to-1", "consensus"]
    for phrase in forbidden:
        assert phrase not in source, f"app.js must not contain {phrase!r}"


def test_javascript_names_judge_thinkers() -> None:
    source = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    for name in ("Kant", "Mill", "Arendt"):
        assert name in source, f"app.js must name {name}"


def test_past_runs_rows_reserve_test_marker_column() -> None:
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    style = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    assert "test-marker-empty" in script
    assert "test-marker-empty" in style
    assert "5.75rem 7rem" in style


def test_javascript_loads_versions_and_sends_chosen_version() -> None:
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    assert "/api/versions" in script
    assert "version: 1" in script
    assert "version: 2" in script
    assert "use_default: true, version" in script
    assert "charge_sheet: parsed, version" in script
