"""End-to-end FastAPI REST integration tests."""

import io
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


def test_full_api_workflow(client):
    # Health check
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["ai_provider"] == "groqcloud"

    # Register & auto-workspace
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "founder@trendora.ai",
            "password": "StrongPassword123!",
            "full_name": "Lova Founder",
            "workspace_name": "Trendora HQ",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Login check
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "founder@trendora.ai", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200

    # Create analysis (returns 202 immediately without blocking for AI)
    created = client.post(
        "/api/v1/analyses",
        headers=headers,
        json={
            "keywords": ["Apple iPhone launch"],
            "domain_preset": "product_intelligence",
            "target_languages": ["te", "hi", "en"],
            "max_videos": 50,
        },
    )
    assert created.status_code == 202
    analysis_id = created.json()["analysis_id"]
    assert created.json()["status"] == "queued"

    # Jobs endpoint lists pending job
    jobs = client.get(f"/api/v1/analyses/{analysis_id}/jobs", headers=headers)
    assert jobs.status_code == 200
    assert len(jobs.json()) == 1
    assert jobs.json()[0]["status"] == "pending"

    # Analytics & reports endpoints work cleanly
    analytics = client.get(f"/api/v1/analyses/{analysis_id}/analytics", headers=headers)
    assert analytics.status_code == 200
    assert analytics.json()["sample_size_videos"] == 0

    pdf = client.post(f"/api/v1/analyses/{analysis_id}/reports?format=pdf", headers=headers)
    assert pdf.status_code == 201
    report_id = pdf.json()["id"]
    dl = client.get(
        f"/api/v1/analyses/{analysis_id}/reports/{report_id}/download", headers=headers
    )
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF")

    # Admin model registry update without modifying codebase
    upd = client.put(
        "/api/v1/admin/models",
        headers=headers,
        json={
            "fast_model": "openai/gpt-oss-20b",
            "reasoning_model": "openai/gpt-oss-120b",
            "transcription_model": "whisper-large-v3-turbo",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["reasoning_model"] == "openai/gpt-oss-120b"

    usage = client.get("/api/v1/admin/usage", headers=headers)
    assert usage.status_code == 200
    assert "groq_requests_24h" in usage.json()

    # Create a 5-video analysis and verify delete endpoint cleans it up
    created_five = client.post(
        "/api/v1/analyses",
        headers=headers,
        json={
            "keywords": ["Budget 2026"],
            "domain_preset": "political_scheme",
            "target_languages": ["te", "hi", "en"],
            "max_videos": 5,
        },
    )
    assert created_five.status_code == 202
    five_id = created_five.json()["analysis_id"]

    deleted = client.delete(f"/api/v1/analyses/{five_id}", headers=headers)
    assert deleted.status_code == 204
    missing = client.get(f"/api/v1/analyses/{five_id}", headers=headers)
    assert missing.status_code == 404
