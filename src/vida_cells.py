"""Which VIDA by_country_s2 files (IND) intersect Odisha, and how big are they? (no download)"""
import re, json, requests, numpy as np, s2sphere, geopandas as gpd
from shapely import prepared, points
base="https://s3.us-west-2.amazonaws.com/us-west-2.opendata.source.coop"
pref="vida/google-microsoft-open-buildings/geoparquet/by_country_s2/country_iso=IND/"
objs=[];tok=None
while True:
    p={"list-type":"2","prefix":pref}
    if tok:p["continuation-token"]=tok
    t=requests.get(base,params=p,timeout=60).text
    objs+=re.findall(r"<Key>(.*?)</Key><LastModified>.*?</LastModified><ETag>.*?</ETag><Size>(\d+)</Size>",t)
    m=re.search(r"<NextContinuationToken>(.*?)</NextContinuationToken>",t)
    if not m: break
    tok=m.group(1)
size={int(k.split('/')[-1].split('.')[0]):(k,int(s)) for k,s in objs}
print(len(size),"files; whole India GB",round(sum(v[1] for v in size.values())/1e9,1))
lv={s2sphere.CellId(i).level() for i in size}; print("levels",lv); L=max(lv)
d=gpd.read_file("data/processed/odisha_districts_2011.geojson"); u=d.geometry.union_all().buffer(0.05)
minx,miny,maxx,maxy=u.bounds
xs,ys=np.meshgrid(np.arange(minx,maxx,0.03),np.arange(miny,maxy,0.03))
pts=points(xs.ravel(),ys.ravel()); keep=prepared.prep(u).contains
cells=set()
for pt in pts:
    if keep(pt): cells.add(s2sphere.CellId.from_lat_lng(s2sphere.LatLng.from_degrees(pt.y,pt.x)).parent(L).id())
tot=0; out={}
for c in sorted(cells):
    k,s=size.get(c,(None,0)); out[str(c)]={"key":k,"bytes":s}; tot+=s
    print(c, "missing in index" if k is None else f"{s/1e6:.1f} MB")
print("cells",len(cells),"TOTAL GB",round(tot/1e9,2))
json.dump(out,open("data/raw/buildings/vida_odisha_cells.json","w"),indent=1)
