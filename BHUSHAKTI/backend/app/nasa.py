"""NASA Earth observations: zero-key public feeds (POWER, EONET, GIBS) plus optional Earthdata adapters.

Public adapters run by default when NASA_PUBLIC_ENABLED is True; optional GPM IMERG and SMAP L4
adapters remain disabled unless explicitly enabled with Earthdata credentials.
All outputs are contextual observations and are never blended into the screening score.
"""
import asyncio
import math
import tempfile
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote
import httpx

from .config import HTTP_TIMEOUT, NASA_GPM_ENABLED, NASA_PUBLIC_ENABLED, NASA_SMAP_ENABLED, USER_AGENT
from .providers import haversine, iso, utcnow

POWER_API_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
EONET_API_URL = "https://eonet.gsfc.nasa.gov/api/v3/events"
GIBS_WMTS_BASE = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best"
NASA_PUBLIC_TIMEOUT = min(HTTP_TIMEOUT, 8.0)


def _login():
    import earthaccess

    auth = earthaccess.login(strategy="environment")
    if not auth.authenticated:
        auth = earthaccess.login(strategy="netrc")
    if not auth.authenticated:
        raise RuntimeError("Earthdata authentication failed; configure environment variables or ~/.netrc")
    return earthaccess


def _latest(short_name, lat, lon, days):
    ea = _login()
    now = utcnow()
    results = ea.search_data(
        short_name=short_name,
        temporal=(now - timedelta(days=days), now),
        point=(lon, lat),
        count=1,
        sort_key="-start_date",
    )
    if not results:
        raise RuntimeError(f"No recent {short_name} granule found")
    with tempfile.TemporaryDirectory(prefix="bhushakti-nasa-") as tmp:
        files = ea.download(results, local_path=tmp)
        if not files:
            raise RuntimeError("NASA granule download returned no file")
        return _sample(short_name, Path(files[0]), lat, lon)


def _sample(short_name, path, lat, lon):
    import h5py
    import numpy as np

    with h5py.File(path, "r") as h:
        if short_name == "GPM_3IMERGHHE":
            ds = h["Grid/precipitationCal"]
            lats = h["Grid/lat"][:]
            lons = h["Grid/lon"][:]
            iy = int(np.argmin(abs(lats - lat)))
            ix = int(np.argmin(abs(lons - lon)))
            arr = ds[:]
            # IMERG arrays may be time-major or longitude-major depending on access path.
            if arr.shape[-2:] == (len(lons), len(lats)):
                val = arr[..., ix, iy]
            elif arr.shape[-2:] == (len(lats), len(lons)):
                val = arr[..., iy, ix]
            else:
                raise RuntimeError(f"Unexpected IMERG shape {arr.shape}")
            val = float(np.asarray(val).reshape(-1)[0])
            if not math.isfinite(val) or val < -1:
                raise RuntimeError("IMERG fill/missing value at point")
            return {
                "observation": "IMERG Early half-hour precipitation rate",
                "value": round(max(0, val), 3),
                "unit": "mm/hr",
                "half_hour_accumulation_mm": round(max(0, val) * 0.5, 3),
                "product": short_name,
                "grid_resolution": "0.1 degree",
                "retrieved_at": iso(utcnow()),
                "source_url": "https://gpm.nasa.gov/data/directory",
                "note": "Near-real-time satellite estimate; latency and grid averaging apply. Not a 24-hour total.",
            }
        if short_name == "SPL4SMGP":
            from pyproj import Transformer

            ds = h["Geophysical_Data/sm_surface"]
            # EASE-Grid 2.0 Global (EPSG:6933), 9 km cells, 3856 columns x 1624 rows.
            x, y = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True).transform(lon, lat)
            col = int(math.floor((x + 17367530.45) / 9008.05))
            row = int(math.floor((7314540.83 - y) / 9008.05))
            if not (0 <= row < 1624 and 0 <= col < 3856):
                raise RuntimeError("Point outside SMAP land grid")
            val = float(ds[..., row, col].reshape(-1)[0]) if ds.ndim > 2 else float(ds[row, col])
            if not math.isfinite(val) or val < 0 or val > 1:
                raise RuntimeError("SMAP fill/missing value at point")
            return {
                "observation": "SMAP L4 surface soil moisture (0-5 cm)",
                "value": round(val * 100, 2),
                "unit": "% volumetric",
                "product": short_name,
                "grid_resolution": "9 km",
                "retrieved_at": iso(utcnow()),
                "source_url": "https://nsidc.org/data/spl4smgp/versions/8",
                "note": "Model-assimilated satellite product; not percent saturation or a local sensor.",
            }
    raise RuntimeError("Unsupported NASA product")


