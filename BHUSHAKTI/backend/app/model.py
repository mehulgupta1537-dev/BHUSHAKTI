"""Optional educational XGBoost model. Synthetic labels are NOT real-world validation."""
import json
import numpy as np
import pandas as pd
import joblib
from pathlib import Path
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from xgboost import XGBRegressor
from .config import ARTIFACTS
from .schemas import FEATURES
from .risk import components, WEIGHTS

MODEL_PATH = ARTIFACTS / "synthetic_model.joblib"
METADATA_PATH = ARTIFACTS / "model_metadata.json"

def generate(n=1200, seed=42):
    r = np.random.default_rng(seed)
    d = pd.DataFrame({"rainfall_24h": r.uniform(0, 300, n), "soil_moisture": r.uniform(5, 100, n),
        "slope_angle": r.uniform(0, 70, n), "seismic_activity": r.uniform(0, 1, n),
        "vegetation_cover": r.uniform(0, 100, n), "drainage_density": r.uniform(.5, 5, n),
        "antecedent_rainfall_7d": r.uniform(0, 600, n), "elevation": r.uniform(50, 3500, n)})
    c = components(d)
    s = 100 * sum(WEIGHTS[k] * c[k] for k in FEATURES)
    d["risk_score"] = np.clip(s + r.normal(0, 3, n), 0, 100)
    return d

def train():
    d = generate()
    Xtr, Xte, ytr, yte = train_test_split(d[FEATURES], d.risk_score, test_size=.2, random_state=42)
    m = XGBRegressor(n_estimators=160, max_depth=4, learning_rate=.06, subsample=.9,
                     random_state=42, n_jobs=1).fit(Xtr, ytr)
    p = m.predict(Xte)
    meta = {"model_type": "XGBRegressor", "training_data": "synthetic", "features": FEATURES,
            "mae": round(float(mean_absolute_error(yte, p)), 3),
            "rmse": round(float(np.sqrt(mean_squared_error(yte, p))), 3),
            "r2": round(float(r2_score(yte, p)), 4), "train_rows": len(Xtr), "test_rows": len(Xte),
            "real_world_validated": False,
            "note": "Metrics measure recovery of a synthetic teaching formula, not landslide prediction accuracy."}
    joblib.dump(m, MODEL_PATH)
    METADATA_PATH.write_text(json.dumps(meta, indent=2))
    return meta

def metadata():
    if not MODEL_PATH.exists(): train()
    return json.loads(METADATA_PATH.read_text())

def predict(f: dict):
    if any(f.get(k) is None for k in FEATURES):
        return {"available": False, "reason": "Synthetic comparison requires all eight inputs.", "synthetic": True}
    if not MODEL_PATH.exists(): train()
    m = joblib.load(MODEL_PATH)
    s = float(np.clip(m.predict(pd.DataFrame([f])[FEATURES])[0], 0, 100))
    return {"available": True, "synthetic": True, "risk_score": round(s, 1),
            "note": "Synthetic-data teaching model only; not used as the live screening score."}
