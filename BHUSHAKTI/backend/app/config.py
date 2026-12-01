import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
ARTIFACTS = Path(os.getenv("BHUSHAKTI_ARTIFACTS", ROOT / "backend" / "artifacts"))
ARTIFACTS.mkdir(parents=True, exist_ok=True)
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))
REFRESH_SECONDS = max(300, int(os.getenv("REFRESH_SECONDS", "900")))
CACHE_TTL_SECONDS = max(60, int(os.getenv("CACHE_TTL_SECONDS", "1800")))
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT_SECONDS", "25"))
LIVE_DATA_ENABLED = os.getenv("LIVE_DATA_ENABLED", "true").lower() not in {"0", "false", "no"}
NASA_PUBLIC_ENABLED = os.getenv("NASA_PUBLIC_ENABLED", "true").lower() not in {"0", "false", "no"}
NASA_GPM_ENABLED = os.getenv("NASA_GPM_ENABLED", "false").lower() in {"1", "true", "yes"}
NASA_SMAP_ENABLED = os.getenv("NASA_SMAP_ENABLED", "false").lower() in {"1", "true", "yes"}
ISRO_SOURCES_ENABLED = os.getenv("ISRO_SOURCES_ENABLED", "true").lower() not in {"0", "false", "no"}
OFFICIAL_FEEDS_ENABLED = os.getenv("OFFICIAL_FEEDS_ENABLED", "true").lower() not in {"0", "false", "no"}
GEOSPATIAL_LAYERS_ENABLED = os.getenv("GEOSPATIAL_LAYERS_ENABLED", "true").lower() not in {"0", "false", "no"}
WMS_PROXY_ALLOWED_HOSTS = frozenset({
    "bhuvan-vec1.nrsc.gov.in",
    "bhuvan-vec2.nrsc.gov.in",
    "bhuvan-ras2.nrsc.gov.in",
    "gibs.earthdata.nasa.gov",
})
SENSOR_STALE_SECONDS = max(60, int(os.getenv("SENSOR_STALE_SECONDS", "900")))
SENSOR_INGEST_TOKEN = os.getenv("SENSOR_INGEST_TOKEN", "")
ALERT_DELIVERY_ENABLED = os.getenv("ALERT_DELIVERY_ENABLED", "false").lower() in {"1", "true", "yes"}
ALERT_EMAIL_FROM = os.getenv("ALERT_EMAIL_FROM", "")
ALERT_EMAIL_TO = os.getenv("ALERT_EMAIL_TO", "")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMS_WEBHOOK_URL = os.getenv("SMS_WEBHOOK_URL", "")
PUSH_WEBHOOK_URL = os.getenv("PUSH_WEBHOOK_URL", "")
NDMA_SDMA_CAP_ENDPOINT = os.getenv("NDMA_SDMA_CAP_ENDPOINT", os.getenv("AUTHORIZED_CAP_ENDPOINT", ""))
# Backwards-compatible alias for earlier local deployments.
AUTHORIZED_CAP_ENDPOINT = NDMA_SDMA_CAP_ENDPOINT
CAP_DISPATCH_TOKEN = os.getenv("CAP_DISPATCH_TOKEN", "")
CAP_DISPATCH_AUTHORIZED = os.getenv("CAP_DISPATCH_AUTHORIZED", "false").lower() in {"1", "true", "yes"}
CAP_SENDER = os.getenv("CAP_SENDER", "https://bhushakti.local/")
CAP_MESSAGE_STATUS = os.getenv("CAP_MESSAGE_STATUS", "Test").title()
if CAP_MESSAGE_STATUS not in {"Test", "Actual"}:
    CAP_MESSAGE_STATUS = "Test"
USER_AGENT = "BHUSHAKTI/2.0 academic landslide-screening prototype (local research use)"
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
DISCLAIMER = (
    "Research/academic screening only. Not a certified landslide early-warning system. "
    "A low score does NOT mean terrain is safe. Scores are not calibrated probabilities. "
    "Follow NDMA, State Disaster Management Authorities, IMD, GSI and local officials."
)
