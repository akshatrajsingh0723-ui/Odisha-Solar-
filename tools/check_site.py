"""Browser check of the map website (site/): hover, click (coordinates), double-click (whole district), both analyses, the custom
solar area tool, one panel at a time, search, review mode (plant correction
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

sys.path.insert(0, str(ROOT / "app"))
import model  # noqa: E402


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
        page = b.new_page(viewport={"width": 1440, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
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
        check(tt.is_visible() and "Double-click: all solar in the district" in tt.inner_text(), "district hover shows a tooltip")
        check(page.locator("#sheet").is_hidden(), "hover alone opens no panel")
        page.screenshot(path=str(out / "02_hover_district.png"))

        # hover a city: solar numbers
        x, y = to_px(20.2603, 85.8394)  # Bhubaneswar
        page.mouse.move(x, y)
        page.wait_for_timeout(400)
        txt = page.locator(".leaflet-tooltip").last.inner_text()
        check("Bhubaneswar" in txt and "rooftop systems installed" in txt, "city hover shows solar numbers")
        page.screenshot(path=str(out / "03_hover_city.png"))

        # double-click a district: all of its rooftop and solar-farm possibilities at once, no pin
        x, y = to_px(20.9, 84.9)
        page.mouse.dblclick(x, y)
        page.wait_for_timeout(2500)
        dname = page.evaluate("window.__solarMap.state.dview && window.__solarMap.state.dview.district")
        check(page.locator("#sheet").is_visible() and page.locator("#sh-kicker").text_content() == "District · all solar"
              and page.locator("#sh-title").inner_text() == dname, f"double-click opens the district's all-solar panel ({dname})")
        body = page.locator("#sh-body").inner_text()
        check("MW possible on rooftops" in body and "MW possible as solar farms" in body, "district panel shows rooftop and farm possibilities separately")
        dv = page.evaluate("(() => { const a = window.__solarMap.state.dview; return {cells: a.cells.length, big: a.big.length, farms: a.farms.length}; })()")
        check(page.locator(".leaflet-analysis-pane canvas").count() == 1 and dv["cells"] > 500 and dv["big"] > 50,
              f"district rooftop cells (canvas) and large roofs drawn ({dv})")
        check(page.locator(".leaflet-popup").count() == 0, "double-click drops no pin")
        page.screenshot(path=str(out / "04_district.png"))

        # double-click a solar farm site in the district: zoom IN to it (never out to the district), then one step closer
        z1 = page.evaluate("window.__solarMap.map.getZoom()")
        f1 = page.evaluate("(() => { const f = window.__solarMap.state.dview.farms[0]; return [f.lat, f.lon]; })()")
        x, y = to_px(*f1)
        page.mouse.dblclick(x, y)
        page.wait_for_timeout(1600)
        z2 = page.evaluate("window.__solarMap.map.getZoom()")
        inview = page.evaluate(f"window.__solarMap.map.getBounds().contains([{f1[0]}, {f1[1]}])")
        check(z2 > z1 + 1 and inview and page.evaluate("window.__solarMap.state.dview.district") == dname,
              f"double-click on a farm site zooms in to it (zoom {z1:.2f} -> {z2:.2f}), the district view stays")
        x, y = to_px(*f1)
        page.mouse.dblclick(x, y + 8)
        page.wait_for_timeout(1000)
        z3 = page.evaluate("window.__solarMap.map.getZoom()")
        check(z3 > z2, f"a second double-click on the framed site goes one step closer ({z2:.2f} -> {z3:.2f})")
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

        # double-click a mapped solar plant (OSM outline): zoom in, no district panel
        part = page.evaluate("""(() => { const o = [...window.__solarMap.solarMarkers.values()]
            .filter((o) => o.row.kind === 'plant' && o.row.pos === 'o').sort((a, b) => (b.row.m2 || 0) - (a.row.m2 || 0))[0];
            return [o.row.lat, o.row.lon]; })()""")
        page.evaluate(f"window.__solarMap.map.setView([{part[0]}, {part[1]}], 10, {{animate:false}})")
        page.wait_for_timeout(400)
        x, y = to_px(*part)
        page.mouse.dblclick(x + 30, y + 30)               # beside the plant: still the district view
        page.wait_for_timeout(300)
        page.keyboard.press("Escape")
        page.evaluate(f"window.__solarMap.map.setView([{part[0]}, {part[1]}], 12, {{animate:false}})")
        page.wait_for_timeout(400)
        x, y = to_px(*part)
        page.mouse.dblclick(x, y)
        page.wait_for_timeout(1500)
        check(page.evaluate("window.__solarMap.map.getZoom()") > 12 and page.evaluate("window.__solarMap.state.dview") is None
              and page.locator("#sheet").is_hidden(), "double-click on a mapped solar plant zooms in to it, not out to the district")
        page.evaluate("window.__solarMap.map.fitBounds([[17.75, 81.35], [22.6, 87.55]], {animate:false})")
        page.wait_for_timeout(300)
        page.wait_for_timeout(300)
        check(page.locator("#sheet").is_hidden() and page.evaluate("window.__solarMap.state.dview") is None, "Esc closes the panel and clears the district")
        page.locator("#t-state").click()
        page.wait_for_timeout(500)
        check(page.locator("#sh-title").inner_text() == "Odisha", "the chart button opens the Odisha totals")
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

        # click a spot near Cuttack: its coordinates (and the analysis menu), no panel
        page.evaluate("window.__solarMap.map.setView([20.46, 85.88], 11, {animate:false})")
        page.wait_for_timeout(400)
        x, y = to_px(20.4625, 85.883)
        page.mouse.click(x, y)
        page.wait_for_timeout(900)
        coord = page.locator(".pick .coord code").inner_text()
        lat_s, lon_s = (float(v) for v in coord.split(","))
        check(page.locator("#sheet").is_hidden() and abs(lat_s - 20.4625) < 0.002 and abs(lon_s - 85.883) < 0.002
              and all(len(v.strip().split(".")[1]) == 6 for v in coord.split(",")), f"click shows the spot's coordinates ({coord}), no panel")
        check("Cuttack district" in page.locator(".pick .pc").inner_text() and "N" in page.locator(".pick .pc").inner_text(),
              "pin popup names the district and gives degrees-minutes-seconds")
        page.locator("#pk-copy").click()
        page.wait_for_timeout(300)
        try:
            clip = page.evaluate("navigator.clipboard.readText()")
        except Exception:  # noqa: BLE001  (no clipboard in this browser: the fallback selects the text)
            clip = None
        check(clip == coord or "Selected" in page.locator("#toast").inner_text(), f"Copy puts the coordinates on the clipboard ({clip!r})")
        check(page.locator(".pick .go").count() == 2, "pin menu offers two analyses")
        page.screenshot(path=str(out / "05_click.png"))

        page.locator(".pick .go.rooftop").click()
        page.wait_for_timeout(1500)
        body = page.locator("#sh-body").inner_text()
        check("home-size roofs" in body and "A typical home here" in body, "rooftop analysis shows homes and a typical system")
        check(page.locator(".leaflet-analysis-pane path").count() > 20, "rooftop cells drawn on the map")
        page.screenshot(path=str(out / "06_rooftop.png"))
        check("Greenhouses and farm sheds" in body, "rooftop panel says long greenhouse / farm-shed shapes are left off")

        # hide a large roof as a greenhouse: only on the satellite view and with a name; download; undo
        n_big = page.evaluate("window.__solarMap.state.result.big.length")
        roof = page.evaluate("(() => { const b = window.__solarMap.state.result.big[0]; return [b.lat, b.lon, b.a]; })()")
        x, y = to_px(roof[0], roof[1])
        page.mouse.click(x, y)
        page.wait_for_timeout(500)
        check(page.locator(".hide-roof").count() == 1 and page.locator(".hide-roof .hr-sat").count() == 1,
              "clicking a roof dot opens the hide popup, asking for the satellite view first")
        page.locator('.hide-roof [data-reason="greenhouse"]').click()
        page.wait_for_timeout(300)
        check(page.evaluate("window.__solarMap.hiddenRoofs().length") == 0 and "satellite" in page.locator("#toast").inner_text(),
              "a roof cannot be hidden on the street map")
        page.locator(".hide-roof .hr-sat").click()
        page.locator(".hide-roof .hr-who").fill("TEST")
        page.screenshot(path=str(out / "06b_hide_roof.png"))
        page.locator('.hide-roof [data-reason="greenhouse"]').click()
        page.wait_for_timeout(800)
        left = page.evaluate("window.__solarMap.state.result.big.map((b) => [b.lat, b.lon, b.a])")
        # (the click may land on a smaller roof drawn over the big one: check the roof that was actually hidden)
        gone = page.evaluate("(() => { const h = window.__solarMap.hiddenRoofs()[0]; return h ? [h.lat, h.lon, h.area_in_meters] : null; })()")
        check(gone is not None and len(left) == n_big - 1 and gone not in left,
              f"the hidden roof leaves the map and the list ({n_big} -> {len(left)})")
        check("You hid 1 roof" in page.locator("#sh-body").inner_text(), "the panel offers the hidden-roof file")
        with page.expect_download() as dl:
            page.locator('[data-hr="dl"]').click()
        tmp = out / "roof_exclusions_check.csv"
        tmp.write_text(Path(dl.value.path()).read_text(encoding="utf-8"), encoding="utf-8")
        try:
            ex = model.read_roof_exclusions(tmp)
            check(len(ex) == 1 and ex.loc[0, "reason"] == "greenhouse" and ex.loc[0, "checker"] == "TEST"
                  and ex.loc[0, "imagery"] == "Esri World Imagery",
                  "downloaded roof_exclusions.csv passes app/model.py's checks (one greenhouse row)")
            b_ = model.load_data()["big_roofs"]
            keys = set(model.roof_key(b_["district"], b_["lat"], b_["lon"], b_["area_in_meters"]))
            check(ex.loc[0, "key"] in keys, "the hidden roof matches a row of app/data/big_roofs.csv")
        except ValueError as e:
            check(False, f"downloaded roof_exclusions.csv passes app/model.py's checks ({e})")
        page.locator('[data-hr="undo"]').click()
        page.wait_for_timeout(800)
        check(page.evaluate("window.__solarMap.state.result.big.length") == n_big and page.locator('[data-hr="dl"]').count() == 0,
              "undo brings the roof back")
        page.evaluate("document.querySelector('[data-base=\"map\"]').click()")

        page.locator(".tabs button.farm").click()
        page.wait_for_timeout(1500)
        body = page.locator("#sh-body").inner_text()
        check("kWh" in body and ("MW of solar farm" in body or "patches pass" in body), "solar farm analysis shows MW and kWh")
        page.screenshot(path=str(out / "07_farm.png"))

        # an area where open land passes the default screening (with the 10 % cropland cap): Jharsuguda, larger radius.
        # (The Bargarh / Balangir plains used before are farmland: every patch there is now dropped for cropland.)
        page.keyboard.press("Escape")
        page.evaluate("window.__solarMap.map.setView([21.70, 83.96], 10, {animate:false})")
        page.wait_for_timeout(400)
        x, y = to_px(21.70, 83.96)
        page.mouse.click(x, y)
        page.wait_for_timeout(800)
        page.evaluate("(() => { const r = document.querySelector('#pk-r'); r.value = 15; r.dispatchEvent(new Event('input')); })()")
        page.locator(".pick .go.farm").click()
        page.wait_for_timeout(1800)
        page.screenshot(path=str(out / "08_farm_rich.png"))
        body = page.locator("#sh-body").inner_text()
        check("MW of solar farm" in body, "farm-rich circle finds passing land")
        drawn = page.evaluate("""(() => { let boxes = 0, shapes = 0;
            window.__solarMap.map.eachLayer((l) => {
              if (l instanceof L.Rectangle) boxes += 1;
              else if (l instanceof L.Polygon && ["#4cd18a", "#c39bff"].includes(l.options.color)) shapes += 1; });
            return { boxes, shapes }; })()""")
        check(drawn["boxes"] == 0 and drawn["shapes"] > 0,
              f"farm sites drawn as their own outlines, never as boxes ({drawn['shapes']} outlines, {drawn['boxes']} boxes)")
        check("cropland" in body and "Ownership is marked only where OpenStreetMap tags it" in body,
              "farm panel states the cropland rule and where ownership comes from")

        # click a farm site: zoom in, popup with its coordinates and "Custom solar area"
        f0 = page.evaluate("(() => { const f = window.__solarMap.state.result.farms[0]; return [f.lat, f.lon]; })()")
        z0 = page.evaluate("window.__solarMap.map.getZoom()")
        x, y = to_px(f0[0], f0[1])
        page.mouse.click(x, y)
        page.wait_for_timeout(2200)
        check(page.evaluate("window.__solarMap.map.getZoom()") > z0 and page.locator("[data-custom]").count() == 1
              and page.locator(".pick .coord code").count() == 1, "clicking a farm site zooms in and offers Custom solar area")
        page.locator("[data-custom]").click()
        page.wait_for_timeout(500)
        check(page.locator("#sh-title").inner_text() == "Custom solar area" and page.evaluate("!!window.__solarMap.state.draw"),
              "Custom solar area turns the drawing tool on")

        def tap(px_, py_):
            page.mouse.click(px_, py_)
            page.wait_for_timeout(350)
        n_shapes = "window.__solarMap.state.custom.shapes.length"
        tap(250, 260); tap(400, 380)                       # rectangle 1
        tap(450, 260); tap(600, 380)                       # rectangle 2, the tool is still on
        check(page.evaluate(n_shapes) == 2 and page.evaluate("!!window.__solarMap.state.draw"), "two rectangles drawn, the tool stays on")
        tap(300, 300); tap(520, 420)                       # overlaps both: refused
        check(page.evaluate(n_shapes) == 2 and "overlaps" in page.locator("#toast").inner_text(), "an overlapping rectangle is refused with a warning")
        page.locator('[data-tool="free"]').click()
        page.wait_for_timeout(200)
        tap(250, 460); tap(400, 440); tap(430, 560); tap(270, 590); tap(250, 460)   # free shape, closed on its first corner
        check(page.evaluate(n_shapes) == 3, "a free-form shape is drawn and closed")
        shapes = page.evaluate("window.__solarMap.state.custom.shapes.map((s) => ({ring: s.ring, m2: s.area_m2, kwp: s.kwp, kwh: s.kwh_year, panel: s.panel_m2, d: s.district}))")
        from pyproj import Geod
        geod = Geod(ellps="WGS84")
        worst = max(abs(abs(geod.polygon_area_perimeter([q[1] for q in sh["ring"]], [q[0] for q in sh["ring"]])[0]) - sh["m2"]) / sh["m2"] for sh in shapes)
        check(worst < 0.005, f"shape areas match the WGS84 geodesic area (worst {worst:.3%})")
        body = page.locator("#sh-body").inner_text()
        tot_m2 = sum(sh["m2"] for sh in shapes)
        check("a year" in body and "solar panel area" in body and "total land drawn" in body and f"{round(tot_m2):,}".replace(",", "") in body.replace(",", ""),
              "panel shows total land, panel area and yearly electricity")
        page.screenshot(path=str(out / "08b_custom_area.png"))
        page.evaluate("window.__solarMap.map.setZoom(12, {animate:false})")
        page.wait_for_timeout(300)
        page.mouse.move(300, 300)
        page.mouse.wheel(0, 800)
        page.wait_for_timeout(700)
        check(page.evaluate("window.__solarMap.map.getZoom()") >= 12 and "zoom out further" in page.locator("#toast").inner_text(),
              "zooming out is limited while drawing, with a warning")
        page.locator('[data-cu="done"]').click()
        page.wait_for_timeout(300)
        check(not page.evaluate("!!window.__solarMap.state.draw") and page.evaluate("window.__solarMap.map.getMinZoom()") == 6
              and page.evaluate(n_shapes) == 3 and "Draw more shapes" in page.locator("#sh-body").inner_text(),
              "Done leaves the tool, lifts the zoom limit and keeps the shapes and totals")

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

        # only one panel at a time on the right
        page.locator("#t-state").click()
        page.wait_for_timeout(400)
        page.locator("#t-layers").click()
        page.wait_for_timeout(300)
        check(page.locator("#layers").is_visible() and page.locator("#sheet").is_hidden(), "opening Layers closes the Odisha panel")
        page.locator("#t-about").click()
        page.wait_for_timeout(400)
        check(page.locator("#layers").is_hidden() and page.locator("#sh-title").inner_text() == "What this map shows", "opening About closes Layers")
        page.keyboard.press("Escape")
        page.evaluate("window.__solarMap.map.fitBounds([[17.75, 81.35], [22.6, 87.55]], {animate:false})")
        page.wait_for_timeout(300)
        x, y = to_px(20.9, 84.9)
        page.mouse.dblclick(x, y)
        page.wait_for_timeout(1500)
        page.locator("#t-layers").click()
        page.wait_for_timeout(300)
        check(page.locator("#layers").is_visible() and page.locator("#sheet").is_hidden() and page.evaluate("!!window.__solarMap.state.dview"),
              "Layers tucks the district panel away without losing it")
        page.locator("#t-layers").click()
        page.wait_for_timeout(300)
        check(page.locator("#layers").is_hidden() and page.locator("#sheet").is_visible() and page.locator("#sh-kicker").text_content() == "District · all solar",
              "closing Layers brings the district panel back")
        page.keyboard.press("Escape")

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
        m.locator("#sh-close").tap()
        m.wait_for_timeout(400)
        # a spot on open district ground: at state zoom on a phone, solar icons cover some spots, and a double-tap on a solar
        # farm zooms in to it instead (checked on the desktop page)
        mx, my = m.evaluate("""(() => {
          for (const [la, lo] of [[20.3, 84.1], [19.9, 83.4], [21.5, 85.6], [20.6, 84.5]]) {
            const p = window.__solarMap.map.latLngToContainerPoint([la, lo]), el = document.elementFromPoint(p.x, p.y);
            if (el && el.closest('.leaflet-districts-pane')) return [p.x, p.y];
          } return null; })()""")
        m.touchscreen.tap(mx, my)
        m.wait_for_timeout(90)
        m.touchscreen.tap(mx, my)
        m.wait_for_timeout(3000)
        check(m.locator("#sheet").is_visible() and m.locator("#sh-kicker").text_content() == "District · all solar", "mobile: double-tap opens the district panel")
        m.screenshot(path=str(out / "14_mobile_district.png"))
        b.close()
    srv.shutdown()
    check(not errors, "no JavaScript errors" + ("" if not errors else ": " + " | ".join(errors[:5])))
    print(f"\n{len(fails)} failed" if fails else "\nall checks passed")
    return 1 if fails else 0


if __name__ == "__main__":
    import tempfile
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "odisha_site_check"))
