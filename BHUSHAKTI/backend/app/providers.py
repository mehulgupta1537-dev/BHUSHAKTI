import asyncio, math, time
from datetime import datetime, timedelta, timezone
import httpx
from .config import HTTP_TIMEOUT, USER_AGENT

class SourceError(Exception): pass

TERRAIN_BATCH_SLEEP = 1.1

def utcnow(): return datetime.now(timezone.utc)
def iso(dt): return dt.isoformat()

async def get_json(client, url, params=None, headers=None):
    try:
        r = await client.get(url, params=params, headers=headers)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        raise SourceError(f"{type(e).__name__}: {e}") from e

def _hourly_series(payload):
    h = payload.get("hourly", {})
    times = h.get("time", [])
    rain = h.get("precipitation", [])
    soil = h.get("soil_moisture_0_to_7cm", [])
    if len(times) != len(rain): raise SourceError("Malformed Open-Meteo hourly series")
    # Open-Meteo may include remaining forecast hours for today. Screening uses only
    # hours up to the current local time, so forecast rain is not counted as observed rain.
    offset = payload.get("utc_offset_seconds", 19800)
    now_local = (utcnow() + timedelta(seconds=offset)).replace(tzinfo=None)
    keep = [i for i, t in enumerate(times) if datetime.fromisoformat(t) <= now_local]
    if not keep: raise SourceError("No past/current hourly values")
    end = keep[-1] + 1
    return times[:end], rain[:end], soil[:end]

def summarize_weather(payload):
    times, rain, soil = _hourly_series(payload)
    valid = [i for i,v in enumerate(rain) if v is not None]
    if not valid: raise SourceError("No valid rainfall observations/model values")
    end = valid[-1]
    def total(hours, minimum):
        vals = [rain[i] for i in range(max(0,end-hours+1), end+1) if rain[i] is not None]
        return round(sum(vals),2) if len(vals) >= minimum else None
    sv = [v for v in soil if v is not None]
    return {
        "rainfall_24h": total(24,20), "antecedent_rainfall_7d": total(168,160),
        # Volumetric moisture expressed as percent volume. NOT degree of saturation.
        "soil_moisture": round(max(0,min(100,sv[-1]*100)),2) if sv else None,
        "model_elevation": payload.get("elevation"),
        "series_end_local": times[end], "timezone": payload.get("timezone","Asia/Kolkata"),
        "hourly": {"time": times[-168:], "precipitation": rain[-168:],
                   "soil_moisture_0_to_7cm": soil[-168:] if soil else []},
        "source": "Open-Meteo forecast API (weather-model analysis/forecast blend, not rain gauges)",
        "source_url": "https://open-meteo.com/", "retrieved_at": iso(utcnow()),
    }

async def weather_many(client, locations):
    """Batched requests reduce public-API load. Returns payload per input location."""
    out = []
    for start in range(0,len(locations),10):
        batch = locations[start:start+10]
        params = {"latitude": ",".join(str(x["lat"]) for x in batch),
                  "longitude": ",".join(str(x["lon"]) for x in batch),
                  "hourly": "precipitation,soil_moisture_0_to_7cm",
                  "past_days": 8, "forecast_days": 1, "timezone": "Asia/Kolkata"}
        data = await get_json(client, "https://api.open-meteo.com/v1/forecast", params)
        out.extend(data if isinstance(data,list) else [data])
        if start+10 < len(locations): await asyncio.sleep(.4)
    if len(out) != len(locations): raise SourceError("Weather batch length mismatch")
    return out

async def terrain_many(client, locations):
    """Five-point DEM proxy. Public OpenTopoData: <=100 locations/call, <=1 call/s."""
    points, owners = [], []
    dlat, dlon = .001, .001
    for idx,z in enumerate(locations):
        for la,lo in [(z["lat"],z["lon"]),(z["lat"]+dlat,z["lon"]),(z["lat"]-dlat,z["lon"]),
                      (z["lat"],z["lon"]+dlon),(z["lat"],z["lon"]-dlon)]:
            points.append(f"{la:.6f},{lo:.6f}"); owners.append(idx)
    values = []
    for start in range(0,len(points),90):
        data = await get_json(client,"https://api.opentopodata.org/v1/srtm30m",
                              {"locations":"|".join(points[start:start+90])})
        if data.get("status") != "OK": raise SourceError(data.get("error","DEM request failed"))
        values.extend(r.get("elevation") for r in data["results"])
        if start+90 < len(points) and TERRAIN_BATCH_SLEEP > 0: await asyncio.sleep(TERRAIN_BATCH_SLEEP)
    out = []
    for idx,z in enumerate(locations):
        v = [values[j] for j,o in enumerate(owners) if o==idx]
        if any(x is None for x in v):
            out.append({"elevation":None,"slope_angle":None,"source":"OpenTopoData SRTM30m","error":"Missing DEM sample"})
            continue
        c,n,s,e,w = v
        meters_per_lon = 111320*math.cos(math.radians(z["lat"]))
        dzdx = (e-w)/(2*dlon*meters_per_lon)
        dzdy = (n-s)/(2*dlat*111320)
        slope = math.degrees(math.atan(math.hypot(dzdx,dzdy)))
        out.append({"elevation":round(c,1),"slope_angle":round(min(90,slope),2),
                    "source":"OpenTopoData SRTM30m, five-point ~110 m finite-difference proxy",
                    "source_url":"https://www.opentopodata.org/datasets/srtm/","retrieved_at":iso(utcnow()),
                    "limitations":"Coarse terrain proxy; cannot resolve a road cut, retaining wall, fracture or building site."})
    return out

