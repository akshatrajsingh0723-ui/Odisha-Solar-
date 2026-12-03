"""Render a thumbnail of every designs/NN-*.html page into designs/thumbs/ (needs `pip install playwright`
and a local Edge or Chrome; uses the installed Edge channel, so no browser download)."""
import io
import pathlib
import sys

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1] / "designs"
OUT = ROOT / "thumbs"
OUT.mkdir(exist_ok=True)
pages = sorted(p for p in ROOT.glob("[0-9][0-9]-*.html"))
channel = sys.argv[1] if len(sys.argv) > 1 else "msedge"
with sync_playwright() as p:
    browser = p.chromium.launch(channel=channel, headless=True)
    for page_file in pages:
        pg = browser.new_page(viewport={"width": 1440, "height": 900})
        pg.goto(page_file.as_uri(), wait_until="networkidle")
        pg.wait_for_timeout(1500)
        img = Image.open(io.BytesIO(pg.screenshot())).convert("RGB")
        img.thumbnail((720, 450))
        img.save(OUT / f"{page_file.stem}.jpg", quality=78, optimize=True)
        print("thumb", page_file.stem)
        pg.close()
    browser.close()
