import asyncio
from backend.app.official import parse_rss
from backend.app.geospatial import drainage_one
from backend.app.delivery import cap_xml


def test_official_rss_parser_reads_cap_feed_items():
    xml="""<rss><channel><item><guid>a-1</guid><title>Heavy rain warning</title><description>Stay alert</description><category>Met</category><pubDate>Wed, 26 Nov 2026 12:00:00 GMT</pubDate><link>https://example.test/a</link></item></channel></rss>"""
    rows=parse_rss(xml,"IMD CAP","https://example.test/feed","India")
    assert rows[0]["source"]=="IMD CAP" and rows[0]["title"]=="Heavy rain warning" and rows[0]["official"]


def test_cap_delivery_payload_uses_valid_test_severity():
    xml=cap_xml({"id":"review-1","name":"Shimla","state":"Himachal Pradesh","status":"Warning","risk_score":61,"updated_at":"2026-11-27T00:00:00Z"})
    root=__import__("xml.etree.ElementTree",fromlist=["ElementTree"]).fromstring(xml)
    ns="{urn:oasis:names:tc:emergency:cap:1.2}"
    assert root.findtext(ns+"status")=="Test"
    assert root.findtext(".//"+ns+"severity")=="Moderate"


def test_delivery_adapters_build_email_sms_push_and_cap_without_network(monkeypatch):
    import backend.app.delivery as delivery
    calls=[]; emails=[]
    class Posted:
        def raise_for_status(self): pass
    class Client:
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
        async def post(self,url,**kwargs): calls.append((url,kwargs)); return Posted()
    alert={"id":"review-2","name":"Shimla","state":"Himachal Pradesh","status":"Warning","risk_score":61,"updated_at":"2026-11-27T00:00:00Z"}
    monkeypatch.setattr(delivery,"ALERT_DELIVERY_ENABLED",True)
    monkeypatch.setattr(delivery,"SMTP_HOST","smtp.example.test"); monkeypatch.setattr(delivery,"ALERT_EMAIL_FROM","from@example.test"); monkeypatch.setattr(delivery,"ALERT_EMAIL_TO","to@example.test")
    monkeypatch.setattr(delivery,"SMS_WEBHOOK_URL","https://sms.example.test/send"); monkeypatch.setattr(delivery,"PUSH_WEBHOOK_URL","https://push.example.test/send")
    monkeypatch.setattr(delivery,"AUTHORIZED_CAP_ENDPOINT","https://cap.example.test/receive"); monkeypatch.setattr(delivery,"CAP_DISPATCH_AUTHORIZED",True)
    monkeypatch.setattr(delivery,"_email",lambda subject,body: emails.append((subject,body)))
    monkeypatch.setattr(delivery.httpx,"AsyncClient",lambda **kwargs: Client())
    monkeypatch.setattr(delivery.store,"record_delivery",lambda alert_id,channel,status,detail:{"channel":channel,"status":status})
    rows=asyncio.run(delivery.dispatch(alert,["email","sms","push","cap"],"Please review"))
    assert [r["channel"] for r in rows]==["email","sms","push","cap"] and all(r["status"]=="sent" for r in rows)
    assert emails and {url for url,_ in calls}=={"https://sms.example.test/send","https://push.example.test/send","https://cap.example.test/receive"}
    cap=next(kwargs for url,kwargs in calls if url.endswith("/receive"))
    assert cap["headers"]["Content-Type"]=="application/cap+xml" and "<status>Test</status>" in cap["content"]


class Response:
    def raise_for_status(self): pass
    def json(self): return {"features":[{"geometry":{"paths":[[[77.0,31.0],[77.05,31.05]]]},"attributes":{"ARCID":1}}]}
class Client:
    async def get(self,*args,**kwargs): return Response()


def test_hydrosheds_drainage_adapter_returns_density():
    row=asyncio.run(drainage_one(Client(),31.02,77.02,radius_km=5))
    assert row["drainage_density"]>0 and row["river_length_km"]>0 and "HydroSHEDS" in row["source"]


def test_sensor_registration_and_ingestion_api():
    from fastapi.testclient import TestClient
    from backend.app.main import app
    with TestClient(app) as c:
        sensor={"sensor_id":"test-rain-1","name":"Test rain gauge","sensor_type":"rain_gauge","zone_id":"shimla"}
        assert c.post("/api/v1/sensors",json=sensor).status_code==200
        reading={"collected_at":"2026-11-27T00:00:00Z","measurements":[{"metric":"rainfall_24h","value":12.5,"unit":"mm"}]}
        assert c.post("/api/v1/sensors/test-rain-1/readings",json=reading).status_code==200
        rows=c.get("/api/v1/sensors/test-rain-1/readings").json()["readings"]
        assert len(rows)==1 and rows[0]["value"]==12.5
