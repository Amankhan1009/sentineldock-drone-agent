"""FastAPI integration tests covering all SentinelDock REST endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)


def test_health_and_dashboard_html():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["missions_loaded"] == 3

    home = client.get("/")
    assert home.status_code == 200
    assert "SentinelDock" in home.text


def test_missions_and_ablation_modes():
    r = client.get("/api/missions")
    assert r.status_code == 200
    assert len(r.json()) == 3

    m_ctx = client.get("/api/missions/daily_perimeter_24h?mode=context_agent")
    m_kw = client.get("/api/missions/daily_perimeter_24h?mode=baseline_keyword")
    assert m_ctx.status_code == 200 and m_kw.status_code == 200
    assert m_ctx.json()["stats"]["total_alerts"] < m_kw.json()["stats"]["total_alerts"]


def test_search_and_qa_endpoints():
    sr = client.post("/api/search", json={"mission_id": "daily_perimeter_24h", "query": "Ford F150 garage"})
    assert sr.status_code == 200
    assert len(sr.json()) >= 1

    qa = client.post("/api/qa", json={"mission_id": "daily_perimeter_24h", "question": "What objects were in the video?"})
    assert qa.status_code == 200
    body = qa.json()
    assert "Ford F150" in body["answer"]
    assert len(body["cited_frames"]) >= 1


def test_dynamic_injection_and_reset():
    # Inject smoke hazard into daily mission
    inj = client.post(
        "/api/inject",
        json={"mission_id": "daily_perimeter_24h", "preset": "fuel_smoke"},
    )
    assert inj.status_code == 200
    data = inj.json()
    assert any(a["rule_id"] == "SAF-HAZARD" for a in data["alerts"])

    # Reset back to clean baseline
    rst = client.post("/api/missions/daily_perimeter_24h/reset")
    assert rst.status_code == 200
    assert not any(a["rule_id"] == "SAF-HAZARD" for a in rst.json()["alerts"])


def test_upload_mission_heuristic_mode():
    tiny_png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    r = client.post(
        "/api/upload-mission",
        json={
            "mission_name": "Test Clip",
            "zone_id": "main_gate",
            "use_gemini": False,
            "frames": [
                {
                    "filename": "frame_01.png",
                    "timestamp_sec": 0,
                    "clock_time": "22:15",
                    "image_data_url": tiny_png,
                    "brightness": 0.18,
                    "motion_score": 0.35,
                    "dominant_colors": ["dark-slate", "amber"],
                }
            ],
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["frames"][0]["perception_source"] == "client_heuristic"
    assert len(data["suppressed_alerts"]) >= 1


def test_experiments_endpoint():
    r = client.get("/api/experiments")
    assert r.status_code == 200
    data = r.json()
    assert len(data["variants"]) == 3
    assert data["retrieval"]["hit_rate_at_3"] > 0.5
