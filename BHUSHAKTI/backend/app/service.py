import asyncio, time, json
from datetime import datetime, timezone
import httpx
from .config import HTTP_TIMEOUT, USER_AGENT, CACHE_TTL_SECONDS, LIVE_DATA_ENABLED, ARTIFACTS, DISCLAIMER, OFFICIAL_FEEDS_ENABLED, GEOSPATIAL_LAYERS_ENABLED, SENSOR_STALE_SECONDS
from .zones import seed_zones
from .providers import weather_many, terrain_many, terrain_mesh, earthquakes, summarize_weather, seismic_index, SourceError
from .risk import assess
from .nasa import observations as nasa_observations
from .isro import isro_context
from .geospatial import vegetation_many, drainage_many, vegetation_one, drainage_one
from .official import ensure_official_languages, fetch_official
from . import store

class LiveService:
    def __init__(self):
        self.zones=seed_zones(); self.cache={}; self.quakes={"events":[]}; self.official={"items":[],"errors":[],"updated_at":None,"sources":[]}; self.errors=[]
        self.updated_at=None; self.refreshing=False; self.lock=asyncio.Lock()
        self.mesh_cache={}
        self.cache_file=ARTIFACTS/"live_cache.json"
        self._load_cache()
    def _load_cache(self):
        try:
            d=json.loads(self.cache_file.read_text()); self.cache=d.get("zones",{}); self.quakes=d.get("quakes",{"events":[]}); self.official=d.get("official",self.official); self.updated_at=d.get("updated_at")
            if isinstance(self.official.get("items"), list):
                ensure_official_languages(self.official["items"])
        except Exception: pass
    def _save_cache(self):
        try: self.cache_file.write_text(json.dumps({"zones":self.cache,"quakes":self.quakes,"official":self.official,"updated_at":self.updated_at}))
        except Exception: pass
    def age_seconds(self):
        if not self.updated_at: return None
        return max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(self.updated_at)).total_seconds())
    def stale(self): return self.age_seconds() is None or self.age_seconds()>CACHE_TTL_SECONDS
    async def refresh(self, force=False):
        async with self.lock:
            if self.refreshing: return {"refreshing":True}
            if not LIVE_DATA_ENABLED: return {"disabled":True}
            if not force and not self.stale(): return {"cached":True,"updated_at":self.updated_at}
            self.refreshing=True; self.errors=[]
            try:
                async with httpx.AsyncClient(timeout=HTTP_TIMEOUT,headers={"User-Agent":USER_AGENT},follow_redirects=True) as client:
                    jobs=[earthquakes(client),weather_many(client,self.zones),terrain_many(client,self.zones)]
                    if GEOSPATIAL_LAYERS_ENABLED: jobs.extend([vegetation_many(client,self.zones),drainage_many(client,self.zones)])
                    if OFFICIAL_FEEDS_ENABLED: jobs.append(fetch_official(client,[z["state"] for z in self.zones]))
                    results=await asyncio.gather(*jobs,return_exceptions=True)
                    q,w,t=results[:3]
                    v=results[3] if GEOSPATIAL_LAYERS_ENABLED else [{} for _ in self.zones]
                    d=results[4] if GEOSPATIAL_LAYERS_ENABLED else [{} for _ in self.zones]
                    official_index=3+(2 if GEOSPATIAL_LAYERS_ENABLED else 0)
                    official=results[official_index] if OFFICIAL_FEEDS_ENABLED else None
                    if isinstance(q,Exception): self.errors.append({"source":"USGS","error":str(q)}); q=self.quakes
                    else: self.quakes=q
                    if isinstance(w,Exception): self.errors.append({"source":"Open-Meteo","error":str(w)}); w=[None]*len(self.zones)
                    if isinstance(t,Exception): self.errors.append({"source":"OpenTopoData","error":str(t)}); t=[{}]*len(self.zones)
                    if isinstance(v,Exception): self.errors.append({"source":"ESA WorldCover","error":str(v)}); v=[{}]*len(self.zones)
                    if isinstance(d,Exception): self.errors.append({"source":"HydroSHEDS","error":str(d)}); d=[{}]*len(self.zones)
                    if official is not None:
                        if isinstance(official,Exception): self.errors.append({"source":"Official feeds","error":str(official)})
                        else: self.official=official; self.errors.extend(official.get("errors",[]))
                    new={}
                    for z,wx,tx,vx,dx in zip(self.zones,w,t,v,d):
                        old=self.cache.get(z["id"],{})
                        try:
                            weather=summarize_weather(wx) if wx else old.get("weather")
                        except SourceError as e:
                            self.errors.append({"source":"Open-Meteo","error":f"{z['id']}: {e}"})
                            weather=old.get("weather")
                        terrain=tx if tx and tx.get("slope_angle") is not None else old.get("terrain",{})
                        vegetation=vx if isinstance(vx,dict) and vx.get("vegetation_cover") is not None else old.get("vegetation",{})
                        drainage=dx if isinstance(dx,dict) and dx.get("drainage_density") is not None else old.get("drainage",{})
                        eq,events=seismic_index(self.quakes.get("events",[]),z["lat"],z["lon"])
                        f={"rainfall_24h":(weather or {}).get("rainfall_24h"),
                           "antecedent_rainfall_7d":(weather or {}).get("antecedent_rainfall_7d"),
                           "soil_moisture":(weather or {}).get("soil_moisture"),
                           "slope_angle":terrain.get("slope_angle"),"seismic_activity":eq,
                           "elevation":terrain.get("elevation") if terrain.get("elevation") is not None else (weather or {}).get("model_elevation"),
                           "vegetation_cover":vegetation.get("vegetation_cover"),"drainage_density":drainage.get("drainage_density")}
                        sensors=store.sensor_snapshot(z["id"],SENSOR_STALE_SECONDS)
                        f.update(sensors["features"])
                        new[z["id"]]={"weather":weather,"terrain":terrain,"vegetation":vegetation,"drainage":drainage,"earthquakes":events,"sensors":sensors,"assessment":assess(f)}
                    self.cache=new; self.updated_at=datetime.now(timezone.utc).isoformat(); self._save_cache()
                return {"updated_at":self.updated_at,"zones":len(self.cache),"errors":self.errors}
            finally: self.refreshing=False
    def zone_rows(self):
        rows=[]
        for z in self.zones:
            c=self.cache.get(z["id"],{})
            a=c.get("assessment") or assess({})
            rows.append(dict(z,**a,weather=c.get("weather"),terrain=c.get("terrain"),vegetation=c.get("vegetation"),drainage=c.get("drainage"),sensor_context=c.get("sensors",{}),nearby_earthquakes=c.get("earthquakes",[]),
                             cache_age_seconds=self.age_seconds(),stale=self.stale()))
        return sorted(rows,key=lambda z:(z["risk_score"] is None,-(z["risk_score"] or 0)))
    async def refresh_official(self):
        if not OFFICIAL_FEEDS_ENABLED: return {"enabled":False,"note":"Official-feed ingestion is disabled by configuration."}
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT,headers={"User-Agent":USER_AGENT},follow_redirects=True) as client:
            self.official=await fetch_official(client,[z["state"] for z in self.zones])
            self._save_cache()
            return {"enabled":True,"updated_at":self.official.get("updated_at"),"items":len(self.official.get("items",[])),"errors":self.official.get("errors",[])}
    async def assess_location(self,lat,lon,name="Custom location"):
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT,headers={"User-Agent":USER_AGENT},follow_redirects=True) as client:
            results=await asyncio.gather(
                weather_many(client,[{"lat":lat,"lon":lon}]),
                terrain_many(client,[{"lat":lat,"lon":lon}]),
                earthquakes(client),
                nasa_observations(lat,lon,client=client),
                isro_context(lat,lon,client=client),
                vegetation_one(client,lat,lon),
                drainage_one(client,lat,lon),
                return_exceptions=True,
            )
            w,t,q,n,isro_res,v,d=results; errors=[]
            for label,r in zip(["Open-Meteo","OpenTopoData","USGS","NASA","ISRO","ESA WorldCover","HydroSHEDS"],results):
                if isinstance(r,Exception): errors.append({"source":label,"error":str(r)})
            weather=None
            if not isinstance(w,Exception):
                try: weather=summarize_weather(w[0])
                except SourceError as e: errors.append({"source":"Open-Meteo","error":str(e)})
            terrain=t[0] if not isinstance(t,Exception) else {}
            vegetation=v if not isinstance(v,Exception) else {}
            drainage=d if not isinstance(d,Exception) else {}
            events=q.get("events",[]) if not isinstance(q,Exception) else []
            eq,near=seismic_index(events,lat,lon)
            f={"rainfall_24h":(weather or {}).get("rainfall_24h"),"antecedent_rainfall_7d":(weather or {}).get("antecedent_rainfall_7d"),
               "soil_moisture":(weather or {}).get("soil_moisture"),"slope_angle":terrain.get("slope_angle"),
               "seismic_activity":eq,"elevation":terrain.get("elevation") or (weather or {}).get("model_elevation"),
               "vegetation_cover":vegetation.get("vegetation_cover"),"drainage_density":drainage.get("drainage_density")}
            return {"name":name,"lat":lat,"lon":lon,**assess(f),"weather":weather,"terrain":terrain,"vegetation":vegetation,"drainage":drainage,
                    "nearby_earthquakes":near,
                    "nasa":n if not isinstance(n,Exception) else {"enabled":True,"error":str(n)},
                    "isro":isro_res if not isinstance(isro_res,Exception) else {"enabled":True,"error":str(isro_res)},
                    "errors":errors,"retrieved_at":datetime.now(timezone.utc).isoformat(),"disclaimer":DISCLAIMER}

    async def get_terrain_mesh(self, lat: float, lon: float, span_deg: float = 0.025, grid: int = 9):
        key=(round(lat,3),round(lon,3),round(span_deg,4),grid)
        if key in self.mesh_cache:
            return self.mesh_cache[key]
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT,headers={"User-Agent":USER_AGENT},follow_redirects=True) as client:
            mesh=await terrain_mesh(client,lat,lon,span_deg=span_deg,grid=grid)
        if len(self.mesh_cache)>=120:
            self.mesh_cache.pop(next(iter(self.mesh_cache)))
        self.mesh_cache[key]=mesh
        return mesh

live=LiveService()
