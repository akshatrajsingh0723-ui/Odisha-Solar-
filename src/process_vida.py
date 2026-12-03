"""Aggregate VIDA (Google+Microsoft+OSM) footprints to Odisha districts, memory-light (batch streaming).
Output: data/processed/vida_district_bins.csv  (district x area_bin x conf_bin x source -> count, area_m2)
Building location = bbox centre; area = VIDA's area_in_meters."""
import glob, os, sys, numpy as np, pandas as pd, geopandas as gpd, pyarrow.parquet as pq
from shapely import points
dist = gpd.read_file("data/processed/odisha_districts_2011.geojson")[["DISTRICT","geometry"]]
tree_geoms = dist.geometry.values; names = dist.DISTRICT.values
from shapely import STRtree
tree = STRtree(tree_geoms)
AREA_BINS=[0,20,40,60,100,200,500,1e12]; AREA_LAB=["<20","20-40","40-60","60-100","100-200","200-500",">=500"]
CONF_BINS=[-10,0,0.65,0.7,0.75,0.8,0.9,10]; CONF_LAB=["na","<0.65","0.65-0.7","0.7-0.75","0.75-0.8","0.8-0.9",">=0.9"]
acc=[]; done=set()
os.makedirs("data/processed/vida_parts",exist_ok=True)
for f in sorted(glob.glob("data/raw/buildings/vida/*.parquet")):
    cell=os.path.basename(f).split(".")[0]; outp=f"data/processed/vida_parts/{cell}.csv"
    if os.path.exists(outp): print(cell,"cached",flush=True); continue
    pf=pq.ParquetFile(f); parts=[]; n=0; nin=0
    for b in pf.iter_batches(batch_size=250_000, columns=["bf_source","confidence","area_in_meters","bbox"]):
        df=b.to_pandas(); bb=pd.DataFrame(df.pop("bbox").tolist())
        x=((bb.xmin+bb.xmax)/2).values; y=((bb.ymin+bb.ymax)/2).values
        pi,gi=tree.query(points(x,y),predicate="within")
        dname=np.full(len(df),None,object); dname[pi]=names[gi]
        df["district"]=dname; n+=len(df); df=df[df.district.notna()]; nin+=len(df)
        if df.empty: continue
        df["area_bin"]=pd.cut(df.area_in_meters,AREA_BINS,labels=AREA_LAB,right=False)
        df["conf_bin"]=pd.cut(df.confidence.fillna(-1),CONF_BINS,labels=CONF_LAB,right=False)
        g=df.groupby(["district","area_bin","conf_bin","bf_source"],observed=True).agg(count=("area_in_meters","size"),area_m2=("area_in_meters","sum")).reset_index()
        parts.append(g)
    out=pd.concat(parts).groupby(["district","area_bin","conf_bin","bf_source"],observed=True).sum().reset_index() if parts else pd.DataFrame()
    out.to_csv(outp,index=False); print(cell,"rows",n,"in Odisha",nin,flush=True)
allp=pd.concat([pd.read_csv(p) for p in glob.glob("data/processed/vida_parts/*.csv") if os.path.getsize(p)>5])
allp=allp.groupby(["district","area_bin","conf_bin","bf_source"]).sum().reset_index()
allp.to_csv("data/processed/vida_district_bins.csv",index=False)
s=allp.groupby("district").agg(buildings=("count","sum"),area_km2=("area_m2",lambda a:a.sum()/1e6))
print(s.round(2).to_string()); print("districts:",len(s),"total buildings:",int(s.buildings.sum()))
