from pathlib import Path

import yaml

from app.main import app


def test_required_paths_are_exposed() -> None:
    paths = {route.path for route in app.routes}
    assert {"/health", "/ready", "/v1/projects/{project_id}/runs", "/v1/runs/{run_id}"} <= paths


def test_openapi_contains_security_schemes() -> None:
    document = app.openapi()
    assert "BearerAuth" in document["components"]["securitySchemes"]
    assert "AdminKey" in document["components"]["securitySchemes"]


def test_checked_in_contract_has_same_paths() -> None:
    expected = yaml.safe_load(Path("openapi.yaml").read_text())
    assert set(app.openapi()["paths"]) == set(expected["paths"])


async def test_payload_limit_is_enforced_without_database(monkeypatch: object) -> None:
    from httpx import ASGITransport, AsyncClient

    from app.config import Settings, get_settings

    def settings() -> Settings:
        return Settings(max_payload_bytes=1)
    monkeypatch.setattr("app.main.get_settings", settings)
    app.dependency_overrides[get_settings] = settings
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/v1/projects/00000000-0000-0000-0000-000000000001/runs", json={"x": 1}
            )
        assert response.status_code == 413
    finally:
        app.dependency_overrides.clear()