def _valid_power_series(series: dict | None) -> list[tuple[str, float]]:
    """Filter negative fill values (e.g. -999.0) and return ascending (YYYYMMDD, value) pairs."""
    if not isinstance(series, dict):
        return []
    out: list[tuple[str, float]] = []
    for day, raw in sorted(series.items()):
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            val = float(raw)
            if math.isfinite(val) and val >= 0.0:
                out.append((str(day), val))
    return out


def _format_power_date(day: str | None) -> str | None:
    if not day:
        return None
    if len(day) == 8 and day.isdigit():
        return f"{day[:4]}-{day[4:6]}-{day[6:8]}"
    return day


async def fetch_power_hydrology(client: httpx.AsyncClient, lat: float, lon: float, days: int = 10) -> dict:
    """Fetch NASA POWER daily agroclimatology precipitation & soil wetness over the last N days."""
    now = utcnow()
    start_dt = (now - timedelta(days=max(1, days))).strftime("%Y%m%d")
    end_dt = now.strftime("%Y%m%d")
    params = {
        "parameters": "PRECTOTCORR,GWETTOP,GWETROOT",
        "community": "AG",
        "longitude": round(float(lon), 4),
        "latitude": round(float(lat), 4),
        "start": start_dt,
        "end": end_dt,
        "format": "JSON",
    }
    resp = await client.get(POWER_API_URL, params=params, timeout=NASA_PUBLIC_TIMEOUT)
    resp.raise_for_status()
    payload = resp.json()
    param_data = payload.get("properties", {}).get("parameter", {})

    precip = _valid_power_series(param_data.get("PRECTOTCORR"))
    gwet_top = _valid_power_series(param_data.get("GWETTOP"))
    gwet_root = _valid_power_series(param_data.get("GWETROOT"))

    latest_raw_date = (precip[-1][0] if precip else gwet_top[-1][0] if gwet_top else gwet_root[-1][0] if gwet_root else None)
    if latest_raw_date is None:
        return {
            "available": False,
            "product": "NASA POWER",
            "latest_date": None,
            "precip_latest_mm_day": None,
            "precip_7d_mm": None,
            "surface_wetness_pct": None,
            "root_wetness_pct": None,
            "valid_days": 0,
            "source": "NASA POWER Agroclimatology Daily",
            "source_url": "https://power.larc.nasa.gov/",
            "retrieved_at": iso(utcnow()),
            "error": "No valid non-fill NASA POWER observations in window",
        }

    precip_latest = round(precip[-1][1], 2) if precip else None
    precip_7d = round(sum(v for _, v in precip[-7:]), 2) if precip else None
    surface_pct = round(min(100.0, max(0.0, gwet_top[-1][1] * 100.0)), 1) if gwet_top else None
    root_pct = round(min(100.0, max(0.0, gwet_root[-1][1] * 100.0)), 1) if gwet_root else None

    return {
        "available": True,
        "product": "NASA POWER",
        "latest_date": _format_power_date(latest_raw_date),
        "precip_latest_mm_day": precip_latest,
        "precip_7d_mm": precip_7d,
        "surface_wetness_pct": surface_pct,
        "root_wetness_pct": root_pct,
        "valid_days": len(precip),
        "source": "NASA POWER Agroclimatology Daily (PRECTOTCORR / GWETTOP / GWETROOT)",
        "source_url": "https://power.larc.nasa.gov/",
        "retrieved_at": iso(utcnow()),
        "note": "0.5° × 0.625° MERRA-2 / satellite daily hydrology context; not a local rain gauge.",
    }