async def terrain_mesh(client, lat: float, lon: float, span_deg: float = 0.025, grid: int = 9):
    """Fetch an SRTM30m elevation grid (5..15, chunked <=90 pts/call for OpenTopoData) for 3D terrain rendering."""
    grid = max(5, min(15, int(grid)))
    half = span_deg / 2.0
    cos_lat = max(0.1, math.cos(math.radians(lat)))
    lon_half = half / cos_lat
    lats = [lat + half - (i * span_deg / (grid - 1)) for i in range(grid)]
    lons = [lon - lon_half + (j * (2 * lon_half) / (grid - 1)) for j in range(grid)]
    coords = [f"{la:.5f},{lo:.5f}" for la in lats for lo in lons]
    raw = []
    for start in range(0, len(coords), 90):
        data = await get_json(
            client,
            "https://api.opentopodata.org/v1/srtm30m",
            {"locations": "|".join(coords[start:start + 90])},
        )
        if data.get("status") != "OK":
            raise SourceError(data.get("error", "DEM mesh request failed"))
        raw.extend(r.get("elevation") for r in data.get("results", []))
        if start + 90 < len(coords) and TERRAIN_BATCH_SLEEP > 0:
            await asyncio.sleep(TERRAIN_BATCH_SLEEP)
    if len(raw) != grid * grid or any(v is None for v in raw):
        raise SourceError("Incomplete DEM grid sample")
    matrix = [[round(float(raw[i * grid + j]), 1) for j in range(grid)] for i in range(grid)]
    flat = [v for row in matrix for v in row]
    cell_m = round((span_deg / (grid - 1)) * 111320, 1)
    return {
        "center": {"lat": lat, "lon": lon},
        "grid": grid,
        "span_deg": span_deg,
        "cell_meters": cell_m,
        "min_elevation": min(flat),
        "max_elevation": max(flat),
        "center_elevation": matrix[grid // 2][grid // 2],
        "elevations": matrix,
        "source": f"OpenTopoData SRTM30m {grid}×{grid} elevation grid",
        "source_url": "https://www.opentopodata.org/datasets/srtm/",
        "retrieved_at": iso(utcnow()),
    }

async def earthquakes(client):
    start = (utcnow()-timedelta(days=7)).date().isoformat()
    data = await get_json(client,"https://earthquake.usgs.gov/fdsnws/event/1/query",
        {"format":"geojson","starttime":start,"minlatitude":6,"maxlatitude":37.5,
         "minlongitude":68,"maxlongitude":97.5,"minmagnitude":2.5,"orderby":"time"})
    events=[]
    for f in data.get("features",[]):
        p=f.get("properties",{}); co=f.get("geometry",{}).get("coordinates",[])
        if len(co)<3 or p.get("mag") is None: continue
        events.append({"id":f.get("id"),"magnitude":p["mag"],"place":p.get("place"),
                       "time":iso(datetime.fromtimestamp(p["time"]/1000,timezone.utc)),
                       "lat":co[1],"lon":co[0],"depth_km":co[2],"url":p.get("url")})
    return {"events":events,"source":"USGS Earthquake Hazards Program","source_url":"https://earthquake.usgs.gov/fdsnws/event/1/",
            "retrieved_at":iso(utcnow()),"window_days":7,
            "note":"Catalog context only; not a ground-motion or slope-stability analysis."}

def seismic_index(events, lat, lon):
    score=0.0; nearby=[]
    for e in events:
        km=haversine(lat,lon,e["lat"],e["lon"])
        if km<=100:
            score += max(0,(e["magnitude"]-2.5)/4)*math.exp(-km/40)
            nearby.append(dict(e,distance_km=round(km,1)))
    return round(min(1,score),3), sorted(nearby,key=lambda x:x["distance_km"])[:5]

def haversine(a,b,c,d):
    p=math.radians
    x=math.sin((p(c)-p(a))/2)**2+math.cos(p(a))*math.cos(p(c))*math.sin((p(d)-p(b))/2)**2
    return 6371*2*math.asin(min(1,math.sqrt(x)))

async def geocode(client,q):
    data=await get_json(client,"https://nominatim.openstreetmap.org/search",
        {"q":q,"format":"jsonv2","limit":5,"countrycodes":"in"}, {"User-Agent":USER_AGENT})
    return [{"name":x.get("display_name",x.get("name","Result")),"lat":float(x["lat"]),"lon":float(x["lon"]),
             "source":"OpenStreetMap Nominatim","source_url":"https://nominatim.org/"} for x in data]
