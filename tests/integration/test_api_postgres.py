import os
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.config import Settings, get_settings
from app.db import engine, session_factory
from app.main import app

pytestmark = pytest.mark.skipif(os.getenv("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1")


@pytest.mark.asyncio
async def test_postgres_lifecycle_and_idempotency() -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(admin_api_key="local-admin-key")
    slug = f"integration-{uuid.uuid4().hex[:8]}"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            project = await client.post(
                "/v1/projects",
                headers={"X-Admin-Key": "local-admin-key"},
                json={"name": "Integration", "slug": slug},
            )
            assert project.status_code == 201
            project_id = project.json()["id"]
            token_response = await client.post(
                f"/v1/projects/{project_id}/tokens", headers={"X-Admin-Key": "local-admin-key"}
            )
            assert token_response.status_code == 201
            token = token_response.json()["token"]
            payload = {
                "commit_sha": "0123456789abcdef0123456789abcdef01234567",
                "branch": "main",
                "score": 90,
                "schema_version": "1",
                "scanned_at": "2026-08-26T18:00:00Z",
                "results": [{"rule_id": "R1", "status": "passed", "points": 10}],
            }
            headers = {"Authorization": f"Bearer {token}"}
            first = await client.post(
                f"/v1/projects/{project_id}/runs", headers=headers, json=payload
            )
            retry = await client.post(
                f"/v1/projects/{project_id}/runs", headers=headers, json=payload
            )
            changed = {**payload, "score": 80}
            conflict = await client.post(
                f"/v1/projects/{project_id}/runs", headers=headers, json=changed
            )
            assert (
                first.status_code in (200, 201)
                and retry.status_code == 200
                and conflict.status_code == 409
            )
            assert first.json()["id"] == retry.json()["id"]
            listing = await client.get(f"/v1/projects/{project_id}/runs?limit=1", headers=headers)
            assert listing.status_code == 200 and len(listing.json()["items"]) == 1
            detail = await client.get(f"/v1/runs/{first.json()['id']}", headers=headers)
            assert detail.status_code == 200
            trends = await client.get(f"/v1/projects/{project_id}/trends", headers=headers)
            assert trends.status_code == 200 and trends.json()["rule_summary"][0]["passed"] == 1
    finally:
        async with session_factory() as session:
            await session.execute(text("DELETE FROM projects WHERE slug = :slug"), {"slug": slug})
            await session.commit()
        app.dependency_overrides.clear()
        await engine.dispose()