def _extract_eonet_point(geometries: list) -> tuple[float, float, str | None] | None:
    """Extract latest (lat, lon, date) from EONET Point or Polygon geometry list."""
    if not geometries:
        return None
    latest = geometries[-1]
    coords = latest.get("coordinates")
    gtype = (latest.get("type") or "").lower()
    ev_date = latest.get("date")
    if gtype == "point" and isinstance(coords, list) and len(coords) >= 2:
        return float(coords[1]), float(coords[0]), ev_date
    if gtype == "polygon" and isinstance(coords, list) and coords and isinstance(coords[0], list) and coords[0]:
        ring = coords[0]
        lons = [float(p[0]) for p in ring if isinstance(p, (list, tuple)) and len(p) >= 2]
        lats = [float(p[1]) for p in ring if isinstance(p, (list, tuple)) and len(p) >= 2]
        if lons and lats:
            return sum(lats) / len(lats), sum(lons) / len(lons), ev_date
    return None


async def fetch_eonet_events(
    client: httpx.AsyncClient,
    lat: float,
    lon: float,
    days: int = 60,
    limit: int = 50,
    radius_km: float = 1200.0,
) -> dict:
    """Fetch open NASA EONET v3 natural events and filter/annotate near India or query point."""
    params = {"status": "open", "days": days, "limit": limit}
    resp = await client.get(EONET_API_URL, params=params, timeout=NASA_PUBLIC_TIMEOUT)
    resp.raise_for_status()
    payload = resp.json()
    raw_events = payload.get("events", [])
    matched: list[dict] = []

    for ev in raw_events:
        pt = _extract_eonet_point(ev.get("geometry") or [])
        if pt is None:
            continue
        ev_lat, ev_lon, ev_date = pt
        dist = round(haversine(lat, lon, ev_lat, ev_lon), 1)
        in_india = 6.0 <= ev_lat <= 38.0 and 67.0 <= ev_lon <= 98.0
        if not (in_india or dist <= radius_km):
            continue
        cats = ev.get("categories") or []
        sources = ev.get("sources") or []
        matched.append({
            "id": ev.get("id"),
            "title": ev.get("title"),
            "category": cats[0].get("title") if cats else "Natural Event",
            "category_id": cats[0].get("id") if cats else None,
            "date": ev_date,
            "lat": round(ev_lat, 4),
            "lon": round(ev_lon, 4),
            "distance_km": dist,
            "in_india_region": in_india,
            "link": (sources[0].get("url") if sources else None) or ev.get("link"),
        })

    matched.sort(key=lambda item: item["distance_km"])
    return {
        "available": True,
        "product": "NASA EONET v3",
        "events": matched,
        "nearby_count": len(matched),
        "total_open_scanned": len(raw_events),
        "radius_km": radius_km,
        "source": "NASA Earth Observatory Natural Event Tracker (EONET v3)",
        "source_url": "https://eonet.gsfc.nasa.gov/docs/v3",
        "retrieved_at": iso(utcnow()),
        "note": "Active open natural hazard events within 1,200 km or India region (6°–38°N, 67°–98°E).",
    }


