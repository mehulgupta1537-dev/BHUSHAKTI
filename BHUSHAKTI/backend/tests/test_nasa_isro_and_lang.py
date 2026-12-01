"""Mocked unit and integration tests for NASA public adapters, ISRO Bhuvan context,
official alert language detection/filtering, WMS proxy allowlist, and terrain mesh grid."""
import asyncio
import ssl
import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import isro, main as app_main, nasa, providers, service
from backend.app.main import app
from backend.app.official import detect_language


class _MockResponse:
    def __init__(self, json_data=None, content=b"", status_code=200, headers=None, text=None):
        self._json = json_data
        self.content = content
        self.status_code = status_code
        self.headers = headers or {"content-type": "application/json"}
        self.text = text if text is not None else (content.decode("utf-8", errors="ignore") if content else "")

    def raise_for_status(self):
        if self.status_code >= 400:
            req = httpx.Request("GET", "https://example.test")
            raise httpx.HTTPStatusError(f"HTTP {self.status_code}", request=req, response=self)

    def json(self):
        return self._json


def test_nasa_power_filters_negative_fills_and_computes_metrics():
    class FakeClient:
        async def get(self, url, params=None, headers=None, timeout=None):
            assert params["parameters"] == "PRECTOTCORR,GWETTOP,GWETROOT"
            assert params["community"] == "AG"
            return _MockResponse({
                "properties": {
                    "parameter": {
                        "PRECTOTCORR": {
                            "20261120": 2.0,
                            "20261121": 4.0,
                            "20261122": 6.0,
                            "20261123": 1.5,
                            "20261124": 0.5,
                            "20261125": 3.0,
                            "20261126": 5.0,
                            "20261127": 8.0,
                            "20261128": -999.0,
                            "20261129": -999.0,
                        },
                        "GWETTOP": {"20261127": 0.72, "20261128": -999.0},
                        "GWETROOT": {"20261127": 0.64, "20261128": -999.0},
                    }
                }
            })

    res = asyncio.run(nasa.fetch_power_hydrology(FakeClient(), 27.33, 88.61))
    assert res["available"] is True
    assert res["latest_date"] == "2026-11-27"
    assert res["precip_latest_mm_day"] == 8.0
    # Last 7 valid days: 4.0 + 6.0 + 1.5 + 0.5 + 3.0 + 5.0 + 8.0 = 28.0
    assert res["precip_7d_mm"] == 28.0
    assert res["surface_wetness_pct"] == 72.0
    assert res["root_wetness_pct"] == 64.0
    assert res["valid_days"] == 8


def test_nasa_power_all_fill_values_returns_unavailable():
    class AllFillClient:
        async def get(self, url, params=None, headers=None, timeout=None):
            return _MockResponse({
                "properties": {
                    "parameter": {
                        "PRECTOTCORR": {"20261128": -999.0, "20261129": -999.0},
                        "GWETTOP": {"20261128": -999.0},
                        "GWETROOT": {"20261128": -999.0},
                    }
                }
            })

    res = asyncio.run(nasa.fetch_power_hydrology(AllFillClient(), 27.33, 88.61))
    assert res["available"] is False
    assert res["precip_latest_mm_day"] is None


