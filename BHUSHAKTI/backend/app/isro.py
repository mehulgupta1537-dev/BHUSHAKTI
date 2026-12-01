"""ISRO / NRSC Bhuvan, MOSDAC, and Bhoonidhi context adapters.

Integrates live Bhuvan NRSC landslide inventory (WMS GetFeatureInfo + GetMap overlays),
CartoDEM / watershed / LULC WMS metadata, and MOSDAC / Bhoonidhi portal references.
All ISRO outputs are contextual geospatial/historical evidence and are never blended into the screening score.
"""
import ssl
from urllib.parse import quote, urlencode
import httpx

from .config import HTTP_TIMEOUT, ISRO_SOURCES_ENABLED, USER_AGENT
from .providers import haversine, iso, utcnow
from .zones import seed_zones

BHUVAN_VEC2_WMS = "https://bhuvan-vec2.nrsc.gov.in/bhuvan/wms"
BHUVAN_VEC1_WMS = "https://bhuvan-vec1.nrsc.gov.in/bhuvan/gwc/service/wms"
BHUVAN_RAS2_WMS = "https://bhuvan-ras2.nrsc.gov.in/mapcache"
MOSDAC_URL = "https://www.mosdac.gov.in/"
BHOONIDHI_URL = "https://bhoonidhi.nrsc.gov.in/"
BHUVAN_LANDSLIDE_PORTAL = "https://bhuvan-app1.nrsc.gov.in/disaster/disaster.php?id=landslide"

ISRO_TIMEOUT = min(HTTP_TIMEOUT, 6.0)

STATE_LANDSLIDE_LAYERS: dict[str, str] = {
    "Sikkim": "disaster:SK_LS_180911,disaster:AR_SLIM_2014_GCS",
    "Kerala": "disaster:kl_landslides_new,disaster:KERALA_MERGE_gcs",
    "Himachal Pradesh": "disaster:HP_SLIM_2014_GCS",
    "Uttarakhand": "lhz_invent_kedarnath,disaster:nainital_L_Oct_2021_GCS",
    "Jammu & Kashmir": "disaster:JK_SLIM_2014_GCS",
    "Arunachal Pradesh": "disaster:AR_SLIM_2014_GCS",
    "Assam": "disaster:AS_SLIM_2014_GCS",
    "Maharashtra": "disaster:Taliye_final_merge_2_CGS",
    "Tamil Nadu": "disaster:TN_merge_gcs",
    "Karnataka": "disaster:Karnatka_gcs",
    "Mizoram": "disaster:AR_SLIM_2014_GCS",
    "Manipur": "disaster:AR_SLIM_2014_GCS",
    "Nagaland": "disaster:AR_SLIM_2014_GCS",
    "Meghalaya": "disaster:AR_SLIM_2014_GCS",
    "West Bengal": "disaster:AR_SLIM_2014_GCS",
}

_STATE_ALIASES = {
    **{k.lower(): k for k in STATE_LANDSLIDE_LAYERS},
    "jammu and kashmir": "Jammu & Kashmir",
    "j&k": "Jammu & Kashmir",
    "jk": "Jammu & Kashmir",
}

# Coarse regional boxes used when no explicit state is given and no reference zone is close by.
_STATE_BOXES: list[tuple[str, float, float, float, float]] = [
    ("Sikkim", 27.0, 28.2, 88.0, 89.0),
    ("West Bengal", 26.4, 27.25, 87.9, 89.1),
    ("Kerala", 8.1, 12.8, 74.8, 77.6),
    ("Tamil Nadu", 8.0, 13.5, 76.3, 80.4),
    ("Karnataka", 11.5, 18.5, 74.0, 78.6),
    ("Maharashtra", 15.6, 22.1, 72.6, 80.9),
    ("Uttarakhand", 28.7, 31.5, 77.5, 81.1),
    ("Himachal Pradesh", 30.3, 33.3, 75.5, 79.0),
    ("Jammu & Kashmir", 32.2, 35.5, 73.5, 77.2),
    ("Arunachal Pradesh", 26.6, 29.5, 91.5, 97.5),
    ("Meghalaya", 25.0, 26.2, 89.8, 92.8),
    ("Nagaland", 25.2, 27.1, 93.3, 95.3),
    ("Manipur", 23.8, 25.7, 93.0, 94.8),
    ("Mizoram", 21.9, 24.5, 92.2, 93.4),
    ("Assam", 24.1, 27.9, 89.7, 96.0),
]

