"""Package the design variations for sharing.

Writes two things into dist/:
  odisha-solar-designs.html  ONE self-contained file: gallery + all variations, with the shared scripts,
                             photos and thumbnails inlined (only Google Fonts load from the web; offline it
                             falls back to system fonts). Send this single file and it just works.
  odisha-solar-designs.zip   the designs/ folder as-is (open index.html after unzipping).
"""
import base64
import html
import json
import mimetypes
import pathlib
import re
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
DES = ROOT / "designs"
DIST = ROOT / "dist"
DIST.mkdir(exist_ok=True)


def data_uri(path: pathlib.Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def inline_page(text: str) -> str:
    # shared scripts -> inline
    def script(m):
        js = (DES / m.group(1)).read_text(encoding="utf-8").replace("</script", "<\\/script")
        return f"<script>{js}</script>"
    text = re.sub(r'<script\s+src="(shared/[^"]+\.js)"\s*>\s*</script>', script, text)
    # shared images in src=, url(), href= -> data URIs
    text = re.sub(r'(["\'(])(shared/[^"\')]+\.(?:jpg|jpeg|png|svg|webp))(["\')])',
                  lambda m: m.group(1) + data_uri(DES / m.group(2)) + m.group(3), text)
    # "All designs" links -> back to the gallery inside the bundle
    text = re.sub(r'href="(?:\./)?index\.html"', 'href="#" onclick="parent.showGallery();return false;"', text)
    leftovers = re.findall(r'(?:src|href)="(?!https?:|data:|#|javascript:|mailto:)([^"]+)"', text)
    if leftovers:
        print("  warning: unresolved local references:", sorted(set(leftovers))[:5])
    return text


pages = sorted(DES.glob("[0-9][0-9]-*.html"))
entries = []
for p in pages:
    raw = p.read_text(encoding="utf-8")
    title = re.search(r"<title>(.*?)</title>", raw, re.S)
    name = (title.group(1).split("·")[-1].strip() if title else p.stem)
    thumb = DES / "thumbs" / f"{p.stem}.jpg"
    entries.append({"id": p.stem, "num": p.stem[:2], "name": name,
                    "thumb": data_uri(thumb) if thumb.exists() else "",
                    "doc": inline_page(raw)})
    print("bundled", p.name)

bundle = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Odisha Rooftop Solar · {len(entries)} design variations</title>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;800&display=swap" rel="stylesheet">
<style>
:root {{ --ink:#1d2b1f; --soft:#4a5a4c; --green:#2f6b3a; --gold:#a87400; --bg:#f6f8f2; --line:#dfe6d8; }}
* {{ box-sizing:border-box; }} html,body {{ margin:0; height:100%; }}
body {{ font-family: Manrope, system-ui, sans-serif; color:var(--ink); background:var(--bg); }}
#gallery .wrap {{ max-width:1200px; margin:0 auto; padding:40px 20px 60px; }}
h1 {{ font-size:clamp(26px,4vw,42px); margin:0 0 8px; }} h1 span {{ color:var(--green); }}
.lead {{ color:var(--soft); max-width:760px; line-height:1.55; margin:0 0 26px; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:18px; }}
button.card {{ all:unset; cursor:pointer; display:block; background:#fff; border:1px solid var(--line); border-radius:16px; overflow:hidden; transition:transform .15s, box-shadow .15s; }}
button.card:hover, button.card:focus-visible {{ transform:translateY(-3px); box-shadow:0 12px 30px rgba(29,43,31,.12); }}
.thumb {{ aspect-ratio:16/10; background:#e9efe3 center top/cover no-repeat; border-bottom:1px solid var(--line); }}
.meta {{ padding:14px 16px; }} .num {{ font-size:12px; font-weight:800; color:var(--gold); letter-spacing:1px; }}
.name {{ font-size:18px; font-weight:800; margin-top:2px; }}
.note {{ margin-top:28px; font-size:13px; color:var(--soft); line-height:1.55; }}
#viewer {{ display:none; position:fixed; inset:0; flex-direction:column; background:#fff; }}
#viewer.on {{ display:flex; }}
.bar {{ display:flex; gap:8px; align-items:center; padding:8px 12px; border-bottom:1px solid var(--line); background:var(--bg); overflow-x:auto; }}
.bar button {{ font:inherit; font-size:13px; padding:6px 12px; border-radius:999px; border:1px solid var(--line); background:#fff; color:var(--ink); cursor:pointer; white-space:nowrap; }}
.bar button.active {{ background:var(--green); color:#fff; border-color:var(--green); }}
.bar .back {{ font-weight:800; }}
iframe {{ flex:1; width:100%; border:0; }}
@media (prefers-reduced-motion: reduce) {{ button.card {{ transition:none; }} }}
</style></head><body>
<section id="gallery"><div class="wrap">
<h1>{len(entries)} design variations · <span>Odisha Rooftop Solar</span></h1>
<p class="lead">One file, all designs. Each variation shows the same real, sourced numbers through one shared renderer, so only the visual style changes. Click a card to open it; use the bar at the top to switch.</p>
<div class="grid" id="grid"></div>
<p class="note">Data: Google-Microsoft Open Buildings via VIDA (ODbL), DataMeet Census-2011 districts (CC BY 4.0), NASA POWER, Lok Sabha USQ 1698, Solentra PM Surya Ghar tracker (third-party). Background photo: U.S. Department of Energy, public domain (illustrative, not Odisha). Fonts load from Google Fonts when online.</p>
</div></section>
<section id="viewer"><div class="bar" id="bar"><button class="back" onclick="showGallery()">← All designs</button></div><iframe id="frame" title="Design variation"></iframe></section>
<script>
const DESIGNS = {json.dumps(entries).replace("</", "<\\/")};
const grid = document.getElementById("grid"), bar = document.getElementById("bar"), frame = document.getElementById("frame");
function open_(i) {{
  frame.srcdoc = DESIGNS[i].doc;
  document.getElementById("viewer").classList.add("on"); document.getElementById("gallery").style.display = "none";
  bar.querySelectorAll("button[data-i]").forEach(b => b.classList.toggle("active", +b.dataset.i === i));
  history.replaceState(null, "", "#" + DESIGNS[i].id);
}}
function showGallery() {{
  document.getElementById("viewer").classList.remove("on"); document.getElementById("gallery").style.display = "";
  frame.removeAttribute("srcdoc"); history.replaceState(null, "", "#");
}}
window.showGallery = showGallery;
DESIGNS.forEach((d, i) => {{
  const c = document.createElement("button"); c.className = "card";
  c.innerHTML = `<div class="thumb" style="background-image:url('${{d.thumb}}')"></div><div class="meta"><div class="num">${{d.num}}</div><div class="name">${{d.name}}</div></div>`;
  c.onclick = () => open_(i); grid.appendChild(c);
  const b = document.createElement("button"); b.textContent = d.num + " " + d.name; b.dataset.i = i; b.onclick = () => open_(i); bar.appendChild(b);
}});
const start = DESIGNS.findIndex(d => "#" + d.id === location.hash); if (start >= 0) open_(start);
</script></body></html>"""
out = DIST / "odisha-solar-designs.html"
out.write_text(bundle, encoding="utf-8")
print("wrote", out, round(out.stat().st_size / 1e6, 2), "MB")

z = DIST / "odisha-solar-designs.zip"
with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
    for f in DES.rglob("*"):
        if f.is_file():
            zf.write(f, pathlib.Path("odisha-solar-designs") / f.relative_to(DES))
print("wrote", z, round(z.stat().st_size / 1e6, 2), "MB")