def test_nasa_eonet_filters_india_and_1200km_radius():
    class EonetClient:
        async def get(self, url, params=None, headers=None, timeout=None):
            return _MockResponse({
                "events": [
                    {
                        "id": "EONET_1",
                        "title": "Sikkim Floods",
                        "categories": [{"id": "floods", "title": "Floods"}],
                        "geometry": [{"date": "2026-11-27T00:00:00Z", "type": "Point", "coordinates": [88.5, 27.5]}],
                        "sources": [{"url": "https://eonet.example/1"}],
                    },
                    {
                        "id": "EONET_2",
                        "title": "Myanmar Severe Storm",
                        "categories": [{"id": "severeStorms", "title": "Severe Storms"}],
                        # Outside India lon > 98, but ~1045 km from (27.33, 88.61)
                        "geometry": [{"date": "2026-11-26T00:00:00Z", "type": "Point", "coordinates": [99.0, 26.0]}],
                    },
                    {
                        "id": "EONET_3",
                        "title": "Andes Wildfire",
                        "categories": [{"id": "wildfires", "title": "Wildfires"}],
                        "geometry": [{"date": "2026-11-26T00:00:00Z", "type": "Point", "coordinates": [-70.5, -33.4]}],
                    },
                ]
            })

    res = asyncio.run(nasa.fetch_eonet_events(EonetClient(), 27.33, 88.61))
    assert res["available"] is True
    assert res["nearby_count"] == 2
    assert res["total_open_scanned"] == 3
    ids = [ev["id"] for ev in res["events"]]
    assert ids == ["EONET_1", "EONET_2"]
    assert res["events"][0]["in_india_region"] is True
    assert res["events"][1]["in_india_region"] is False and res["events"][1]["distance_km"] <= 1200


def test_nasa_context_endpoint_and_error_capture(monkeypatch):
    class MixedClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url, params=None, headers=None, timeout=None):
            if "power.larc.nasa.gov" in url:
                raise httpx.ConnectTimeout("simulated timeout")
            if "eonet.gsfc.nasa.gov" in url:
                return _MockResponse({"events": []})
            raise AssertionError(f"Unexpected URL {url}")

    monkeypatch.setattr(nasa.httpx, "AsyncClient", lambda **kwargs: MixedClient())
    monkeypatch.setattr(nasa, "NASA_PUBLIC_ENABLED", True)

    with TestClient(app) as c:
        resp = c.get("/api/v1/nasa/context?lat=27.33&lon=88.61")
        assert resp.status_code == 200
        body = resp.json()
        assert body["enabled"] is True
        assert body["power"]["available"] is False
        assert "ConnectTimeout" in body["power"]["error"]
        assert body["eonet"]["available"] is True
        assert body["gibs"]["layer"] == "IMERG_Precipitation_Rate"
        assert "GoogleMapsCompatible_Level6/{z}/{y}/{x}.png" in body["gibs"]["tile_url_template"]


