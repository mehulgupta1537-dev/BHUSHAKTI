import sqlite3
from datetime import datetime, timezone
from contextlib import contextmanager
from .config import ARTIFACTS
DB=ARTIFACTS/"bhushakti.sqlite3"
@contextmanager
def conn():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
    try: yield c; c.commit()
    finally: c.close()
def init():
    with conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY AUTOINCREMENT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,zone TEXT NOT NULL,severity TEXT NOT NULL,note TEXT NOT NULL,reporter TEXT NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS acknowledgements(zone_id TEXT PRIMARY KEY,updated_at TEXT DEFAULT CURRENT_TIMESTAMP,note TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS sensors(sensor_id TEXT PRIMARY KEY,name TEXT NOT NULL,sensor_type TEXT NOT NULL,zone_id TEXT,lat REAL,lon REAL,enabled INTEGER NOT NULL DEFAULT 1,created_at TEXT DEFAULT CURRENT_TIMESTAMP,updated_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        c.execute("CREATE TABLE IF NOT EXISTS sensor_readings(id INTEGER PRIMARY KEY AUTOINCREMENT,sensor_id TEXT NOT NULL,collected_at TEXT NOT NULL,received_at TEXT DEFAULT CURRENT_TIMESTAMP,metric TEXT NOT NULL,value REAL NOT NULL,unit TEXT NOT NULL,FOREIGN KEY(sensor_id) REFERENCES sensors(sensor_id))")
        c.execute("CREATE INDEX IF NOT EXISTS sensor_readings_sensor_metric_time ON sensor_readings(sensor_id,metric,collected_at DESC)")
        c.execute("CREATE TABLE IF NOT EXISTS alert_deliveries(id INTEGER PRIMARY KEY AUTOINCREMENT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,zone_id TEXT NOT NULL,channel TEXT NOT NULL,status TEXT NOT NULL,detail TEXT)")
def add_report(zone,severity,note,reporter):
    with conn() as c:
        cur=c.execute("INSERT INTO reports(zone,severity,note,reporter) VALUES(?,?,?,?)",(zone,severity,note,reporter))
        return dict(c.execute("SELECT * FROM reports WHERE id=?",(cur.lastrowid,)).fetchone())
def reports():
    with conn() as c: return [dict(r) for r in c.execute("SELECT * FROM reports ORDER BY id DESC LIMIT 200")]
def acknowledge(zone_id,note):
    with conn() as c:
        c.execute("INSERT INTO acknowledgements(zone_id,note) VALUES(?,?) ON CONFLICT(zone_id) DO UPDATE SET updated_at=CURRENT_TIMESTAMP,note=excluded.note",(zone_id,note))
def acknowledgements():
    with conn() as c: return {r["zone_id"]:dict(r) for r in c.execute("SELECT * FROM acknowledgements")}

def upsert_sensor(sensor):
    with conn() as c:
        c.execute("""INSERT INTO sensors(sensor_id,name,sensor_type,zone_id,lat,lon) VALUES(?,?,?,?,?,?)
        ON CONFLICT(sensor_id) DO UPDATE SET name=excluded.name,sensor_type=excluded.sensor_type,zone_id=excluded.zone_id,lat=excluded.lat,lon=excluded.lon,updated_at=CURRENT_TIMESTAMP""",
                  (sensor["sensor_id"],sensor["name"],sensor["sensor_type"],sensor.get("zone_id"),sensor.get("lat"),sensor.get("lon")))
        return dict(c.execute("SELECT * FROM sensors WHERE sensor_id=?",(sensor["sensor_id"],)).fetchone())

def sensors():
    with conn() as c:
        rows=c.execute("""SELECT s.*, MAX(r.collected_at) AS latest_reading_at, COUNT(r.id) AS reading_count
        FROM sensors s LEFT JOIN sensor_readings r ON s.sensor_id=r.sensor_id GROUP BY s.sensor_id ORDER BY s.name""").fetchall()
        return [dict(r) for r in rows]

def sensor(sensor_id):
    with conn() as c:
        row=c.execute("SELECT * FROM sensors WHERE sensor_id=?",(sensor_id,)).fetchone()
        return dict(row) if row else None

def add_sensor_readings(sensor_id, collected_at, measurements):
    stamp=collected_at.astimezone(timezone.utc).isoformat() if collected_at.tzinfo else collected_at.replace(tzinfo=timezone.utc).isoformat()
    with conn() as c:
        if not c.execute("SELECT 1 FROM sensors WHERE sensor_id=?",(sensor_id,)).fetchone(): return None
        c.executemany("INSERT INTO sensor_readings(sensor_id,collected_at,metric,value,unit) VALUES(?,?,?,?,?)",
                      [(sensor_id,stamp,m["metric"],m["value"],m["unit"]) for m in measurements])
        c.execute("UPDATE sensors SET updated_at=CURRENT_TIMESTAMP WHERE sensor_id=?",(sensor_id,))
        return {"sensor_id":sensor_id,"collected_at":stamp,"accepted":len(measurements)}

def sensor_readings(sensor_id, limit=100):
    with conn() as c: return [dict(r) for r in c.execute("SELECT * FROM sensor_readings WHERE sensor_id=? ORDER BY collected_at DESC,id DESC LIMIT ?",(sensor_id,limit))]

def sensor_snapshot(zone_id, stale_seconds):
    cutoff=datetime.now(timezone.utc).timestamp()-stale_seconds
    with conn() as c:
        rows=[dict(r) for r in c.execute("""SELECT r.*,s.name,s.sensor_type FROM sensor_readings r JOIN sensors s ON s.sensor_id=r.sensor_id
        WHERE s.zone_id=? AND s.enabled=1 ORDER BY r.collected_at DESC,id DESC""",(zone_id,))]
    latest={}
    context=[]
    for row in rows:
        try: age=datetime.now(timezone.utc).timestamp()-datetime.fromisoformat(row["collected_at"]).timestamp()
        except Exception: continue
        if age>stale_seconds: continue
        if row["metric"] not in latest: latest[row["metric"]]=row
    units={"rainfall_24h":{"mm"},"antecedent_rainfall_7d":{"mm"},"soil_moisture":{"%","% vol","percent"}}
    features={}
    for metric,row in latest.items():
        context.append(dict(row,age_seconds=round(datetime.now(timezone.utc).timestamp()-datetime.fromisoformat(row["collected_at"]).timestamp(),1)))
        if metric in units and row["unit"].strip().lower() in units[metric]: features[metric]=row["value"]
    return {"features":features,"readings":context}

def record_delivery(zone_id, channel, status, detail=""):
    with conn() as c:
        cur=c.execute("INSERT INTO alert_deliveries(zone_id,channel,status,detail) VALUES(?,?,?,?)",(zone_id,channel,status,detail[:1000]))
        return dict(c.execute("SELECT * FROM alert_deliveries WHERE id=?",(cur.lastrowid,)).fetchone())

def deliveries(limit=100):
    with conn() as c: return [dict(r) for r in c.execute("SELECT * FROM alert_deliveries ORDER BY id DESC LIMIT ?",(limit,))]
