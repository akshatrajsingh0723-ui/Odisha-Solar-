# How to label the validation samples

**What this measures:** of the sites the app lists, what share is really what the app says?
- For roofs: is the outline a real building?
- For farm patches: is it truly open land?

The answers become the precision and the 95% interval shown in the Methods tab and in the pitch. They are only as good as the labels,
so label carefully and honestly. Many "no" answers are a useful finding, not a failure.

Files:
- `roof_sample.csv`: 50 roofs (R01-R50).
- `farm_sample.csv`: 30 patches (F01-F30), drawn from the shipped farm layer.

Do not change the first five columns (`sample_id` to `area_in_meters`), or the first six in the farm file. They identify the draw,
and `tests/test_validation.py` checks them against the seed.

## Rules
1. **Look, don't copy.** Record labels only. Do not save screenshots or imagery into the project, the pitch or the chat.
   This is the team's choice: imagery viewers' terms differ and come with conditions, so keeping no imagery means none of them applies.
   If an image is ever wanted for the pitch, read that viewer's terms first and keep its attribution.
2. **Top-down views only.** Use satellite or aerial imagery. Do not use Street View, photo spheres or other ground-level photos to
   decide a label; Google's Geo Guidelines do not allow creating data from Street View. The report rejects an `imagery` value
   that names Street View, a photo sphere, Mapillary or KartaView.
3. **Label in order, and never skip a row.** Start at R01 (or F01) and go down. The ids follow the random draw, so the first rows
   are themselves a random sample, and a half-finished file still gives a fair interim result. If you cannot decide on a row,
   write `unsure` / `unclear` and move on. Do not leave it for later. The report rejects a labelled row that comes after an unlabelled one.
   Do not save the file sorted or filtered: if you sort it to look at it, sort it back by `sample_id` before saving.
4. **Label blind.** Do not look up the app's "solar mapped in OSM" flag or the site's rank before labelling. The template leaves them out on purpose.
5. **Fill every column for every row you label:**
   - the labels
   - `imagery`: the viewer or layer name, written the same way every time
   - `imagery_date`: `YYYY-MM-DD`, `YYYY-MM` or `YYYY` as the viewer shows it, year first (never day-month), or `unknown`.
     The report rejects dates that cannot exist (such as `2024-31-03`) or lie in the future.
   - `checker`: your initials, not your full name, because the file is shared
6. If you cannot decide, use `unsure` or `unclear`; that is a valid answer. "Unsure" counts as **not correct** in the precision,
   so it never inflates the result.
7. Use `notes` for anything that explains a label. Short, consistent words help; for example:
   - `merged`: the outline covers several separate buildings
   - `partial`: the outline covers only part of a building
   - `under_construction`
   - `ground_solar`: panels on the ground, not on a roof
   - `cloud`, `shadow`, `low_res`

## Labelling on the project's map (Review mode)
The map website has a **Review** button (pencil, top right). It opens the satellite view and a panel with three tabs:
- **Label roofs / Label farm land:** goes through `roof_sample.csv` / `farm_sample.csv` in order. It flies to each row and draws a
  dashed ring the size of the outline. It shows only the allowed values for each label and hides the mapped OSM solar while you
  label (rule 4). Rows must be done in order (rule 3). **Download** gives the whole file in the exact column order, with the id
  columns unchanged. Put it in `docs/validation/` in place of the old file, then run the report.
- **Fix plants:** moves a solar plant marker that sits beside its panels, draws a better outline, marks a feature that is not solar,
  or adds one that OpenStreetMap is missing. **Download** gives rows for `data/corrections/solar_corrections.csv`. Then run
  `python src/solar_positions.py` and `python src/build_site.py`, and check with `pytest -q`.
- The page keeps your work in this browser only (localStorage) until you download it. It sends nothing anywhere and stores no imagery.
- The satellite layer is Esri World Imagery. It shows **no capture date**, so write `unknown` unless another viewer shows the date
  for the same spot. Esri's terms for this use are not verified yet (DATA.md). Rule 1 still applies: look, don't copy.
- Esri's sharpness varies across rural Odisha. Where the roof is a blur at the closest zoom, the right label is `unsure` / `unclear`,
  or check the same spot in a viewer with sharper imagery and write that viewer in `imagery`.

