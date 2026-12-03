import json, os, requests
base="https://s3.us-west-2.amazonaws.com/us-west-2.opendata.source.coop/"
cells=json.load(open("data/raw/buildings/vida_odisha_cells.json"))
for c,v in cells.items():
    f=f"data/raw/buildings/vida/{c}.parquet"
    if os.path.exists(f) and os.path.getsize(f)==v["bytes"]: print(c,"ok (cached)",flush=True); continue
    with requests.get(base+v["key"],stream=True,timeout=120) as r:
        r.raise_for_status()
        with open(f+".part","wb") as fh:
            for ch in r.iter_content(1<<20): fh.write(ch)
    os.replace(f+".part",f)
    print(c,os.path.getsize(f),"expected",v["bytes"],"OK" if os.path.getsize(f)==v["bytes"] else "SIZE MISMATCH",flush=True)
print("done")