_ZONES_CACHE = seed_zones()


def normalize_state_name(state: str | None) -> str | None:
    if not state:
        return None
    cleaned = " ".join(state.strip().split())
    return _STATE_ALIASES.get(cleaned.lower(), cleaned)


def infer_state_for_coords(lat: float, lon: float) -> str | None:
    """Infer the likely Indian state for (lat, lon) via nearest corridor or coarse regional bbox."""
    nearest = min(_ZONES_CACHE, key=lambda z: haversine(lat, lon, z["lat"], z["lon"]))
    nearest_km = haversine(lat, lon, nearest["lat"], nearest["lon"])
    if nearest_km <= 45.0:
        return nearest["state"]
    for name, min_lat, max_lat, min_lon, max_lon in _STATE_BOXES:
        if min_lat <= lat <= max_lat and min_lon <= lon <= max_lon:
            return name
    if nearest_km <= 250.0:
        return nearest["state"]
    return None


def resolve_landslide_layer(lat: float, lon: float, state: str | None = None) -> tuple[str, str | None]:
    """Return (bhuvan_layer_name, resolved_state) for the target location."""
    resolved = normalize_state_name(state) or infer_state_for_coords(lat, lon)
    if resolved and resolved in STATE_LANDSLIDE_LAYERS:
        return STATE_LANDSLIDE_LAYERS[resolved], resolved
    # Regional fallback for unmapped states (e.g. Ladakh, Andhra Pradesh)
    if lat < 15.5 and lon < 77.5:
        return "disaster:kl_landslides_new,disaster:KERALA_MERGE_gcs", resolved
    if lat > 28.5 and lon < 81.5:
        return "disaster:HP_SLIM_2014_GCS", resolved
    return "disaster:AR_SLIM_2014_GCS", resolved


def _is_ssl_verify_error(exc: BaseException) -> bool:
    """Return True when an exception chain indicates TLS/CA certificate verification failure."""
    cur: BaseException | None = exc
    seen: set[int] = set()
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, ssl.SSLError):
            return True
        msg = str(cur).lower()
        if "certificate_verify_failed" in msg or "certificate verify failed" in msg or "ssl" in msg and "cert" in msg:
            return True
        cur = cur.__cause__ or cur.__context__
    return False


async def isro_get(
    client: httpx.AsyncClient | None,
    url: str,
    params: dict | None = None,
    headers: dict | None = None,
    timeout: float = ISRO_TIMEOUT,
    follow_redirects: bool = True,
) -> httpx.Response:
    """Execute GET against ISRO/NRSC endpoints with short timeout and CA-failure SSL fallback."""

    async def _attempt(active_client: httpx.AsyncClient) -> httpx.Response:
        return await active_client.get(url, params=params, headers=headers, timeout=timeout)

    try:
        if client is not None:
            return await _attempt(client)
        async with httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=follow_redirects,
        ) as owned:
            return await _attempt(owned)
    except Exception as exc:
        if _is_ssl_verify_error(exc):
            async with httpx.AsyncClient(
                verify=False,
                timeout=timeout,
                headers={"User-Agent": USER_AGENT},
                follow_redirects=follow_redirects,
            ) as fallback_client:
                return await _attempt(fallback_client)
        if isinstance(exc, httpx.RemoteProtocolError):
            async with httpx.AsyncClient(
                timeout=timeout,
                headers={"User-Agent": USER_AGENT},
                follow_redirects=follow_redirects,
            ) as retry_client:
                return await _attempt(retry_client)
        raise