def test_isro_bhuvan_layer_mapping_and_getfeatureinfo(monkeypatch):
    assert isro.resolve_landslide_layer(27.33, 88.61, state="Sikkim")[0] == "disaster:SK_LS_180911,disaster:AR_SLIM_2014_GCS"
    assert isro.resolve_landslide_layer(11.56, 76.13, state="Kerala")[0] == "disaster:kl_landslides_new,disaster:KERALA_MERGE_gcs"
    assert isro.resolve_landslide_layer(31.10, 77.17, state="Himachal Pradesh")[0] == "disaster:HP_SLIM_2014_GCS"
    assert isro.resolve_landslide_layer(30.55, 79.56, state="Uttarakhand")[0] == "lhz_invent_kedarnath,disaster:nainital_L_Oct_2021_GCS"
    assert isro.resolve_landslide_layer(17.92, 73.66, state="Maharashtra")[0] == "disaster:Taliye_final_merge_2_CGS"
    assert isro.resolve_landslide_layer(12.42, 75.74, state="Karnataka")[0] == "disaster:Karnatka_gcs"
    assert isro.resolve_landslide_layer(27.04, 88.26, state="West Bengal")[0] == "disaster:AR_SLIM_2014_GCS"
    # Coordinate-based state inference when state=None
    assert isro.resolve_landslide_layer(11.56, 76.13) == ("disaster:kl_landslides_new,disaster:KERALA_MERGE_gcs", "Kerala")

    captured = {}

    class BhuvanClient:
        async def get(self, url, params=None, headers=None, timeout=None):
            captured["url"] = url
            captured["params"] = params
            return _MockResponse({
                "type": "FeatureCollection",
                "features": [
                    {
                        "id": "kl_landslides_new.42",
                        "geometry": {"type": "Point", "coordinates": [76.13, 11.56]},
                        "properties": {"district": "Wayanad", "year": 2024, "type": "Debris flow"},
                    }
                ],
            })

    ctx = asyncio.run(isro.bhuvan_landslide_context(BhuvanClient(), 11.56, 76.13))
    assert captured["url"] == isro.BHUVAN_VEC2_WMS
    assert captured["params"]["REQUEST"] == "GetFeatureInfo"
    assert captured["params"]["INFO_FORMAT"] == "application/json"
    assert captured["params"]["LAYERS"] == "disaster:kl_landslides_new,disaster:KERALA_MERGE_gcs"
    assert ctx["available"] is True
    assert ctx["feature_count"] == 1
    assert ctx["features"][0]["properties"]["district"] == "Wayanad"
    assert "/api/v1/tiles/wms-proxy?url=" in ctx["wms_overlay_url_template"]

    # Endpoint integration test
    async def fake_isro_get(client, url, params=None, headers=None, timeout=None, follow_redirects=True):
        return _MockResponse({"features": [{"id": "sk.1", "geometry": {"type": "Point", "coordinates": [88.61, 27.33]}, "properties": {"location": "Gangtok"}}]})

    monkeypatch.setattr(isro, "isro_get", fake_isro_get)
    with TestClient(app) as c:
        resp = c.get("/api/v1/isro/context?lat=27.33&lon=88.61&state=Sikkim")
        assert resp.status_code == 200
        j = resp.json()
        assert j["enabled"] is True
        assert j["landslide_inventory"]["layer"] == "disaster:SK_LS_180911,disaster:AR_SLIM_2014_GCS"
        assert j["landslide_inventory"]["feature_count"] == 1
        assert "watershed" in j["layers"]
        assert len(j["portals"]) == 3


def test_isro_bhuvan_forward_fallback_on_service_exception():
    queried = []

    class FallbackClient:
        async def get(self, url, params=None, headers=None, timeout=None):
            lyr = params["LAYERS"]
            queried.append(lyr)
            if "SK_LS_180911" in lyr:
                xml = '<?xml version="1.0"?><ServiceExceptionReport version="1.1.1"><ServiceException>java.lang.NullPointerException</ServiceException></ServiceExceptionReport>'
                return _MockResponse(text=xml, headers={"content-type": "application/vnd.ogc.se_xml"})
            return _MockResponse({"type": "FeatureCollection", "features": []})

    ctx = asyncio.run(isro.bhuvan_landslide_context(FallbackClient(), 27.3389, 88.6065, state="Sikkim"))
    assert queried == [
        "disaster:SK_LS_180911,disaster:AR_SLIM_2014_GCS",
        "disaster:SK_LS_180911",
        "disaster:AR_SLIM_2014_GCS",
    ]
    assert ctx["available"] is True
    assert ctx["layer"] == "disaster:AR_SLIM_2014_GCS"
    assert "AR_SLIM_2014_GCS" in ctx["wms_overlay_url_template"]


def test_isro_ssl_fallback_retries_with_verify_false(monkeypatch):
    verify_flags = []

    class SSLClient:
        def __init__(self, verify=True, **kwargs):
            self.verify = verify

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url, params=None, headers=None, timeout=None):
            verify_flags.append(self.verify)
            if self.verify:
                raise httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed") from ssl.SSLCertVerificationError("self signed")
            return _MockResponse({"features": []})

    monkeypatch.setattr(isro.httpx, "AsyncClient", lambda **kwargs: SSLClient(**kwargs))
    resp = asyncio.run(isro.isro_get(None, isro.BHUVAN_VEC2_WMS))
    assert resp.status_code == 200
    assert verify_flags == [True, False]