def gibs_imerg_metadata(date_str: str | None = None) -> dict:
    """Return NASA GIBS WMTS tile metadata for GPM IMERG precipitation satellite imagery."""
    resolved_date = date_str or (utcnow() - timedelta(days=1)).strftime("%Y-%m-%d")
    tile_url = (
        f"{GIBS_WMTS_BASE}/IMERG_Precipitation_Rate/default/{resolved_date}"
        "/GoogleMapsCompatible_Level6/{z}/{y}/{x}.png"
    )
    return {
        "available": True,
        "product": "NASA GIBS GPM IMERG Precipitation",
        "layer": "IMERG_Precipitation_Rate",
        "date": resolved_date,
        "tile_matrix_set": "GoogleMapsCompatible_Level6",
        "max_zoom": 6,
        "tile_url_template": tile_url,
        "proxy_tile_url_template": f"/api/v1/tiles/wms-proxy?url={quote(tile_url, safe='{}/:')}",
        "source": "NASA Global Imagery Browse Services (GIBS)",
        "source_url": "https://nasa-gibs.github.io/gibs-api-docs/",
        "attribution": "NASA GIBS / GPM IMERG",
    }


def _fmt_num(val) -> str:
    return "—" if val is None else str(val)


def _power_observation_cards(power: dict) -> list[dict]:
    """Convert NASA POWER summary into uniform observation cards."""
    if not power.get("available"):
        return [{
            "product": "NASA POWER",
            "available": False,
            "error": power.get("error", "NASA POWER unavailable"),
        }]
    cards: list[dict] = []
    date_note = f"Latest valid date {power.get('latest_date')}; 0.5° daily grid context."
    if power.get("precip_latest_mm_day") is not None:
        cards.append({
            "observation": f"NASA POWER daily precipitation ({power['latest_date']})",
            "value": power["precip_latest_mm_day"],
            "unit": f"mm/day (7d: {_fmt_num(power.get('precip_7d_mm'))} mm)",
            "product": "NASA POWER",
            "source_url": power["source_url"],
            "note": date_note,
            "available": True,
        })
    if power.get("surface_wetness_pct") is not None:
        cards.append({
            "observation": "NASA POWER surface & root soil wetness",
            "value": power["surface_wetness_pct"],
            "unit": f"% surface (root: {_fmt_num(power.get('root_wetness_pct'))}%)",
            "product": "NASA POWER",
            "source_url": power["source_url"],
            "note": date_note,
            "available": True,
        })
    return cards


def _eonet_observation_card(eonet: dict) -> dict:
    if not eonet.get("available"):
        return {
            "product": "NASA EONET v3",
            "available": False,
            "error": eonet.get("error", "NASA EONET unavailable"),
        }
    count = eonet.get("nearby_count", 0)
    top = eonet["events"][0]["title"] if count else "No open events within 1,200 km / India"
    return {
        "observation": "NASA EONET v3 active natural events",
        "value": count,
        "unit": f"events ({top})",
        "product": "NASA EONET v3",
        "source_url": eonet["source_url"],
        "note": eonet["note"],
        "available": True,
    }


def nasa_source_entries() -> list[dict]:
    """Return /api/v1/sources entries for live public NASA Earth observation adapters."""
    status = "live" if NASA_PUBLIC_ENABLED else "disabled"
    return [
        {
            "name": "NASA POWER Hydrology & Soil Wetness",
            "url": "https://power.larc.nasa.gov/",
            "role": "Daily satellite/reanalysis precipitation (PRECTOTCORR) and surface/root soil wetness (GWETTOP/GWETROOT)",
            "key_required": False,
            "enabled": NASA_PUBLIC_ENABLED,
            "status": status,
            "category": "nasa",
        },
        {
            "name": "NASA EONET v3 Natural Events",
            "url": "https://eonet.gsfc.nasa.gov/docs/v3",
            "role": "Active global natural hazard events filtered for India and 1,200 km search radius",
            "key_required": False,
            "enabled": NASA_PUBLIC_ENABLED,
            "status": status,
            "category": "nasa",
        },
        {
            "name": "NASA GIBS WMTS Satellite Imagery",
            "url": "https://nasa-gibs.github.io/gibs-api-docs/",
            "role": "GPM IMERG satellite precipitation rate map tiles (WMTS)",
            "key_required": False,
            "enabled": NASA_PUBLIC_ENABLED,
            "status": status,
            "category": "nasa",
        },
    ]