def build_wms_proxy_base(wms_base_url: str) -> str:
    """Base proxy URL suitable for Leaflet L.tileLayer.wms(base, options)."""
    return f"/api/v1/tiles/wms-proxy?url={quote(wms_base_url, safe='')}"


def build_wms_overlay_url_template(wms_base_url: str, layers: str, via_proxy: bool = True) -> str:
    """Build a WMS 1.1.1 EPSG:3857 tile URL template with {bbox-epsg-3857} placeholder."""
    qs = urlencode({
        "SERVICE": "WMS",
        "VERSION": "1.1.1",
        "REQUEST": "GetMap",
        "FORMAT": "image/png",
        "TRANSPARENT": "true",
        "LAYERS": layers,
        "SRS": "EPSG:3857",
        "WIDTH": "256",
        "HEIGHT": "256",
    })
    direct = f"{wms_base_url}?{qs}&BBOX={{bbox-epsg-3857}}"
    if not via_proxy:
        return direct
    return f"/api/v1/tiles/wms-proxy?url={quote(direct, safe='{}')}"


def isro_layers_metadata(state: str | None = None, lat: float | None = None, lon: float | None = None) -> dict:
    """Return ISRO Bhuvan WMS overlay metadata for Leaflet and MapLibre 3D rendering."""
    if lat is not None and lon is not None:
        landslide_layer, resolved_state = resolve_landslide_layer(lat, lon, state=state)
    else:
        resolved_state = normalize_state_name(state)
        landslide_layer = STATE_LANDSLIDE_LAYERS.get(resolved_state or "", "disaster:AR_SLIM_2014_GCS")

    return {
        "landslide_inventory": {
            "id": "isro-landslide",
            "name": "ISRO Bhuvan NRSC Landslide Inventory",
            "wms_url": BHUVAN_VEC2_WMS,
            "proxy_wms_base": build_wms_proxy_base(BHUVAN_VEC2_WMS),
            "layers": landslide_layer,
            "resolved_state": resolved_state,
            "proxy_tile_url_template": build_wms_overlay_url_template(BHUVAN_VEC2_WMS, landslide_layer),
            "state_layers": STATE_LANDSLIDE_LAYERS,
        },
        "watershed": {
            "id": "isro-watershed",
            "name": "ISRO Bhuvan National Watersheds",
            "wms_url": BHUVAN_VEC1_WMS,
            "proxy_wms_base": build_wms_proxy_base(BHUVAN_VEC1_WMS),
            "layers": "cite:bhuvan_watershed",
            "proxy_tile_url_template": build_wms_overlay_url_template(BHUVAN_VEC1_WMS, "cite:bhuvan_watershed"),
        },
        "slope": {
            "id": "isro-slope",
            "name": "ISRO Bhuvan State Slope Layers",
            "wms_url": BHUVAN_VEC1_WMS,
            "proxy_wms_base": build_wms_proxy_base(BHUVAN_VEC1_WMS),
            "layers": "sdv:*_slope",
            "note": "State-scoped slope WMS pattern on Bhuvan vec1 (sdv:<state_code>_slope).",
        },
        "terrain": {
            "id": "isro-terrain",
            "name": "ISRO Bhuvan CartoDEM Terrain Relief (90m)",
            "wms_url": BHUVAN_RAS2_WMS,
            "proxy_wms_base": build_wms_proxy_base(BHUVAN_RAS2_WMS),
            "layers": "terrainc90",
            "proxy_tile_url_template": build_wms_overlay_url_template(BHUVAN_RAS2_WMS, "terrainc90"),
        },
        "lulc": {
            "id": "isro-lulc",
            "name": "ISRO Bhuvan NRSC LULC 250K (2022–23)",
            "wms_url": BHUVAN_RAS2_WMS,
            "proxy_wms_base": build_wms_proxy_base(BHUVAN_RAS2_WMS),
            "layers": "kharif_lulc250k_2223_gcs",
            "proxy_tile_url_template": build_wms_overlay_url_template(BHUVAN_RAS2_WMS, "kharif_lulc250k_2223_gcs"),
        },
    }