def test_sources_endpoint_includes_live_nasa_and_isro():
    with TestClient(app) as c:
        resp = c.get("/api/v1/sources")
        assert resp.status_code == 200
        data = resp.json()
        names = {item["name"]: item for item in data["live_default"]}
        assert names["NASA POWER Hydrology & Soil Wetness"]["enabled"] is True
        assert names["NASA EONET v3 Natural Events"]["enabled"] is True
        assert names["NASA GIBS WMTS Satellite Imagery"]["enabled"] is True
        assert names["ISRO Bhuvan NRSC Landslide Inventory (SLIM)"]["enabled"] is True
        assert names["ISRO Bhuvan CartoDEM / Watershed & Slope WMS"]["enabled"] is True
        assert names["ISRO MOSDAC Satellite Weather & Nowcast"]["enabled"] is True
        assert names["ISRO Bhoonidhi Satellite Data Hub"]["enabled"] is True
        assert "landslide_inventory" in data["isro_layers"]
        assert "watershed" in data["isro_layers"]
        assert "imerg_precipitation" in data["nasa_layers"]
        assert len(data["optional"]) == 2


def test_official_language_detection_backfill_and_filtering(monkeypatch):
    samples = {
        "English": "Light to moderate rain with thunderstorm likely in Sikkim.",
        "Hindi": "[2026/11/02] अगले 3 घंटों में जनपद चमोली में कहीं-कहीं बारिश और बिजली चमकने की संभावना है।",
        "Marathi": "पुढील ३ तासांत कोल्हापूर जिल्ह्यात हलक्या पावसाच्या सरींसह मेघगर्जना आणि विजांच्या कडकडाटाची शक्यता आहे.",
        "Malayalam": "അടുത്ത 3 മണിക്കൂറിൽ എറണാകുളം ജില്ലയിൽ ഒറ്റപ്പെട്ടയിടങ്ങളിൽ ഇടിമിന്നലോട് കൂടിയ മഴ.",
        "Tamil": "அடுத்த 3 மணி நேரத்தில் நீலகிரி மாவட்டத்தில் லேசான மழை பெய்ய வாய்ப்புள்ளது.",
        "Telugu": "మీ ప్రాంతంలో పిడుగులు పడే అవకాశం ఉంది.",
        "Kannada": "ಮುಂದಿನ 3 ಗಂಟೆಗಳಲ್ಲಿ ಕೊಡಗು ಜಿಲ್ಲೆಯಲ್ಲಿ ಮಳೆ ಸಾಧ್ಯತೆ.",
        "Bengali": "আগামী ২-৩ ঘণ্টার মধ্যে দার্জিলিং জেলায় হালকা থেকে মাঝারি বৃষ্টিপাত হতে পারে।",
        "Assamese": "অহা ৩ ঘণ্টাত কামৰূপ জিলাত ধুমুহা আৰু বৰষুণৰ সম্ভাৱনা আছে।",
        "Gujarati": "આગામી ૩ કલાકમાં હળવો વરસાદ થવાની શક્યતા છે.",
        "Odia": "ଆଗାମୀ ୩ ଘଣ୍ଟା ମଧ୍ୟରେ ହାଲୁକା ବର୍ଷା ହେବାର ସମ୍ଭାବନା ଅଛି।",
        "Punjabi": "ਅਗਲੇ 3 ਘੰਟਿਆਂ ਵਿੱਚ ਹਲਕੀ ਬਾਰਿਸ਼ ਹੋਣ ਦੀ ਸੰਭਾਵਨਾ ਹੈ।",
    }
    for expected, text in samples.items():
        assert detect_language(text) == expected

    # Simulate legacy cached items missing language / language_code fields
    legacy_items = [
        {"id": "1", "source": "IMD CAP", "title": samples["English"], "summary": "", "area": "India", "official": True},
        {"id": "2", "source": "NDMA", "title": samples["Marathi"], "summary": "", "area": "Maharashtra", "official": True},
        {"id": "3", "source": "NDMA", "title": samples["Hindi"], "summary": "", "area": "Uttarakhand", "official": True},
        {"id": "4", "source": "NDMA", "title": samples["Assamese"], "summary": "", "area": "Assam", "official": True},
    ]
    monkeypatch.setattr(service.live, "official", {
        "updated_at": "2026-11-29T12:00:00+00:00",
        "items": legacy_items,
        "errors": [],
        "sources": [],
    })
    monkeypatch.setattr(app_main, "OFFICIAL_FEEDS_ENABLED", True)

    with TestClient(app) as c:
        all_resp = c.get("/api/v1/official-alerts")
        assert all_resp.status_code == 200
        body = all_resp.json()
        assert body["total_items"] == 4
        assert len(body["items"]) == 4
        assert all("language" in it and "language_code" in it for it in body["items"])
        langs = {row["language"]: row for row in body["available_languages"]}
        assert langs["English"]["code"] == "en" and langs["English"]["count"] == 1
        assert langs["Marathi"]["code"] == "mr" and langs["Marathi"]["count"] == 1
        assert langs["Hindi"]["code"] == "hi" and langs["Hindi"]["count"] == 1
        assert langs["Assamese"]["code"] == "as" and langs["Assamese"]["count"] == 1

        en_resp = c.get("/api/v1/official-alerts?lang=English")
        assert en_resp.status_code == 200
        assert len(en_resp.json()["items"]) == 1
        assert en_resp.json()["items"][0]["language"] == "English"
        assert len(en_resp.json()["available_languages"]) == 4

        mr_resp = c.get("/api/v1/official-alerts?lang=mr")
        assert mr_resp.status_code == 200
        assert len(mr_resp.json()["items"]) == 1
        assert mr_resp.json()["items"][0]["language"] == "Marathi"


