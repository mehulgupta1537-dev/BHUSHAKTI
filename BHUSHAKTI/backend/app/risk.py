"""Transparent, uncalibrated screening heuristic. Not a probability of failure."""
import numpy as np
from .schemas import FEATURES, LIMITS, RiskInput
from .config import DISCLAIMER

WEIGHTS = {"rainfall_24h": .28, "soil_moisture": .18, "slope_angle": .17,
           "seismic_activity": .05, "vegetation_cover": .10, "drainage_density": .05,
           "antecedent_rainfall_7d": .14, "elevation": .03}
LABELS = {"rainfall_24h": "Recent rainfall", "soil_moisture": "Surface wetness proxy",
          "slope_angle": "Terrain steepness", "seismic_activity": "Nearby earthquake context",
          "vegetation_cover": "Vegetation cover", "drainage_density": "Drainage density",
          "antecedent_rainfall_7d": "7-day antecedent rainfall", "elevation": "Elevation"}

def _cap(x, hi=1.0):
    """min(x, hi) that works for plain floats (live assessment) and pandas Series (synthetic training)."""
    r = np.minimum(x, hi)
    return float(r) if np.isscalar(r) else r

def components(f: dict) -> dict:
    """Compute only available indicators; missing values are never imputed as zero."""
    out = {}
    if f.get("rainfall_24h") is not None: out["rainfall_24h"] = _cap(f["rainfall_24h"] / 250)
    if f.get("soil_moisture") is not None: out["soil_moisture"] = f["soil_moisture"] / 100
    if f.get("slope_angle") is not None: out["slope_angle"] = _cap(f["slope_angle"] / 60)
    if f.get("seismic_activity") is not None: out["seismic_activity"] = f["seismic_activity"]
    if f.get("vegetation_cover") is not None: out["vegetation_cover"] = 1 - f["vegetation_cover"] / 100
    if f.get("drainage_density") is not None: out["drainage_density"] = _cap(f["drainage_density"] / 5)
    if f.get("antecedent_rainfall_7d") is not None: out["antecedent_rainfall_7d"] = _cap(f["antecedent_rainfall_7d"] / 500)
    if f.get("elevation") is not None: out["elevation"] = _cap(f["elevation"] / 3500)
    return out

def band(score: float) -> str:
    return "Low" if score < 25 else "Watch" if score < 50 else "Warning" if score < 75 else "Critical"

def assess(raw: dict) -> dict:
    f = RiskInput(**{k: raw.get(k) for k in FEATURES}).model_dump()
    missing = [k for k in FEATURES if f[k] is None]
    coverage = round(sum(WEIGHTS[k] for k in FEATURES if f[k] is not None), 3)
    # Rainfall and slope are minimum screening inputs. Never fill unknown hazard inputs with zero.
    essential = [k for k in ("rainfall_24h", "antecedent_rainfall_7d", "slope_angle") if f[k] is None]
    if essential:
        return {"risk_score": None, "status": "Insufficient data", "confidence": "Not assessable",
                "features_used": f, "missing_features": missing, "data_coverage": coverage,
                "drivers": [], "method": "screening-heuristic-v1", "disclaimer": DISCLAIMER,
                "note": "Cannot assess without recent rainfall, antecedent rainfall and a slope estimate."}
    c = components(f)
    score = round(100 * sum(WEIGHTS[k] * c[k] for k in c if f[k] is not None) / coverage, 1)
    drivers = sorted([{"feature": k, "label": LABELS[k], "value": f[k],
                       "contribution": round(100 * WEIGHTS[k] * c[k] / coverage, 1)}
                      for k in c if f[k] is not None], key=lambda x: -x["contribution"])[:4]
    dist = min(abs(score - b) for b in (25, 50, 75))
    confidence = "Low" if coverage < .75 or dist < 3 else "Medium" if coverage < .9 or dist < 8 else "Higher data coverage"
    return {"risk_score": score, "status": band(score), "confidence": confidence,
            "features_used": f, "missing_features": missing, "data_coverage": coverage,
            "drivers": drivers, "method": "screening-heuristic-v1", "disclaimer": DISCLAIMER,
            "note": "Uncalibrated indicator score; confidence describes data coverage/band distance, not validated accuracy."}
