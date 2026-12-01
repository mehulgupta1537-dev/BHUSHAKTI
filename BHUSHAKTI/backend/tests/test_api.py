import os
os.environ["LIVE_DATA_ENABLED"]="false"
from fastapi.testclient import TestClient
from backend.app.main import app

def test_health_and_predict():
    with TestClient(app) as c:
        assert c.get("/health").status_code==200
        r=c.post("/api/v1/predict/risk",json={"rainfall_24h":120,"slope_angle":35,"antecedent_rainfall_7d":250})
        assert r.status_code==200 and r.json()["risk_score"] is not None
        assert r.json()["synthetic_model_comparison"]["available"] is False
        assert c.get("/api/v1/sources").status_code==200
        assert c.get("/api/v1/hazards/zones").json()["zones"]
        rep=c.post("/api/v1/reports",json={"zone":"Test","severity":"Low","note":"Test observation"})
        assert rep.status_code==200
        assert c.get("/api/v1/reports").json()["reports"]
        mc=c.get("/api/v1/maps/config")
        assert mc.status_code==200 and "google_maps_configured" in mc.json()


def test_telemetry_all_locations_and_terrain_mesh(monkeypatch, tmp_path):
    from datetime import datetime, timedelta, timezone
    from backend.app import providers, service, main as app_main

    now = datetime.now(timezone.utc) + timedelta(hours=5.5)
    t = [(now - timedelta(hours=191 - i)).replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat() for i in range(192)]

    async def fake_get_json(client, url, params=None, headers=None):
        if "open-meteo" in url:
            n = len(params["latitude"].split(","))
            out = [{"utc_offset_seconds": 19800, "elevation": 1200 + i * 10,
                    "hourly": {"time": t, "precipitation": [float((i % 5) + 1)] * 192, "soil_moisture_0_to_7cm": [0.25 + (i % 4) * 0.05] * 192}}
                   for i in range(n)]
            return out if n > 1 else out[0]
        if "opentopodata" in url:
            pts = params["locations"].split("|")
            return {"status": "OK", "results": [{"elevation": 1000.0 + (idx % 9) * 15.0} for idx, _ in enumerate(pts)]}
        return {"features": []}

    monkeypatch.setattr(providers, "get_json", fake_get_json)
    monkeypatch.setattr(service, "LIVE_DATA_ENABLED", True)
    monkeypatch.setattr(service, "GEOSPATIAL_LAYERS_ENABLED", False)
    monkeypatch.setattr(service, "OFFICIAL_FEEDS_ENABLED", False)
    monkeypatch.setattr(app_main, "LIVE_DATA_ENABLED", True)
    monkeypatch.setattr(service.live, "cache_file", tmp_path / "live_cache.json")
    monkeypatch.setattr(service.live, "cache", {})
    monkeypatch.setattr(service.live, "updated_at", None)
    monkeypatch.setattr(service.live, "mesh_cache", {})

    with TestClient(app) as c:
        ref = c.post("/api/v1/refresh")
        assert ref.status_code == 200
        tz = c.get("/api/v1/telemetry/zones")
        assert tz.status_code == 200
        zones = tz.json()["zones"]
        assert len(zones) == 30

        # Pick two distinct zones (not only the top-risk zone)
        first_id = zones[0]["id"]
        last_id = zones[-1]["id"]
        assert first_id != last_id
        r_last = c.get(f"/api/v1/telemetry?zone_id={last_id}")
        assert r_last.status_code == 200
        j_last = r_last.json()
        assert j_last["live"] is True and j_last["zone_id"] == last_id
        assert len(j_last["hourly"]["precipitation"]) == 168

        assert c.get("/api/v1/telemetry?zone_id=nonexistent-zone-xyz").status_code == 404

        batch = c.get(f"/api/v1/telemetry/batch?zone_ids={first_id},{last_id}")
        assert batch.status_code == 200
        bseries = batch.json()["series"]
        assert len(bseries) == 2 and {s["zone_id"] for s in bseries} == {first_id, last_id}


        mesh = c.get("/api/v1/terrain-mesh?lat=27.33&lon=88.61")
        assert mesh.status_code == 200
        mj = mesh.json()
        assert mj["grid"] == 9 and len(mj["elevations"]) == 9 and len(mj["elevations"][0]) == 9
