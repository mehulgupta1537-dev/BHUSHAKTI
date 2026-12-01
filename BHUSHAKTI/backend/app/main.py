import asyncio, math, secrets
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .config import (FRONTEND, REFRESH_SECONDS, LIVE_DATA_ENABLED, DISCLAIMER, NASA_PUBLIC_ENABLED, NASA_GPM_ENABLED,
                     NASA_SMAP_ENABLED, ISRO_SOURCES_ENABLED, OFFICIAL_FEEDS_ENABLED, GEOSPATIAL_LAYERS_ENABLED,
                     SENSOR_INGEST_TOKEN, SENSOR_STALE_SECONDS, GOOGLE_MAPS_API_KEY, WMS_PROXY_ALLOWED_HOSTS)
from .schemas import RiskInput, LocationInput, FEATURES, SensorInput, SensorReadingInput, DispatchInput
from .risk import assess
from . import model, store
from .service import live
from .providers import geocode
from .delivery import dispatch, delivery_status
from .nasa import observations as nasa_observations, nasa_source_entries, gibs_imerg_metadata
from .isro import isro_context, isro_source_entries, isro_layers_metadata, isro_get, ISRO_TIMEOUT
from .official import ensure_official_languages, summarize_languages
import httpx

async def refresh_loop():
    while True:
        try: await live.refresh()
        except Exception as e: live.errors.append({"source":"refresh","error":str(e)})
        await asyncio.sleep(REFRESH_SECONDS)

@asynccontextmanager
async def lifespan(app):
    store.init()
    task=asyncio.create_task(refresh_loop()) if LIVE_DATA_ENABLED else None
    yield
    if task: task.cancel(); await asyncio.gather(task,return_exceptions=True)

app=FastAPI(title="BHUSHAKTI — Landslide screening prototype",version="3.0.0",lifespan=lifespan,
            description=DISCLAIMER)
app.add_middleware(CORSMiddleware,allow_origins=["*"],allow_methods=["GET","POST"],allow_headers=["*"])

@app.get("/health")
def health():
    return {"status":"ok","version":app.version,"live_data_enabled":LIVE_DATA_ENABLED,
            "storage":"sqlite (local reports/acknowledgements) + JSON cache",
            "updated_at":live.updated_at,"cache_age_seconds":live.age_seconds(),"stale":live.stale(),
            "refreshing":live.refreshing,"errors":live.errors,"official_alerts_updated_at":live.official.get("updated_at"),"disclaimer":DISCLAIMER}

@app.get("/api/v1/hazards/zones")
async def zones():
    if LIVE_DATA_ENABLED and not live.cache and not live.refreshing: await live.refresh()
    return {"updated_at":live.updated_at,"stale":live.stale(),"refreshing":live.refreshing,
            "errors":live.errors,"zones":live.zone_rows(),"disclaimer":DISCLAIMER}

@app.get("/api/v1/hazards/zones/{zone_id}")
async def zone(zone_id:str):
    if LIVE_DATA_ENABLED and not live.cache and not live.refreshing: await live.refresh()
    for z in live.zone_rows():
        if z["id"]==zone_id: return z
    raise HTTPException(404,"Zone not found")

@app.post("/api/v1/refresh")
async def refresh():
    if not LIVE_DATA_ENABLED: raise HTTPException(409,"Live data disabled by configuration")
    return await live.refresh(force=True)

@app.post("/api/v1/predict/risk")
def predict(x:RiskInput):
    r=assess(x.model_dump()); r["synthetic_model_comparison"]=model.predict(r["features_used"]); return r

@app.post("/api/v1/assess-location")
async def assess_location(x:LocationInput):
    if not LIVE_DATA_ENABLED: raise HTTPException(409,"Live data disabled by configuration")
    return await live.assess_location(x.lat,x.lon,x.name)

@app.get("/api/v1/geocode")
async def search(q:str=Query(min_length=2,max_length=120)):
    async with httpx.AsyncClient(timeout=20,follow_redirects=True) as c:
        try: return {"results":await geocode(c,q)}
        except Exception as e: raise HTTPException(502,f"Geocoding unavailable: {e}")

