import asyncio
from datetime import datetime, timedelta, timezone
from backend.app import providers, service

def _payload(none=False):
    now = datetime.now(timezone.utc) + timedelta(hours=5.5)
    t = [(now - timedelta(hours=191 - i)).replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat() for i in range(192)]
    return {"utc_offset_seconds": 19800, "elevation": 1000,
            "hourly": {"time": t, "precipitation": [None if none else 2.0] * 192, "soil_moisture_0_to_7cm": [.3] * 192}}

def _patch(monkeypatch, bad_index):
    async def fake(client, url, params=None, headers=None):
        if "open-meteo" in url:
            n = len(params["latitude"].split(","))
            out = [_payload(none=(i == bad_index)) for i in range(n)]
            return out if n > 1 else out[0]
        if "opentopodata" in url:
            return {"status": "OK", "results": [{"elevation": 1000 + (i % 5) * 8.0} for i in range(len(params["locations"].split("|")))]}
        return {"features": []}
    monkeypatch.setattr(providers, "get_json", fake)
    monkeypatch.setattr(service, "LIVE_DATA_ENABLED", True)

def test_one_bad_zone_does_not_abort_refresh(monkeypatch):
    _patch(monkeypatch, bad_index=3)
    live = service.LiveService()
    r = asyncio.run(live.refresh(force=True))
    assert r["zones"] == 30 and any("Open-Meteo" == e["source"] for e in r["errors"])
    assert sum(1 for z in live.zone_rows() if z["risk_score"] is not None) == 27   # fake marks index 3 of each 10-zone batch (3 zones) bad; the other 27 must still be scored

def test_assess_location_survives_empty_rainfall(monkeypatch):
    _patch(monkeypatch, bad_index=0)
    r = asyncio.run(service.LiveService().assess_location(30.5, 79.5, "x"))
    assert r["status"] == "Insufficient data" and r["errors"]