def isro_portals_metadata() -> list[dict]:
    """Reference portal links for MOSDAC, Bhoonidhi, and Bhuvan Landslide Disaster Portal."""
    return [
        {
            "name": "ISRO MOSDAC Satellite Weather & Nowcast Portal",
            "url": MOSDAC_URL,
            "role": "INSAT-3D/3DR cloudburst, heavy rain & atmospheric nowcast portal",
        },
        {
            "name": "ISRO Bhoonidhi Satellite Data Hub",
            "url": BHOONIDHI_URL,
            "role": "Resourcesat, Cartosat & EOS satellite imagery archive portal",
        },
        {
            "name": "ISRO Bhuvan Landslide Disaster Portal",
            "url": BHUVAN_LANDSLIDE_PORTAL,
            "role": "NRSC National Landslide Inventory & SLIM hazard viewer",
        },
    ]


def isro_source_entries() -> list[dict]:
    """Return /api/v1/sources live_default entries for ISRO / NRSC portals and WMS feeds."""
    status = "live" if ISRO_SOURCES_ENABLED else "disabled"
    return [
        {
            "name": "ISRO Bhuvan NRSC Landslide Inventory (SLIM)",
            "url": BHUVAN_LANDSLIDE_PORTAL,
            "wms_url": BHUVAN_VEC2_WMS,
            "role": "State-wise historical & seasonal landslide inventory via Bhuvan WMS GetFeatureInfo & map overlays",
            "key_required": False,
            "enabled": ISRO_SOURCES_ENABLED,
            "status": status,
            "category": "isro",
        },
        {
            "name": "ISRO Bhuvan CartoDEM / Watershed & Slope WMS",
            "url": BHUVAN_VEC1_WMS,
            "layers": ["cite:bhuvan_watershed", "sdv:*_slope", "terrainc90", "kharif_lulc250k_2223_gcs"],
            "role": "National watersheds, slope layers, CartoDEM 90m terrain (terrainc90), and NRSC LULC 250K overlays",
            "key_required": False,
            "enabled": ISRO_SOURCES_ENABLED,
            "status": status,
            "category": "isro",
        },
        {
            "name": "ISRO MOSDAC Satellite Weather & Nowcast",
            "url": MOSDAC_URL,
            "role": "INSAT satellite weather, heavy rainfall & nowcast reference portal",
            "key_required": False,
            "enabled": ISRO_SOURCES_ENABLED,
            "status": status,
            "category": "isro",
        },
        {
            "name": "ISRO Bhoonidhi Satellite Data Hub",
            "url": BHOONIDHI_URL,
            "role": "NRSC Earth-observation satellite scene catalog & Cartosat/Resourcesat hub",
            "key_required": False,
            "enabled": ISRO_SOURCES_ENABLED,
            "status": status,
            "category": "isro",
        },
    ]


async def _query_feature_info(
    client: httpx.AsyncClient | None,
    layer: str,
    bbox: list[float],
) -> dict:
    """Run WMS GetFeatureInfo JSON query for a specific Bhuvan layer string."""
    params = {
        "SERVICE": "WMS",
        "VERSION": "1.1.1",
        "REQUEST": "GetFeatureInfo",
        "LAYERS": layer,
        "QUERY_LAYERS": layer,
        "SRS": "EPSG:4326",
        "BBOX": ",".join(str(v) for v in bbox),
        "WIDTH": "101",
        "HEIGHT": "101",
        "X": "50",
        "Y": "50",
        "FEATURE_COUNT": "20",
        "BUFFER": "45",
        "INFO_FORMAT": "application/json",
    }
    resp = await isro_get(
        client,
        BHUVAN_VEC2_WMS,
        params=params,
        headers={"Accept": "application/json"},
        timeout=ISRO_TIMEOUT,
    )
    body_text = getattr(resp, "text", "") or ""
    if "ServiceExceptionReport" in body_text:
        raise ValueError("Bhuvan WMS ServiceExceptionReport")
    resp.raise_for_status()
    data = resp.json()
    if isinstance(data, dict) and data.get("exceptions"):
        raise ValueError("Bhuvan WMS ServiceExceptionReport")
    return data


