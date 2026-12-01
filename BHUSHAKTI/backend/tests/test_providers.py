from backend.app.providers import summarize_weather, seismic_index, haversine
import pytest
def test_weather_summary():
    from datetime import datetime, timezone, timedelta
    now=datetime.now(timezone.utc)+timedelta(hours=5.5)
    times=[(now-timedelta(hours=167-i)).replace(minute=0,second=0,microsecond=0,tzinfo=None).isoformat() for i in range(168)]
    p={"utc_offset_seconds":19800,"hourly":{"time":times,"precipitation":[1.0]*168,"soil_moisture_0_to_7cm":[.3]*168},"elevation":1000}
    r=summarize_weather(p); assert r["rainfall_24h"]==24 and r["antecedent_rainfall_7d"]==168 and r["soil_moisture"]==30
def test_weather_missing():
    p={"hourly":{"time":["t"],"precipitation":[None],"soil_moisture_0_to_7cm":[]}}
    with pytest.raises(Exception): summarize_weather(p)
def test_seismic_distance():
    e=[{"magnitude":6,"lat":27.33,"lon":88.61,"place":"test"}]
    s,n=seismic_index(e,27.33,88.61); assert s>0 and len(n)==1
    s,n=seismic_index(e,10,77); assert s==0 and n==[]
def test_haversine(): assert haversine(0,0,0,1)==pytest.approx(111.19,abs=.1)
def test_weather_excludes_future_hours():
    from datetime import datetime, timezone, timedelta
    now=datetime.now(timezone.utc)+timedelta(hours=5.5)
    times=[(now-timedelta(hours=23-i)).replace(minute=0,second=0,microsecond=0,tzinfo=None).isoformat() for i in range(24)]
    times.append((now+timedelta(hours=1)).replace(minute=0,second=0,microsecond=0,tzinfo=None).isoformat())
    p={"utc_offset_seconds":19800,"hourly":{"time":times,"precipitation":[1]*24+[999],"soil_moisture_0_to_7cm":[.2]*24+[.9]}}
    r=summarize_weather(p)
    assert r["rainfall_24h"]==24 and r["soil_moisture"]==20