## Opening a site
Type the `lat, lon` pair from the row into the viewer's search box (for example `20.253887, 86.612754`).
For a Google Maps link, use `https://www.google.com/maps/search/?api=1&query=LAT,LON`, switch to satellite view and stay there
(do not drop into Street View).
Pick a viewer that shows the capture date where you can, such as Google Earth Pro (date in the status bar) or a historical imagery tool.
Note what the viewer actually shows. If it shows no date, write `unknown`.

## Roof labels (`roof_sample.csv`)
The point is the **centre of the footprint's outline box**. The row's `area_in_meters` tells you how big the outline is: 500 m² is about
22 m × 22 m.

| Column | Values | Meaning |
|---|---|---|
| `label_is_building` | `yes` | A real roofed building (or a group of touching buildings) is at the point, roughly the listed size |
| | `no` | No building: field, water, road, bare ground, tree canopy, shadow, a ground-mounted solar array, an empty plot |
| | `unsure` | Cannot tell (cloud, blur, very old or low-resolution imagery) |
| `label_roof_type` | `rcc_flat` | Flat concrete roof (often light grey, sometimes with water tanks or stair rooms) |
| | `metal_sheet` | Corrugated or flat metal / asbestos-cement sheets (often a pitched or barrel shape, very bright or blue-grey) |
| | `tile` | Clay or concrete tiles (reddish-brown, textured, pitched) |
| | `thatch` | Thatch or other plant material |
| | `greenhouse` | Greenhouse, polyhouse or shade-net house: plastic film or net over a frame (translucent, whitish or dark green, often long tunnels in rows). Not a roof that can take panels. Label `label_is_building` `yes` |
| | `unclear` | Cannot tell, or not a building |
| `label_panels_visible` | `yes` | Solar panels (dark rectangles in rows) are visible **on this roof** |
| | `no` | Roof visible and no panels |
| | `unclear` | Cannot see well enough |

Panels seen on a roof that the app does **not** flag as solar mapped in OSM give a rough estimate of how often "no solar mapped" hides
real panels on the large-roof list. It is probably an underestimate: panels installed after the imagery date cannot show, and
`unclear` counts as no. This is one more reason to record `imagery_date` carefully. The report works the share out by itself, so you
do not need to know the flag.

## Farm patch labels (`farm_sample.csv`)
The point is the patch centroid. `area_ha` is its size (1 ha = 100 m × 100 m).

| Column | Values | Meaning |
|---|---|---|
| `label_open_land` | `yes` | Mostly open land without trees, water or buildings around the point |
| | `no` | Mostly not open: farmed fields, forest, water, houses, mining |
| | `unsure` | Cannot tell |
| `label_current_use` | `crop`, `grazing`, `scrub`, `bare`, `water`, `built`, `forest`, `other` | The main use you can see. Use `other` (with a note) for mines, quarries, plantations, etc. |
| `label_access_visible` | `yes` / `no` / `unclear` | A road or track reaches the patch |

Imagery cannot show ownership, grazing rights, legal forest status or Fifth Schedule status. Do not guess them; note anything striking in `notes`.

## Editing the CSV safely
Excel changes values when it saves a CSV: `2024-03` becomes `Mar-24`, and `2024-03-15` becomes a local date format.
- Either edit the file in a text editor, VS Code, or Google Sheets / LibreOffice with the date column set to **Text**.
- Or, in Excel, set the `imagery_date` column to Text **before** typing, and type dates as `2024-03`.
- Save as **UTF-8**. In Excel use Save As > **CSV UTF-8 (Comma delimited)**, not plain "CSV (Comma delimited)", which breaks
  characters such as ², – and Odia script. The report refuses a file that is not UTF-8. If unsure, keep notes in plain ASCII (write `m2`).

The report rejects badly formatted dates instead of guessing. It stops and lists every problem, so a wrong value is caught, not hidden.

## After labelling
```bash
python src/sample_validation.py check     # still the seed-2026 draw?
python src/validation_report.py           # writes app/data/validation_summary.json and prints the precision
pytest -q
python tools/team_handoff.py check C
```
Optional but valuable: a second person re-labels about 10 roofs without seeing the first labels. Agreement between the two shows how
reliable the labels are. Note the result in `docs/handoff/C_notes.md`.