async def _run_public_nasa(client: httpx.AsyncClient, lat: float, lon: float) -> tuple[dict, dict, dict]:
    power_res, eonet_res = await asyncio.gather(
        fetch_power_hydrology(client, lat, lon),
        fetch_eonet_events(client, lat, lon),
        return_exceptions=True,
    )
    if isinstance(power_res, Exception):
        power_res = {
            "available": False,
            "product": "NASA POWER",
            "error": f"{type(power_res).__name__}: {power_res}",
            "source_url": "https://power.larc.nasa.gov/",
        }
    if isinstance(eonet_res, Exception):
        eonet_res = {
            "available": False,
            "product": "NASA EONET v3",
            "events": [],
            "nearby_count": 0,
            "error": f"{type(eonet_res).__name__}: {eonet_res}",
            "source_url": "https://eonet.gsfc.nasa.gov/docs/v3",
        }
    return power_res, eonet_res, gibs_imerg_metadata()


async def observations(lat: float, lon: float, client: httpx.AsyncClient | None = None) -> dict:
    """Gather enabled public NASA sources (POWER, EONET, GIBS) and optional Earthdata adapters."""
    earthdata_tasks = []
    earthdata_names = []
    if NASA_GPM_ENABLED:
        earthdata_names.append("GPM IMERG Early")
        earthdata_tasks.append(asyncio.to_thread(_latest, "GPM_3IMERGHHE", lat, lon, 2))
    if NASA_SMAP_ENABLED:
        earthdata_names.append("SMAP L4")
        earthdata_tasks.append(asyncio.to_thread(_latest, "SPL4SMGP", lat, lon, 5))

    if not NASA_PUBLIC_ENABLED and not earthdata_tasks:
        return {
            "enabled": False,
            "public_enabled": False,
            "earthdata_enabled": False,
            "observations": [],
            "power": {"available": False, "error": "NASA public adapters disabled"},
            "eonet": {"available": False, "events": [], "nearby_count": 0},
            "gibs": gibs_imerg_metadata(),
            "note": "NASA adapters disabled. Free environmental sources remain active.",
        }

    power_res: dict = {"available": False, "error": "NASA public adapters disabled"}
    eonet_res: dict = {"available": False, "events": [], "nearby_count": 0}
    gibs_res: dict = gibs_imerg_metadata()

    async def _fetch_public():
        if not NASA_PUBLIC_ENABLED:
            return power_res, eonet_res, gibs_res
        if client is not None:
            return await _run_public_nasa(client, lat, lon)
        async with httpx.AsyncClient(
            timeout=NASA_PUBLIC_TIMEOUT,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
        ) as owned:
            return await _run_public_nasa(owned, lat, lon)

    public_future = _fetch_public()
    earthdata_future = asyncio.gather(*earthdata_tasks, return_exceptions=True) if earthdata_tasks else None

    if earthdata_future is not None:
        (power_res, eonet_res, gibs_res), ed_results = await asyncio.gather(public_future, earthdata_future)
    else:
        power_res, eonet_res, gibs_res = await public_future
        ed_results = []

    obs: list[dict] = []
    if NASA_PUBLIC_ENABLED:
        obs.extend(_power_observation_cards(power_res))
        obs.append(_eonet_observation_card(eonet_res))

    for name, r in zip(earthdata_names, ed_results):
        if isinstance(r, Exception):
            obs.append({"product": name, "error": str(r), "available": False})
        else:
            obs.append(dict(r, available=True))

    return {
        "enabled": True,
        "public_enabled": NASA_PUBLIC_ENABLED,
        "earthdata_enabled": bool(earthdata_tasks),
        "power": power_res,
        "eonet": eonet_res,
        "gibs": gibs_res,
        "observations": obs,
        "retrieved_at": iso(utcnow()),
        "note": "NASA public context (POWER, EONET, GIBS) and optional Earthdata adapters. Never blended into screening score.",
    }
