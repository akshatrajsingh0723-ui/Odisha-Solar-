"""Select Microsoft footprint tiles (quadkey level 9) that intersect Odisha districts."""
import csv, sys, geopandas as gpd, mercantile
from shapely.geometry import box
d = gpd.read_file("data/raw/boundaries/2011_Dist.shp")
print(d.columns.tolist(), d.crs, len(d))
od = d[d.iloc[:, :].astype(str).apply(lambda r: r.str.contains("ODISHA|Odisha|ORISSA|Orissa", case=False).any(), axis=1)]
print("Odisha rows:", len(od))
print(od.drop(columns="geometry").to_string())
od.to_file("data/processed/odisha_districts_2011.geojson", driver="GeoJSON")
u = od.geometry.union_all()
rows = [r for r in csv.DictReader(open(sys.argv[1])) if r["Location"] == "India"]
sel = []
for r in rows:
    t = mercantile.quadkey_to_tile(r["QuadKey"]); b = mercantile.bounds(t)
    if box(b.west, b.south, b.east, b.north).intersects(u): sel.append(r)
def mb(s):
    n=float(s[:-2]); return n/1024 if s.endswith("KB") else n if s.endswith("MB") else n*1024
print("tiles intersecting Odisha:", len(sel), "approx MB:", round(sum(mb(r["Size"]) for r in sel)))
csv.DictWriter(open("data/raw/buildings/odisha_tiles.csv","w",newline=""), fieldnames=sel[0].keys()).writerows([]) 
w = csv.DictWriter(open("data/raw/buildings/odisha_tiles.csv","w",newline=""), fieldnames=sel[0].keys()); w.writeheader(); w.writerows(sel)
