"""Public geospatial reference layers: ESA WorldCover and HydroSHEDS rivers."""
import asyncio, math
from .providers import SourceError, iso, utcnow

PC_POINT="https://planetarycomputer.microsoft.com/api/data/v1/item/point"
HYDRO_RIVERS="https://services.arcgis.com/Z58T9dmhcpCmous1/arcgis/rest/services/Hydrosheds/FeatureServer/3/query"
WORLD_COVER_CLASSES={10:(100,"Tree cover"),20:(70,"Shrubland"),30:(80,"Grassland"),40:(60,"Cropland"),50:(0,"Built-up"),60:(5,"Bare / sparse vegetation"),70:(0,"Snow and ice"),80:(0,"Permanent water bodies"),90:(80,"Herbaceous wetland"),95:(100,"Mangroves"),100:(50,"Moss and lichen")}

def worldcover_item(lat,lon):
    la=math.floor(lat/3)*3; lo=math.floor(lon/3)*3
    return f"ESA_WorldCover_10m_2021_v200_{'N' if la>=0 else 'S'}{abs(la):02d}{'E' if lo>=0 else 'W'}{abs(lo):03d}"

async def vegetation_one(client, lat, lon):
    item=worldcover_item(lat,lon)
    try:
        response=await client.get(f"{PC_POINT}/{lon:.6f},{lat:.6f}",params={"collection":"esa-worldcover","item":item,"assets":"map"})
        response.raise_for_status(); data=response.json(); code=int(data["values"][0])
        percent,label=WORLD_COVER_CLASSES.get(code,(None,"Unknown class"))
        if percent is None: raise SourceError(f"Unexpected WorldCover class {code}")
        return {"vegetation_cover":percent,"class_code":code,"class_label":label,"source":"ESA WorldCover 2021 v200 via Microsoft Planetary Computer","source_url":"https://esa-worldcover.org/en/data-access","retrieved_at":iso(utcnow()),"note":"Land-cover-class-derived vegetation-cover proxy, not a field canopy measurement."}
    except SourceError: raise
    except Exception as e: raise SourceError(f"{type(e).__name__}: {e}") from e

def _outcode(x,y,minx,miny,maxx,maxy): return (1 if x<minx else 2 if x>maxx else 0)|(4 if y<miny else 8 if y>maxy else 0)
def _clip(a,b,box):
    x1,y1=a; x2,y2=b; minx,miny,maxx,maxy=box
    c1=_outcode(x1,y1,*box); c2=_outcode(x2,y2,*box)
    while True:
        if not(c1|c2): return (x1,y1),(x2,y2)
        if c1&c2: return None
        c=c1 or c2
        if c&8: x=x1+(x2-x1)*(maxy-y1)/(y2-y1); y=maxy
        elif c&4: x=x1+(x2-x1)*(miny-y1)/(y2-y1); y=miny
        elif c&2: y=y1+(y2-y1)*(maxx-x1)/(x2-x1); x=maxx
        else: y=y1+(y2-y1)*(minx-x1)/(x2-x1); x=minx
        if c==c1: x1,y1=x,y; c1=_outcode(x1,y1,*box)
        else: x2,y2=x,y; c2=_outcode(x2,y2,*box)
def _segment_km(a,b):
    lon1,lat1=a; lon2,lat2=b; lat=math.radians((lat1+lat2)/2)
    return math.hypot((lon2-lon1)*111.32*math.cos(lat),(lat2-lat1)*111.32)

async def drainage_one(client,lat,lon,radius_km=5):
    dlat=radius_km/111.32; dlon=radius_km/(111.32*max(.1,math.cos(math.radians(lat))))
    box=(lon-dlon,lat-dlat,lon+dlon,lat+dlat)
    params={"f":"json","where":"1=1","geometry":",".join(f"{v:.6f}" for v in box),"geometryType":"esriGeometryEnvelope","inSR":"4326","spatialRel":"esriSpatialRelIntersects","outFields":"ARCID,UP_CELLS","returnGeometry":"true","outSR":"4326","resultRecordCount":"1000"}
    try:
        response=await client.get(HYDRO_RIVERS,params=params); response.raise_for_status(); data=response.json()
        if data.get("error"): raise SourceError(data["error"].get("message","HydroSHEDS query failed"))
        length=0.0
        for feature in data.get("features",[]):
            for path in feature.get("geometry",{}).get("paths",[]):
                for a,b in zip(path,path[1:]):
                    clipped=_clip(a,b,box)
                    if clipped: length+=_segment_km(*clipped)
        area=(2*radius_km)**2
        return {"drainage_density":round(min(10,length/area),3),"river_length_km":round(length,3),"radius_km":radius_km,
                "source":"HydroSHEDS 15 arc-second river network via Esri FeatureServer","source_url":"https://www.hydrosheds.org/products/hydrosheds","retrieved_at":iso(utcnow()),"note":"River-network length divided by a 10 km × 10 km local window; not a culvert or site-drain survey."}
    except SourceError: raise
    except Exception as e: raise SourceError(f"{type(e).__name__}: {e}") from e

async def _many(fn, client, locations, limit=6):
    sem=asyncio.Semaphore(limit)
    async def run(z):
        async with sem: return await fn(client,z["lat"],z["lon"])
    return await asyncio.gather(*(run(z) for z in locations),return_exceptions=True)
async def vegetation_many(client,locations): return await _many(vegetation_one,client,locations,10)
async def drainage_many(client,locations): return await _many(drainage_one,client,locations,5)
