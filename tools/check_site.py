"""Browser check of the map website (site/): hover, click, double-click, both analyses, search, review mode (plant correction
and sample labelling, with their CSV downloads checked by the project's own Python readers), theme, console errors.

    python tools/check_site.py [screenshot_dir]

Serves site/ on a free local port, drives it with Playwright (Chromium), saves screenshots and exits non-zero on any failure.
Map tiles come from the internet; a missing tile does not fail the check, a JavaScript error does.
"""
from __future__ import annotations

import functools
import http.server
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "src"))
import solar_positions as sp  # noqa: E402
import validation_common as vc  # noqa: E402


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # keep the check's output readable
        pass


def serve() -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(_Quiet, directory=str(SITE))
    # threaded, like `python -m http.server` and GitHub Pages: the page fetches 7 files at once, and a single-threaded
    # server's listen backlog of 5 stalls the rest
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def main(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    srv, port = serve()
    errors: list[str] = []
    fails: list[str] = []

    def check(cond: bool, what: str) -> None:
        print(("ok   " if cond else "FAIL ") + what)
        if not cond:
            fails.append(what)

    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" and "tile" not in m.text.lower() else None)
        page.goto(f"http://127.0.0.1:{port}/index.html")
        page.wait_for_selector("#loader.done", timeout=30000)
        page.evaluate("window.__solarMap.ready()")
        page.wait_for_timeout(800)
        page.screenshot(path=str(out / "01_start.png"))
        check(page.locator("#sheet").is_hidden(), "nothing open at start (sheet hidden)")
        check(page.locator(".solar-dot").count() > 200, "blue solar dots drawn")
        import json
        sol = json.loads((SITE / "data" / "solar.json").read_text(encoding="utf-8"))
        sites = {r[sol["cols"].index("site")] for r in sol["rows"] if r[sol["cols"].index("kind")] == "plant"}
        n_icons = page.locator(".plant-ic").count()
        check(n_icons == len(sites) > 30, f"one solar plant icon per plant site ({n_icons} icons, {len(sites)} sites)")

        def to_px(lat, lon):
            return page.evaluate(f"(() => {{ const p = window.__solarMap.map.latLngToContainerPoint([{lat}, {lon}]); return [p.x, p.y]; }})()")

        # hover a district: tooltip with its name, no panel
        x, y = to_px(20.85, 84.2)  # Bauda-ish interior
        page.mouse.move(x, y)
        page.wait_for_timeout(400)
        tt = page.locator(".leaflet-tooltip").first
        check(tt.is_visible() and "Click for district stats" in tt.inner_text(), "district hover shows a tooltip")
        check(page.locator("#sheet").is_hidden(), "hover alone opens no panel")
        page.screenshot(path=str(out / "02_hover_district.png"))

        # hover a city: solar numbers
        x, y = to_px(20.2603, 85.8394)  # Bhubaneswar
        page.mouse.move(x, y)
        page.wait_for_timeout(400)
        txt = page.locator(".leaflet-tooltip").last.inner_text()
        check("Bhubaneswar" in txt and "rooftop systems installed" in txt, "city hover shows solar numbers")
        page.screenshot(path=str(out / "03_hover_city.png"))

        # double-click: state totals
        x, y = to_px(20.9, 84.9)
        page.mouse.dblclick(x, y)
        page.wait_for_timeout(700)
        check(page.locator("#sheet").is_visible() and page.locator("#sh-title").inner_text() == "Odisha", "double-click opens the Odisha panel")
        check(page.locator(".leaflet-popup").count() == 0, "double-click drops no pin")
        page.screenshot(path=str(out / "04_state.png"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        check(page.locator("#sheet").is_hidden(), "Esc closes the panel")

        # click a spot near Cuttack: district panel + pin menu
        page.evaluate("window.__solarMap.map.setView([20.46, 85.88], 11, {animate:false})")
        page.wait_for_timeout(400)
        x, y = to_px(20.4625, 85.883)
        page.mouse.click(x, y)
        page.wait_for_timeout(900)
        check(page.locator("#sh-title").inner_text() == "Cuttack", "click selects the district and shows its stats")
        check(page.locator(".pick .go").count() == 2, "pin menu offers two analyses")
        page.screenshot(path=str(out / "05_click.png"))

        page.locator(".pick .go.rooftop").click()
        page.wait_for_timeout(1500)
        body = page.locator("#sh-body").inner_text()
        check("home-size roofs" in body and "A typical home here" in body, "rooftop analysis shows homes and a typical system")
        check(page.locator(".leaflet-analysis-pane path").count() > 20, "rooftop cells drawn on the map")
        page.screenshot(path=str(out / "06_rooftop.png"))

        page.locator(".tabs button.farm").click()
        page.wait_for_timeout(1500)
        body = page.locator("#sh-body").inner_text()
        check("kWh" in body and ("MW of solar farm" in body or "patches pass" in body), "solar farm analysis shows MW and kWh")
        page.screenshot(path=str(out / "07_farm.png"))

        # a farm-rich area: Bargarh / Balangir plains, larger radius
        page.keyboard.press("Escape")
        page.evaluate("window.__solarMap.map.setView([20.95, 83.55], 10, {animate:false})")
        page.wait_for_timeout(400)
        x, y = to_px(20.95, 83.55)
        page.mouse.click(x, y)
        page.wait_for_timeout(800)
        page.evaluate("(() => { const r = document.querySelector('#pk-r'); r.value = 15; r.dispatchEvent(new Event('input')); })()")
        page.locator(".pick .go.farm").click()
        page.wait_for_timeout(1800)
        page.screenshot(path=str(out / "08_farm_rich.png"))
        body = page.locator("#sh-body").inner_text()
        check("MW of solar farm" in body, "farm-rich circle finds passing land")

        # search
        page.keyboard.press("Escape")
        page.locator("#q").fill("Puri")
        page.wait_for_timeout(500)
        check(page.locator("#sugg li").count() > 0, "search suggests places")
        page.keyboard.press("Enter")
        page.wait_for_timeout(1800)
        check(page.locator(".pick").count() == 1, "picking a search result drops a pin")
        page.screenshot(path=str(out / "09_search.png"))

        # outside Odisha
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
        page.evaluate("window.__solarMap.map.setView([20.5, 84.5], 7, {animate:false})")
        page.wait_for_timeout(300)
        x, y = to_px(22.5, 88.0)
        hit = page.evaluate(f"document.elementFromPoint({x}, {y}).className")
        page.mouse.click(x, y)
        page.wait_for_timeout(600)
        msg = page.locator("#toast").inner_text()
        check("outside Odisha" in msg, f"a click outside Odisha is refused (toast: {msg!r}, clicked: {hit!r})")

        # review mode: fix a plant, label a roof, download both CSVs (human input only; nothing is sent anywhere)
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
        check(page.locator(".solar-outline").count() > 100, "OSM solar outlines drawn")
        plant = page.evaluate("(() => { const o = [...window.__solarMap.solarMarkers.values()].find((o) => o.marker && o.row.kind === 'plant' && o.row.pos === 'o');"
                              " return [o.row.lat, o.row.lon, o.row.type + '/' + o.row.id]; })()")
        page.evaluate(f"window.__solarMap.map.setView([{plant[0]}, {plant[1]}], 16, {{animate:false}})")
        page.wait_for_timeout(500)
        page.locator("#t-review").click()
        page.wait_for_timeout(700)
        check("Review mode" in page.locator("#sh-title").inner_text(), "review button opens review mode")
        check(page.locator('[data-base="sat"]').get_attribute("aria-checked") == "true", "review switches to the satellite view")
        x, y = to_px(plant[0] + 0.002, plant[1] + 0.002)
        page.mouse.click(x, y)
        page.mouse.dblclick(x, y)
        page.wait_for_timeout(500)
        check(page.locator(".pick").count() == 0 and "Review mode" in page.locator("#sh-title").inner_text(),
              "in review, map clicks drop no pin and double-click opens no state panel")
        x, y = to_px(plant[0], plant[1])
        page.mouse.click(x, y)
        page.wait_for_timeout(400)
        check("Solar plant" in page.locator("#sh-body").inner_text() and plant[2] in page.locator("#sh-body").inner_text(),
              "clicking a plant in review selects it (no popup)")
        page.locator('[data-act="move"]').click()
        page.wait_for_timeout(300)
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 25, y + 15, steps=6)
        page.mouse.move(x + 50, y + 30, steps=6)
        page.mouse.up()
        page.wait_for_timeout(400)
        check("New position" in page.locator("#sh-body").inner_text(), "dragging the pin records a new position")
        page.locator("#rv-reason").fill("marker beside the panels")
        page.locator("#rv-who").fill("TEST")
        page.locator('[data-act="save-corr"]').click()
        page.wait_for_timeout(300)
        check("Saved in this browser (1)" in page.locator("#sh-body").inner_text(), "the correction is saved")
        with page.expect_download() as dl:
            page.locator('[data-act="dl-corr"]').click()
        text = Path(dl.value.path()).read_text(encoding="utf-8")
        lines = text.strip().splitlines()
        check(lines[0].split(",") == sp.CORR_COLUMNS and len(lines) == 2 and ",move," in lines[1],
              "corrections CSV has the exact columns and one move row")
        tmp = out / "corr_check.csv"
        tmp.write_text(text, encoding="utf-8")
        try:
            sp.read_corrections(tmp)
            check(True, "downloaded corrections pass src/solar_positions.py's checks")
        except ValueError as e:
            check(False, f"downloaded corrections pass src/solar_positions.py's checks ({e})")
        page.screenshot(path=str(out / "10_review_plant.png"))

        page.locator('[data-rv-tab="roof"]').click()
        page.wait_for_timeout(1200)
        check(page.locator(".solar-dot").count() == 0, "label blind: mapped solar hidden while labelling")
        check("R01" in page.locator("#sh-body").inner_text(), "roof labelling starts at R01")
        for seg in page.locator(".rv-seg").all():
            seg.locator("button").first.click()
        page.locator('[data-act="lab-save"]').click()
        page.wait_for_timeout(900)
        check("R02" in page.locator("#sh-body").inner_text(), "saving a label moves on to R02")
        with page.expect_download() as dl:
            page.locator('[data-act="lab-dl"]').click()
        got = vc.read_sample(dl.value.path())
        ref = vc.read_sample(vc.ROOF_CSV)
        check(list(got.columns) == vc.ROOF_COLUMNS and len(got) == len(ref)
              and got[vc.ROOF_ID_COLUMNS].equals(ref[vc.ROOF_ID_COLUMNS]), "roof CSV keeps the exact columns and id values")
        check(got.loc[0, "label_is_building"] == "yes" and got.loc[0, "checker"] == "TEST" and got.loc[1, "label_is_building"] == "",
              "roof CSV holds R01's label only")
        page.screenshot(path=str(out / "11_review_label.png"))
        page.locator("#sh-close").click()
        page.wait_for_timeout(500)
        check(page.locator(".solar-dot").count() > 200 and page.locator('[data-base="map"]').get_attribute("aria-checked") == "true",
              "closing review restores the map and the solar layer")

        # light theme
        page.locator("#t-theme").click()
        page.wait_for_timeout(400)
        check(page.evaluate("document.documentElement.dataset.theme") == "light", "theme toggles to light")
        page.screenshot(path=str(out / "12_light.png"))
        page.locator("#t-theme").click()

        # small screen
        m = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        m.on("pageerror", lambda e: errors.append(f"mobile pageerror: {e}"))
        m.goto(f"http://127.0.0.1:{port}/index.html")
        m.wait_for_selector("#loader.done", timeout=30000)
        m.locator("#t-state").tap()
        m.wait_for_timeout(600)
        check(m.locator("#sheet").is_visible(), "mobile: state button opens the panel")
        m.screenshot(path=str(out / "13_mobile.png"))
        b.close()
    srv.shutdown()
    check(not errors, "no JavaScript errors" + ("" if not errors else ": " + " | ".join(errors[:5])))
    print(f"\n{len(fails)} failed" if fails else "\nall checks passed")
    return 1 if fails else 0


if __name__ == "__main__":
    import tempfile
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "odisha_site_check"))
