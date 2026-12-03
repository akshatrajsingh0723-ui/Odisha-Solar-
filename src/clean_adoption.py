"""Clean the latest tracker district table into data/processed/adoption_districts.csv (Census-2011 district names).
District source is THIRD-PARTY (Solentra tracker reading pmsuryaghar.gov.in); the official state anchor lives in meta.json."""
import csv
import glob
import json
import re

import pandas as pd

NAME_MAP = {"Boudh": "Bauda", "Deogarh": "Debagarh", "Nabarangpur": "Nabarangapur", "Sonepur": "Subarnapur"}


def num(s):
    return float(re.sub(r"[^\d.]", "", s)) if re.search(r"\d", s) else None


src = sorted(glob.glob("data/raw/adoption/solentra_odisha_districts_????-??-??_raw.csv"))[-1]
as_on = re.search(r"(\d{4}-\d{2}-\d{2})", src).group(1)
out = []
for r in list(csv.reader(open(src, encoding="utf-8")))[1:]:
    name = re.sub(r"^\d+\s+", "", r[0]).strip()
    out.append(dict(district=NAME_MAP.get(name, name), installs=int(num(r[1])), applications=int(num(r[2])),
                    capacity_mw=num(r[4]), avg_system_kw=num(r[5]), subsidy_cr=num(r[6]), added_7d=int(num(r[7]))))
df = pd.DataFrame(out)
census = {f["properties"]["DISTRICT"] for f in json.load(open("data/processed/odisha_districts_2011.geojson"))["features"]}
assert set(df.district) == census, set(df.district) ^ census
df["as_on"] = as_on
df.to_csv("data/processed/adoption_districts.csv", index=False)
print("adoption", as_on, "districts", len(df), "installs", int(df.installs.sum()), "applications", int(df.applications.sum()))
