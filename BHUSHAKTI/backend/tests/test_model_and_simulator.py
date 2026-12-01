"""Regression tests: these paths were untested and crashed with HTTP 500 (pandas Series in risk.components)."""
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app import model
from backend.app.risk import components, assess

FULL = dict(rainfall_24h=120, soil_moisture=40, slope_angle=35, seismic_activity=.2,
            vegetation_cover=50, drainage_density=2.5, antecedent_rainfall_7d=250, elevation=1200)

def test_synthetic_model_trains():
    meta = model.train()
    assert meta["real_world_validated"] is False and meta["r2"] > 0.9

def test_components_scalar_and_series_agree():
    import pandas as pd
    s = components(FULL)
    v = components(pd.DataFrame([FULL]))
    for k in s:
        assert abs(s[k] - float(v[k].iloc[0])) < 1e-9
        assert isinstance(s[k], float)          # scalars stay plain floats (JSON-safe)

def test_simulator_all_eight_inputs_and_model_pages():
    with TestClient(app) as c:
        r = c.post("/api/v1/predict/risk", json=FULL)
        assert r.status_code == 200
        j = r.json(); m = j["synthetic_model_comparison"]
        assert m["available"] is True and 0 <= m["risk_score"] <= 100
        assert abs(m["risk_score"] - j["risk_score"]) < 10      # synthetic model recovers the heuristic
        assert c.get("/api/v1/predict/status").status_code == 200
        assert c.post("/api/v1/predict/train").status_code == 200
