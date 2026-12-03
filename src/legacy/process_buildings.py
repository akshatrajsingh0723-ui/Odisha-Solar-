"""Parse Microsoft footprint tiles -> per-building centroid/area parquet + district assignment + per-district summary."""
import glob, gzip, json, os, numpy as np, pandas as pd, geopandas as gpd
from pyproj import Transformer
tr = Transformer.from_crs(4326, 6933, always_xy=True)  # equal-area, area-true
dist = gpd.read_file("data/processed/odisha_districts_2011.geojson")[["DISTRICT","geometry"]]
os.makedirs("data/processed/buildings", exist_ok=True)
out=[]
for f in sorted(glob.glob("data/raw/buildings/tiles/*.csv.gz")):
    qk=os.path.basename(f).split(".")[0]; lon=[];lat=[];area=[];conf=[];h=[]
    with gzip.open(f,"rt") as fh:
        for line in fh:
            g=json.loads(line); ring=np.array(g["geometry"]["coordinates"][0])
            x,y=tr.transform(ring[:,0],ring[:,1])
            a=0.5*abs(np.dot(x[:-1],y[1:])-np.dot(x[1:],y[:-1]))
            lon.append(ring[:,0].mean()); lat.append(ring[:,1].mean()); area.append(a)
            conf.append(g["properties"].get("confidence")); h.append(g["properties"].get("height"))
    df=pd.DataFrame(dict(lon=lon,lat=lat,area_m2=area,confidence=conf,height=h,tile=qk))
    pts=gpd.GeoDataFrame(df,geometry=gpd.points_from_xy(df.lon,df.lat),crs=4326)
    j=gpd.sjoin(pts,dist,how="left",predicate="within")
    j=j[~j.index.duplicated()]
    df["district"]=j["DISTRICT"].values
    df.to_parquet(f"data/processed/buildings/{qk}.parquet")
    print(qk,len(df),"in Odisha:",df.district.notna().sum(),flush=True); out.append(df)
all_=pd.concat(out); od=all_[all_.district.notna()]
print("total parsed",len(all_),"in Odisha",len(od),"dupe centroids",od.duplicated(["lon","lat"]).sum())
s=od.groupby("district").agg(buildings=("area_m2","size"),footprint_km2=("area_m2",lambda a:a.sum()/1e6),median_area_m2=("area_m2","median"),
  conf_mean=("confidence","mean"),pct_height_measured=("height",lambda x:(x>0).mean()*100))
s.to_csv("data/processed/district_building_summary.csv"); print(s.round(2).to_string()); print(s.sum(numeric_only=True))