def test_wms_proxy_allowlist_and_forwarding(monkeypatch):
    seen = {}

    async def fake_proxy_get(client, url, params=None, headers=None, timeout=None, follow_redirects=False):
        seen["url"] = url
        seen["follow_redirects"] = follow_redirects
        return _MockResponse(content=b"\x89PNG\r\n\x1a\n", status_code=200, headers={"content-type": "image/png"})

    monkeypatch.setattr(app_main, "isro_get", fake_proxy_get)

    with TestClient(app) as c:
        # Allowed ISRO host with extra Leaflet WMS query params merged cleanly
        ok = c.get(
            "/api/v1/tiles/wms-proxy",
            params={
                "url": "https://bhuvan-vec2.nrsc.gov.in/bhuvan/wms",
                "service": "WMS",
                "request": "GetMap",
                "layers": "disaster:SK_LS_180911",
            },
        )
        assert ok.status_code == 200
        assert ok.content.startswith(b"\x89PNG")
        assert seen["follow_redirects"] is False
        assert "bhuvan-vec2.nrsc.gov.in/bhuvan/wms" in seen["url"]
        assert "layers=disaster%3ASK_LS_180911" in seen["url"]

        # Allowed NASA GIBS host
        ok_gibs = c.get(
            "/api/v1/tiles/wms-proxy",
            params={"url": "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/IMERG_Precipitation_Rate/default/2026-11-28/GoogleMapsCompatible_Level6/3/5/4.png"},
        )
        assert ok_gibs.status_code == 200

        # Non-allowlisted hosts & SSRF tricks must be blocked
        for bad_url, expected in [
            ("https://evil.example.com/wms", 403),
            ("https://169.254.169.254/latest/meta-data/", 403),
            ("https://bhuvan-vec2.nrsc.gov.in.evil.com/wms", 403),
            ("https://bhuvan-vec2.nrsc.gov.in@evil.com/wms", 403),
            ("https://bhuvan-vec2.nrsc.gov.in:8443/wms", 403),
            ("http://bhuvan-vec2.nrsc.gov.in/bhuvan/wms", 400),
            ("file:///etc/passwd", 400),
        ]:
            r = c.get("/api/v1/tiles/wms-proxy", params={"url": bad_url})
            assert r.status_code == expected, f"Expected {expected} for {bad_url}, got {r.status_code}"

    # Redirect blocking check
    async def redirect_get(client, url, params=None, headers=None, timeout=None, follow_redirects=False):
        return _MockResponse(content=b"", status_code=302, headers={"location": "http://127.0.0.1/"})

    monkeypatch.setattr(app_main, "isro_get", redirect_get)
    with TestClient(app) as c:
        r = c.get("/api/v1/tiles/wms-proxy", params={"url": "https://bhuvan-vec1.nrsc.gov.in/bhuvan/gwc/service/wms"})
        assert r.status_code == 502


