from backend.app.risk import assess
from backend.app.schemas import RiskInput
import pytest

BASE=dict(rainfall_24h=120,soil_moisture=40,slope_angle=35,seismic_activity=.2,
          vegetation_cover=50,drainage_density=2.5,antecedent_rainfall_7d=250,elevation=1200)
def test_bands_and_bounds():
    calm=dict(BASE,rainfall_24h=0,soil_moisture=10,slope_angle=5,seismic_activity=0,vegetation_cover=95,drainage_density=.5,antecedent_rainfall_7d=0,elevation=100)
    storm=dict(BASE,rainfall_24h=400,soil_moisture=90,slope_angle=60,seismic_activity=1,vegetation_cover=0,drainage_density=8,antecedent_rainfall_7d=900,elevation=3500)
    assert assess(calm)["risk_score"]<25
    assert assess(storm)["risk_score"]>75
    assert 0<=assess(BASE)["risk_score"]<=100
def test_missing_is_not_zero():
    r=assess({})
    assert r["risk_score"] is None and r["status"]=="Insufficient data"
    assert "slope_angle" in r["missing_features"]
def test_partial_assessment_renormalizes():
    f=dict(BASE); f["vegetation_cover"]=None; f["drainage_density"]=None
    r=assess(f); assert r["data_coverage"]<1 and r["risk_score"] is not None
def test_monotonic_rainfall():
    assert assess(dict(BASE,rainfall_24h=200))["risk_score"]>assess(dict(BASE,rainfall_24h=20))["risk_score"]
def test_validation():
    with pytest.raises(Exception): RiskInput(rainfall_24h=-1)
    with pytest.raises(Exception): RiskInput(soil_moisture=101)
