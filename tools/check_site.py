"""Browser check of the map website (site/): hover, click, double-click, both analyses, search, theme, console errors.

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


def serve() -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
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
        check(page.locator(".plant-ic").count() > 50, "solar plant icons drawn")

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

        # light theme
        page.locator("#t-theme").click()
        page.wait_for_timeout(400)
        check(page.evaluate("document.documentElement.dataset.theme") == "light", "theme toggles to light")
        page.screenshot(path=str(out / "10_light.png"))
        page.locator("#t-theme").click()

        # small screen
        m = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        m.on("pageerror", lambda e: errors.append(f"mobile pageerror: {e}"))
        m.goto(f"http://127.0.0.1:{port}/index.html")
        m.wait_for_selector("#loader.done", timeout=30000)
        m.locator("#t-state").tap()
        m.wait_for_timeout(600)
        check(m.locator("#sheet").is_visible(), "mobile: state button opens the panel")
        m.screenshot(path=str(out / "11_mobile.png"))
        b.close()
    srv.shutdown()
    check(not errors, "no JavaScript errors" + ("" if not errors else ": " + " | ".join(errors[:5])))
    print(f"\n{len(fails)} failed" if fails else "\nall checks passed")
    return 1 if fails else 0


if __name__ == "__main__":
    import tempfile
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "odisha_site_check"))