@app.get("/api/v1/predict/status")
def model_status(): return model.metadata()
@app.post("/api/v1/predict/train")
def retrain(): return model.train()
@app.get("/api/v1/sources")
def sources():
    live_default = [
        {"name": "Open-Meteo", "url": "https://open-meteo.com/", "role": "Rainfall and surface volumetric moisture proxy", "key_required": False, "enabled": True, "status": "live", "category": "core"},
        {"name": "USGS", "url": "https://earthquake.usgs.gov/fdsnws/event/1/", "role": "Recent earthquake catalog", "key_required": False, "enabled": True, "status": "live", "category": "core"},
        {"name": "OpenTopoData SRTM30m", "url": "https://www.opentopodata.org/", "role": "Elevation and coarse slope proxy", "key_required": False, "enabled": True, "status": "live", "category": "core"},
        {"name": "OSM Nominatim", "url": "https://nominatim.org/", "role": "Place lookup", "key_required": False, "enabled": True, "status": "live", "category": "core"},
        *nasa_source_entries(),
        *isro_source_entries(),
        {"name": "IMD CAP RSS", "url": "https://cap-sources.s3.amazonaws.com/in-imd-en/rss.xml", "role": "Official meteorological CAP warnings", "key_required": False, "enabled": OFFICIAL_FEEDS_ENABLED, "status": "live" if OFFICIAL_FEEDS_ENABLED else "disabled", "category": "official"},
        {"name": "NDMA Sachet CAP RSS", "url": "https://sachet.ndma.gov.in/CapFeed", "role": "Official NDMA/SDMA CAP warning feeds", "key_required": False, "enabled": OFFICIAL_FEEDS_ENABLED, "status": "live" if OFFICIAL_FEEDS_ENABLED else "disabled", "category": "official"},
        {"name": "GSI public bulletin portal", "url": "https://bhusanket.gsi.gov.in/", "role": "Official landslide-bulletin status", "key_required": False, "enabled": OFFICIAL_FEEDS_ENABLED, "status": "live" if OFFICIAL_FEEDS_ENABLED else "disabled", "category": "official"},
        {"name": "ESA WorldCover 2021", "url": "https://esa-worldcover.org/en/data-access", "role": "Land-cover-class-derived vegetation proxy", "key_required": False, "enabled": GEOSPATIAL_LAYERS_ENABLED, "status": "live" if GEOSPATIAL_LAYERS_ENABLED else "disabled", "category": "core"},
        {"name": "HydroSHEDS rivers", "url": "https://www.hydrosheds.org/products/hydrosheds", "role": "Local river-network drainage density", "key_required": False, "enabled": GEOSPATIAL_LAYERS_ENABLED, "status": "live" if GEOSPATIAL_LAYERS_ENABLED else "disabled", "category": "core"},
    ]
    return {
        "live_default": live_default,
        "isro_layers": isro_layers_metadata(),
        "nasa_layers": {"imerg_precipitation": gibs_imerg_metadata()},
        "optional": [
            {"name": "NASA GPM IMERG Early", "enabled": NASA_GPM_ENABLED, "url": "https://gpm.nasa.gov/data/directory", "role": "Optional authenticated Earthdata granule adapter (earthaccess + h5py); context only."},
            {"name": "NASA SMAP L4", "enabled": NASA_SMAP_ENABLED, "url": "https://nsidc.org/data/spl4smgp/versions/8", "role": "Optional authenticated Earthdata soil-moisture granule adapter; context only."},
        ],
        "delivery": delivery_status(),
        "sensors": {"ingest_token_required": bool(SENSOR_INGEST_TOKEN), "freshness_seconds": SENSOR_STALE_SECONDS, "endpoint": "POST /api/v1/sensors/{sensor_id}/readings"},
        "disclaimer": DISCLAIMER,
    }


@app.get("/api/v1/nasa/context")
async def nasa_context(
    lat: float = Query(ge=-90.0, le=90.0),
    lon: float = Query(ge=-180.0, le=180.0),
):
    data = await nasa_observations(lat, lon)
    return {"lat": lat, "lon": lon, **data}


