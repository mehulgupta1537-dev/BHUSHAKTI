"""Opt-in delivery adapters. Nothing is sent unless ALERT_DELIVERY_ENABLED=true."""
import asyncio, smtplib
from email.message import EmailMessage
from xml.etree import ElementTree as ET
import httpx
from . import store
from .config import (ALERT_DELIVERY_ENABLED, ALERT_EMAIL_FROM, ALERT_EMAIL_TO, SMTP_HOST, SMTP_PORT, SMTP_USERNAME,
                     SMTP_PASSWORD, SMS_WEBHOOK_URL, PUSH_WEBHOOK_URL, AUTHORIZED_CAP_ENDPOINT, CAP_DISPATCH_TOKEN,
                     CAP_DISPATCH_AUTHORIZED, CAP_MESSAGE_STATUS, CAP_SENDER)

def delivery_status():
    return {"enabled":ALERT_DELIVERY_ENABLED,"channels":{"email":bool(SMTP_HOST and ALERT_EMAIL_FROM and ALERT_EMAIL_TO),
            "sms":bool(SMS_WEBHOOK_URL),"push":bool(PUSH_WEBHOOK_URL),"cap":bool(AUTHORIZED_CAP_ENDPOINT and CAP_DISPATCH_AUTHORIZED)},
            "cap_message_status":CAP_MESSAGE_STATUS,
            "note":"Delivery is disabled until ALERT_DELIVERY_ENABLED=true. CAP delivery requires an authorized recipient endpoint; BHUSHAKTI cannot publish to NDMA/SDMA on its own."}

def cap_xml(alert, note=""):
    cap_severity={"Critical":"Severe","Warning":"Moderate","Watch":"Minor","Low":"Minor"}.get(alert["status"],"Unknown")
    root=ET.Element("alert",{"xmlns":"urn:oasis:names:tc:emergency:cap:1.2"})
    for tag,value in {"identifier":f"bhushakti-{alert['id']}-{alert.get('updated_at','')}","sender":CAP_SENDER,
                      "sent":alert.get("updated_at","").replace("+00:00","Z"),"status":CAP_MESSAGE_STATUS,"msgType":"Alert","scope":"Private"}.items(): ET.SubElement(root,tag).text=str(value)
    info=ET.SubElement(root,"info"); ET.SubElement(info,"category").text="Geo"; ET.SubElement(info,"event").text="Landslide screening review"
    ET.SubElement(info,"urgency").text="Expected"; ET.SubElement(info,"severity").text=cap_severity; ET.SubElement(info,"certainty").text="Unknown"
    ET.SubElement(info,"headline").text=f"{alert['status']} screening score for {alert['name']}"
    ET.SubElement(info,"description").text=f"Score {alert['risk_score']}. {alert.get('note','')} {note}".strip()
    area=ET.SubElement(info,"area"); ET.SubElement(area,"areaDesc").text=f"{alert['name']}, {alert['state']}"
    return ET.tostring(root,encoding="unicode",xml_declaration=True)

def _email(subject,body):
    message=EmailMessage(); message["Subject"]=subject; message["From"]=ALERT_EMAIL_FROM; message["To"]=ALERT_EMAIL_TO; message.set_content(body)
    with smtplib.SMTP(SMTP_HOST,SMTP_PORT,timeout=20) as smtp:
        smtp.starttls()
        if SMTP_USERNAME: smtp.login(SMTP_USERNAME,SMTP_PASSWORD)
        smtp.send_message(message)

async def dispatch(alert, channels, note=""):
    if not ALERT_DELIVERY_ENABLED: raise RuntimeError("Outbound delivery is disabled. Set ALERT_DELIVERY_ENABLED=true after configuring and authorizing delivery channels.")
    text=f"BHUSHAKTI {alert['status']} screening: {alert['name']} ({alert['state']}); score {alert['risk_score']}. {note}".strip()
    results=[]
    async with httpx.AsyncClient(timeout=20,follow_redirects=False) as client:
        for channel in dict.fromkeys(channels):
            try:
                if channel=="email":
                    if not (SMTP_HOST and ALERT_EMAIL_FROM and ALERT_EMAIL_TO): raise RuntimeError("Email settings are incomplete")
                    await asyncio.to_thread(_email,"BHUSHAKTI screening review",text)
                elif channel=="sms":
                    if not SMS_WEBHOOK_URL: raise RuntimeError("SMS_WEBHOOK_URL is not configured")
                    response=await client.post(SMS_WEBHOOK_URL,json={"text":text,"alert":alert}); response.raise_for_status()
                elif channel=="push":
                    if not PUSH_WEBHOOK_URL: raise RuntimeError("PUSH_WEBHOOK_URL is not configured")
                    response=await client.post(PUSH_WEBHOOK_URL,json={"title":"BHUSHAKTI screening review","body":text,"alert":alert}); response.raise_for_status()
                elif channel=="cap":
                    if not (AUTHORIZED_CAP_ENDPOINT and CAP_DISPATCH_AUTHORIZED): raise RuntimeError("Authorized CAP endpoint is not configured")
                    headers={"Content-Type":"application/cap+xml"}
                    if CAP_DISPATCH_TOKEN: headers["Authorization"]=f"Bearer {CAP_DISPATCH_TOKEN}"
                    response=await client.post(AUTHORIZED_CAP_ENDPOINT,content=cap_xml(alert,note),headers=headers); response.raise_for_status()
                else: raise RuntimeError("Unknown delivery channel")
                results.append(store.record_delivery(alert["id"],channel,"sent","Accepted by configured endpoint"))
            except Exception as e: results.append(store.record_delivery(alert["id"],channel,"failed",str(e)))
    return results
