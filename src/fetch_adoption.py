"""Adoption sources.

Official (pinned by SHA-256; download if missing, refuse if the hash differs):
  Lok Sabha USQ 1698 annexure (state-wise, as on 27-07-2026)
  OREDA district-wise feasible capacity for government buildings (Feb 2026; reference only)
Third-party district table (Solentra tracker, which reads pmsuryaghar.gov.in):
  default: parse the committed snapshot; --refresh-tracker: save today's page as a new dated snapshot.
"""
import csv
import glob
import hashlib
import html
import os
import re
import sys
from datetime import date

import requests

OUT = "data/raw/adoption"
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0"}
OFFICIAL = {
    "LokSabha_AU1698_2026-07-29_annexure.pdf": (
        "https://sansad.in/getFile/lsapps/loksabhaquestions/annex/188/AU1698_2rIKl9.pdf",
        "618fcbe74a7b2ddcbd2190bca30eb02c84bcdfd19f5f932ce3959135da1551ce"),
    "OREDA_District-Wise_feasible_govt_buildings_2026-02.pdf": (
        "https://oredaodisha.com/wp-content/uploads/2026/02/District-Wise.pdf",
        "340dd23eaf09b7590bceb6defbe96c6762f258b9ddea10201acb631177336c2a"),
}
TRACKER_URL = "https://solentra.in/pm-surya-ghar/odisha.html"


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


for name, (url, digest) in OFFICIAL.items():
    path = f"{OUT}/{name}"
    if not os.path.exists(path):
        r = requests.get(url, headers=UA, timeout=120)
        r.raise_for_status()
        open(path, "wb").write(r.content)
    got = sha256(open(path, "rb").read())
    if got != digest:
        sys.exit(f"HASH MISMATCH for {name}: {got} (expected {digest}). The source changed; review before use.")
    print("verified", name)

if "--refresh-tracker" in sys.argv:
    r = requests.get(TRACKER_URL, headers=UA, timeout=60)
    r.raise_for_status()
    snap = f"{OUT}/solentra_odisha_{date.today().isoformat()}.html"
    open(snap, "wb").write(r.content)
    print("saved", snap, sha256(r.content))

snaps = sorted(glob.glob(f"{OUT}/solentra_odisha_????-??-??.html"))
if not snaps:
    print("No local tracker HTML (not redistributed). Using the committed extracted CSVs; "
          "run with --refresh-tracker to take a new snapshot.")
    sys.exit(0)
snap = snaps[-1]
as_on = re.search(r"(\d{4}-\d{2}-\d{2})", snap).group(1)
s = open(snap, encoding="utf8", errors="ignore").read()
tables = re.findall(r"<table.*?</table>", s, flags=re.S)


def rows(tb):
    return [[re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
             for c in re.findall(r"<t[hd].*?</t[hd]>", r, flags=re.S)]
            for r in re.findall(r"<tr.*?</tr>", tb, flags=re.S)]


district = next(rows(t) for t in tables if "Avg system" in t)
daily = next(rows(t) for t in tables if "Applications" in t and "Change" in t)
assert len(district) == 31, f"district table has {len(district) - 1} rows, expected 30"
with open(f"{OUT}/solentra_odisha_districts_{as_on}_raw.csv", "w", newline="", encoding="utf-8") as f:
    csv.writer(f).writerows(district)
with open(f"{OUT}/solentra_odisha_daily_raw.csv", "w", newline="", encoding="utf-8") as f:
    csv.writer(f).writerows(daily)
print("tracker snapshot", as_on, "districts", len(district) - 1, "daily rows", len(daily) - 1)