def test_terrain_mesh_optional_grid_param(monkeypatch):
    calls = []

    async def fake_get_json(client, url, params=None, headers=None):
        pts = params["locations"].split("|")
        calls.append(len(pts))
        return {"status": "OK", "results": [{"elevation": 1200.0 + i} for i in range(len(pts))]}

    monkeypatch.setattr(providers, "get_json", fake_get_json)
    monkeypatch.setattr(providers, "TERRAIN_BATCH_SLEEP", 0)
    monkeypatch.setattr(app_main, "LIVE_DATA_ENABLED", True)
    monkeypatch.setattr(service.live, "mesh_cache", {})

    with TestClient(app) as c:
        r12 = c.get("/api/v1/terrain-mesh?lat=27.33&lon=88.61&grid=12")
        assert r12.status_code == 200
        body = r12.json()
        assert body["grid"] == 12
        assert len(body["elevations"]) == 12 and len(body["elevations"][0]) == 12
        assert calls == [90, 54]

        assert c.get("/api/v1/terrain-mesh?lat=27.33&lon=88.61&grid=20").status_code == 422


def test_assess_location_includes_nasa_and_isro(monkeypatch):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc) + timedelta(hours=5.5)
    t = [(now - timedelta(hours=191 - i)).replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat() for i in range(192)]

    async def fake_get_json(client, url, params=None, headers=None):
        if "open-meteo" in url:
            return {"utc_offset_seconds": 19800, "elevation": 1100, "hourly": {"time": t, "precipitation": [1.0] * 192, "soil_moisture_0_to_7cm": [0.3] * 192}}
        if "opentopodata" in url:
            return {"status": "OK", "results": [{"elevation": 1100 + i * 5} for i in range(5)]}
        return {"features": []}

    async def fake_nasa(lat, lon, client=None):
        return {"enabled": True, "power": {"available": True, "precip_latest_mm_day": 4.2}, "eonet": {"available": True, "events": [], "nearby_count": 0}, "gibs": nasa.gibs_imerg_metadata(), "observations": []}

    async def fake_isro(lat, lon, state=None, client=None):
        return {"enabled": True, "state": "Kerala", "landslide_inventory": {"available": True, "layer": "disaster:kl_landslides_new,disaster:KERALA_MERGE_gcs", "feature_count": 2, "features": []}, "layers": isro.isro_layers_metadata(lat=lat, lon=lon), "portals": isro.isro_portals_metadata()}

    async def fake_veg(client, lat, lon):
        return {"vegetation_cover": 75}

    async def fake_drain(client, lat, lon):
        return {"drainage_density": 2.4}

    monkeypatch.setattr(providers, "get_json", fake_get_json)
    monkeypatch.setattr(service, "nasa_observations", fake_nasa)
    monkeypatch.setattr(service, "isro_context", fake_isro)
    monkeypatch.setattr(service, "vegetation_one", fake_veg)
    monkeypatch.setattr(service, "drainage_one", fake_drain)

    res = asyncio.run(service.LiveService().assess_location(11.56, 76.13, "Wayanad check"))
    assert res["nasa"]["power"]["precip_latest_mm_day"] == 4.2
    assert res["isro"]["state"] == "Kerala"
    assert res["isro"]["landslide_inventory"]["feature_count"] == 2