async def bhuvan_landslide_context(
    client: httpx.AsyncClient | None,
    lat: float,
    lon: float,
    state: str | None = None,
) -> dict:
    """Query ISRO Bhuvan WMS GetFeatureInfo around (lat, lon) for historical landslide records."""
    layer, resolved_state = resolve_landslide_layer(lat, lon, state=state)
    half = 0.075  # ~0.15 deg bbox centered at query coordinate
    bbox = [round(lon - half, 5), round(lat - half, 5), round(lon + half, 5), round(lat + half, 5)]
    overlay_template = build_wms_overlay_url_template(BHUVAN_VEC2_WMS, layer)
    proxy_base = build_wms_proxy_base(BHUVAN_VEC2_WMS)

    base_meta = {
        "state": resolved_state,
        "layer": layer,
        "wms_base_url": BHUVAN_VEC2_WMS,
        "proxy_wms_base": proxy_base,
        "wms_overlay_url_template": overlay_template,
        "bbox": bbox,
        "source": "ISRO NRSC Bhuvan Landslide Inventory (WMS GetFeatureInfo)",
        "source_url": BHUVAN_LANDSLIDE_PORTAL,
        "retrieved_at": iso(utcnow()),
    }

    try:
        try:
            data = await _query_feature_info(client, layer, bbox)
            active_layer = layer
        except ValueError:
            # If one sub-layer in a comma-separated layer list raises XML ServiceException,
            # try the individual sub-layers (e.g. disaster:nainital_L_Oct_2021_GCS).
            sub_layers = [part.strip() for part in layer.split(",") if part.strip()]
            if len(sub_layers) <= 1:
                raise
            data = None
            active_layer = layer
            for sub in sub_layers:
                try:
                    data = await _query_feature_info(client, sub, bbox)
                    active_layer = sub
                    break
                except ValueError:
                    continue
            if data is None:
                raise
        raw_features = data.get("features") if isinstance(data, dict) else []
        features: list[dict] = []
        for feat in raw_features or []:
            if not isinstance(feat, dict):
                continue
            geom = feat.get("geometry") or {}
            props = feat.get("properties") or {}
            clean_props = {k: v for k, v in props.items() if v is not None and v != ""}
            features.append({
                "id": feat.get("id"),
                "properties": clean_props,
                "geometry_type": geom.get("type"),
                "coordinates": geom.get("coordinates"),
            })
        return {
            **base_meta,
            "layer": active_layer,
            "wms_overlay_url_template": build_wms_overlay_url_template(BHUVAN_VEC2_WMS, active_layer),
            "available": True,
            "feature_count": len(features),
            "features": features,
        }
    except Exception as exc:
        return {
            **base_meta,
            "available": False,
            "feature_count": 0,
            "features": [],
            "error": f"{type(exc).__name__}: {exc}",
        }


async def isro_context(
    lat: float,
    lon: float,
    state: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict:
    """Return full ISRO / NRSC Bhuvan context (historical landslides, overlays, portals) for (lat, lon)."""
    if not ISRO_SOURCES_ENABLED:
        return {
            "enabled": False,
            "landslide_inventory": {
                "available": False,
                "feature_count": 0,
                "features": [],
                "error": "ISRO sources disabled by configuration",
            },
            "layers": isro_layers_metadata(state=state, lat=lat, lon=lon),
            "portals": isro_portals_metadata(),
            "retrieved_at": iso(utcnow()),
        }

    landslide = await bhuvan_landslide_context(client, lat, lon, state=state)
    return {
        "enabled": True,
        "state": landslide.get("state"),
        "landslide_inventory": landslide,
        "layers": isro_layers_metadata(state=landslide.get("state") or state, lat=lat, lon=lon),
        "portals": isro_portals_metadata(),
        "retrieved_at": iso(utcnow()),
        "note": "ISRO NRSC Bhuvan historical landslide inventory & watershed overlays. Contextual evidence only; not blended into screening score.",
    }