@app.get("/api/v1/isro/context")
async def get_isro_context(
    lat: float = Query(ge=-90.0, le=90.0),
    lon: float = Query(ge=-180.0, le=180.0),
    state: str | None = Query(default=None),
):
    data = await isro_context(lat, lon, state=state)
    return {"lat": lat, "lon": lon, **data}


def _validate_wms_proxy_url(raw_url: str, extra_params: dict[str, str]) -> str:
    """Enforce strict HTTPS + host allowlist for the WMS/WMTS tile proxy (never an open proxy)."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise HTTPException(400, "Only HTTPS URLs are permitted on WMS proxy")
    if parsed.username is not None or parsed.password is not None:
        raise HTTPException(403, "URL credentials are not permitted")
    host = (parsed.hostname or "").lower()
    if host not in WMS_PROXY_ALLOWED_HOSTS:
        raise HTTPException(403, f"Host '{host}' is not allowlisted for WMS proxy")
    if parsed.port not in (None, 443):
        raise HTTPException(403, "Non-standard ports are not permitted")
    if not extra_params:
        return raw_url.strip()
    merged = dict(parse_qsl(parsed.query, keep_blank_values=True))
    merged.update(extra_params)
    return urlunparse(parsed._replace(query=urlencode(merged)))


@app.get("/api/v1/tiles/wms-proxy")
async def wms_proxy(request: Request, url: str = Query(min_length=12, max_length=2048)):
    extra_params = {k: v for k, v in request.query_params.items() if k != "url"}
    target_url = _validate_wms_proxy_url(url, extra_params)
    try:
        resp = await isro_get(None, target_url, timeout=ISRO_TIMEOUT, follow_redirects=False)
    except Exception as exc:
        raise HTTPException(502, f"Upstream tile server error: {type(exc).__name__}: {exc}") from exc
    if 300 <= resp.status_code < 400:
        raise HTTPException(502, "Upstream redirect blocked by WMS proxy")
    content_type = resp.headers.get("content-type", "image/png")
    return Response(
        content=resp.content,
        status_code=resp.status_code,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=1800"},
    )


@app.get("/api/v1/official-alerts")
async def official_alerts(lang: str | None = Query(default=None)):
    if OFFICIAL_FEEDS_ENABLED and not live.official.get("updated_at"):
        await live.refresh_official()
    all_items = ensure_official_languages(live.official.get("items", []))
    available_languages = summarize_languages(all_items)
    target = (lang or "").strip()
    if target and target.lower() != "all":
        target_low = target.lower()
        items = [
            item
            for item in all_items
            if item.get("language", "").lower() == target_low
            or item.get("language_code", "").lower() == target_low
        ]
        active_language = target
    else:
        items = all_items
        active_language = "all"
    return {
        "live": OFFICIAL_FEEDS_ENABLED,
        "updated_at": live.official.get("updated_at"),
        "items": items,
        "total_items": len(all_items),
        "available_languages": available_languages,
        "active_language": active_language,
        "errors": live.official.get("errors", []),
        "sources": live.official.get("sources", []),
        "note": "Official CAP feeds and GSI bulletin status are contextual information. They do not validate this screening score.",
    }
@app.post("/api/v1/official-alerts/refresh")
async def refresh_official_alerts(): return await live.refresh_official()
@app.get("/api/v1/maps/config")
def maps_config():
    return {
        "google_maps_configured": bool(GOOGLE_MAPS_API_KEY),
        "google_maps_api_key": GOOGLE_MAPS_API_KEY,
        "maps_3d_library": "maps3d",
    }

@app.get("/api/v1/terrain-mesh")
async def terrain_mesh(
    lat: float = Query(ge=6.0, le=37.5),
    lon: float = Query(ge=68.0, le=97.5),
    span_deg: float = Query(default=0.025, ge=0.005, le=0.1),
    grid: int = Query(default=9, ge=5, le=15),
):
    if not LIVE_DATA_ENABLED:
        raise HTTPException(409, "Live data disabled by configuration")
    try:
        return await live.get_terrain_mesh(lat, lon, span_deg=span_deg, grid=grid)
    except Exception as e:
        raise HTTPException(502, f"DEM terrain mesh unavailable: {e}")

@app.get("/api/v1/telemetry/zones")
async def telemetry_zones():
    if LIVE_DATA_ENABLED and not live.cache and not live.refreshing:
        await live.refresh()
    rows=live.zone_rows()
    zones_with_weather=[]
    for r in rows:
        wx=r.get("weather")
        if not wx:
            continue
        rain_vals=[v for v in (wx.get("hourly") or {}).get("precipitation",[]) if isinstance(v,(int,float)) and math.isfinite(v)]
        zones_with_weather.append({
            "id":r["id"],
            "name":r["name"],
            "state":r["state"],
            "region":r["region"],
            "lat":r["lat"],
            "lon":r["lon"],
            "risk_score":r.get("risk_score"),
            "status":r.get("status"),
            "rainfall_24h":wx.get("rainfall_24h"),
            "antecedent_rainfall_7d":wx.get("antecedent_rainfall_7d"),
            "soil_moisture":wx.get("soil_moisture"),
            "peak_hourly_rain":round(max(rain_vals),2) if rain_vals else None,
            "series_end_local":wx.get("series_end_local"),
        })
    return {"zones":zones_with_weather}


@app.get("/api/v1/telemetry/batch")
async def telemetry_batch(zone_ids:str=Query(min_length=1,max_length=400)):
    if LIVE_DATA_ENABLED and not live.cache and not live.refreshing:
        await live.refresh()
    wanted=[z.strip() for z in zone_ids.split(",") if z.strip()][:6]
    by_id={r["id"]:r for r in live.zone_rows() if r.get("weather")}
    series=[]
    for zid in wanted:
        z=by_id.get(zid)
        if not z: continue
        wx=z["weather"]
        series.append({
            "live":True,"zone_id":z["id"],"zone":z["name"],"state":z["state"],"region":z["region"],
            "lat":z["lat"],"lon":z["lon"],"risk_score":z.get("risk_score"),"status":z.get("status"),
            "source":wx["source"],"retrieved_at":wx["retrieved_at"],
            "series_end_local":wx["series_end_local"],"hourly":wx["hourly"],
            "summary":{"rainfall_24h":wx.get("rainfall_24h"),
                       "antecedent_rainfall_7d":wx.get("antecedent_rainfall_7d"),
                       "soil_moisture":wx.get("soil_moisture"),
                       "model_elevation":wx.get("model_elevation")},
            "sensor_readings":z.get("sensor_context",{}).get("readings",[]),
        })
    return {"series":series}

@app.get("/api/v1/telemetry")
async def telemetry(zone_id:str|None=Query(default=None)):
    if LIVE_DATA_ENABLED and not live.cache and not live.refreshing:
        await live.refresh()
    rows=live.zone_rows()
    if zone_id is not None:
        z=next((r for r in rows if r["id"]==zone_id and r.get("weather")),None)
        if not z: raise HTTPException(404,"Zone not found or has no weather data")
    else:
        z=max((r for r in rows if r.get("weather")),key=lambda r:r["risk_score"] or 0,default=None)
    if not z: return {"live":False,"note":"No cached live weather yet. Refresh first."}
    wx=z["weather"]
    return {"live":True,"zone_id":z["id"],"zone":z["name"],"state":z["state"],"region":z["region"],
            "lat":z["lat"],"lon":z["lon"],"risk_score":z.get("risk_score"),"status":z.get("status"),
            "source":wx["source"],"retrieved_at":wx["retrieved_at"],
            "series_end_local":wx["series_end_local"],"hourly":wx["hourly"],
            "summary":{"rainfall_24h":wx.get("rainfall_24h"),
                       "antecedent_rainfall_7d":wx.get("antecedent_rainfall_7d"),
                       "soil_moisture":wx.get("soil_moisture"),
                       "model_elevation":wx.get("model_elevation")},
            "sensor_readings":z.get("sensor_context",{}).get("readings",[]),
            "note":"Weather-model series. Fresh registered sensor readings, when present, are shown separately and can override compatible rainfall/moisture inputs."}

class ReportInput(BaseModel):
    zone:str=Field(min_length=1,max_length=120); severity:str=Field(pattern="^(Low|Medium|High)$")
    note:str=Field(min_length=3,max_length=1000); reporter:str=Field(default="Local observer",min_length=1,max_length=80)
@app.get("/api/v1/reports")
def reports(): return {"live":False,"user_submitted":True,"reports":store.reports(),"note":"Local user reports stored in SQLite; not verified field observations."}
@app.post("/api/v1/reports")
def add_report(x:ReportInput): return store.add_report(x.zone,x.severity,x.note,x.reporter)
class AckInput(BaseModel): note:str=Field(default="Reviewed locally",max_length=300)
@app.post("/api/v1/alerts/{zone_id}/acknowledge")
def ack(zone_id:str,x:AckInput):
    if not any(z["id"]==zone_id for z in live.zones): raise HTTPException(404,"Zone not found")
    store.acknowledge(zone_id,x.note); return {"acknowledged":True,"note":"Local review record only. No alert was dispatched."}
@app.get("/api/v1/alerts/acknowledgements")
def acks(): return store.acknowledgements()

@app.get("/api/v1/alerts/deliveries")
def alert_deliveries(): return {"configuration":delivery_status(),"deliveries":store.deliveries()}
@app.post("/api/v1/alerts/{zone_id}/dispatch")
async def dispatch_alert(zone_id:str,x:DispatchInput):
    row=next((z for z in live.zone_rows() if z["id"]==zone_id),None)
    if not row: raise HTTPException(404,"Zone not found")
    if row.get("risk_score") is None or row["risk_score"]<50: raise HTTPException(409,"Only Warning/Critical screening rows can be dispatched.")
    try: return {"deliveries":await dispatch(row,x.channels,x.note),"note":"Delivery results are recorded locally. This app cannot issue an official NDMA/SDMA warning."}
    except RuntimeError as e: raise HTTPException(409,str(e))

def require_sensor_token(token):
    if SENSOR_INGEST_TOKEN and not (token and secrets.compare_digest(token,SENSOR_INGEST_TOKEN)): raise HTTPException(401,"Invalid sensor ingestion token")
@app.get("/api/v1/sensors")
def list_sensors(): return {"sensors":store.sensors(),"ingestion":{"token_required":bool(SENSOR_INGEST_TOKEN),"freshness_seconds":SENSOR_STALE_SECONDS}}
@app.post("/api/v1/sensors")
def register_sensor(x:SensorInput,x_sensor_token:str|None=Header(default=None)):
    require_sensor_token(x_sensor_token)
    if x.zone_id and not any(z["id"]==x.zone_id for z in live.zones): raise HTTPException(422,"zone_id must be one of the configured reference-point IDs")
    if (x.lat is None)!=(x.lon is None): raise HTTPException(422,"lat and lon must be supplied together")
    if not x.zone_id and x.lat is None: raise HTTPException(422,"Assign a zone_id or provide sensor coordinates")
    return store.upsert_sensor(x.model_dump())
@app.get("/api/v1/sensors/{sensor_id}/readings")
def list_sensor_readings(sensor_id:str):
    if not store.sensor(sensor_id): raise HTTPException(404,"Sensor not found")
    return {"readings":store.sensor_readings(sensor_id)}
@app.post("/api/v1/sensors/{sensor_id}/readings")
def ingest_sensor_readings(sensor_id:str,x:SensorReadingInput,x_sensor_token:str|None=Header(default=None)):
    require_sensor_token(x_sensor_token)
    accepted=store.add_sensor_readings(sensor_id,x.collected_at,x.model_dump()["measurements"])
    if not accepted: raise HTTPException(404,"Sensor not found; register it before sending readings")
    return accepted

# Legacy-compatible routes retained where meaningful.
@app.post("/api/v1/hazards/seed")
def seed(): return {"inserted":0,"note":"Curated reference zones are defined in backend/app/zones.py; no MongoDB required."}

if FRONTEND.exists(): app.mount("/",StaticFiles(directory=FRONTEND,html=True),name="web")
