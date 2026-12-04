# Deploy

## Map website: GitHub Pages (free, already set up)

The map website in `site/` is static (HTML, JS, JSON), so it needs no server. GitHub Pages hosts it free for a public repository:
**https://arnavkotnala.github.io/odisha-solar/**
- `.github/workflows/pages.yml` publishes `site/` on every push to `main` that changes it (or by hand: Actions → *Deploy map website* → Run workflow).
- Only `site/` is published. Nothing in `docs/`, `data/` or `app/` goes online through Pages.
- After changing the app's data or defaults, run `python src/build_site.py`, then `pytest -q` (`tests/test_site_parity.py` fails if
  `site/data/` is stale), then push.
- Pages sometimes takes a minute after the workflow finishes. It never sleeps, so there is no wake-up wait before a demo.
- Map tiles come from tile.openstreetmap.org (OSM tile usage policy: attribution, light use) and the optional satellite view from
  Esri World Imagery (terms not verified for this use, see DATA.md).

# Streamlit app on Render (free plan, optional)

The code is on GitHub: **https://github.com/arnavkotnala/odisha-solar** (branch `main`).
The app has no secrets and no environment variables. Everything Render needs is in `render.yaml` and `Dockerfile`.

## A. You already have the Render service (it deploys from `main`)
Nothing to do. Every push to `main` redeploys automatically (`autoDeploy: true`). Open the service in the Render dashboard and
watch **Events** until the deploy shows *Live* (the Docker build takes a few minutes).

## B. Create the service (first time)
1. Sign in at https://dashboard.render.com with GitHub, and allow Render to read the `odisha-solar` repository.
2. Click **New +** → **Blueprint**.
3. Pick the repository **arnavkotnala/odisha-solar**, branch **main**.
4. Render reads `render.yaml` and shows one web service, **odisha-rooftop-solar** (Docker, free plan). Click **Apply**.
   - Optional, before clicking Apply: for lower latency in India, add `region: singapore` under the service in `render.yaml`,
     push, then create the Blueprint. A service's region cannot be changed after creation.
5. Wait for the first build (about 5 to 10 minutes). The service URL looks like `https://odisha-rooftop-solar-xxxx.onrender.com`.

If you prefer **New + → Web Service** instead of a Blueprint, choose the repo, **Runtime: Docker**, **Instance type: Free**,
**Health check path: `/_stcore/health`**, and leave the build and start commands empty (the Dockerfile has them).

## Check after deploying
- `https://<your-service>.onrender.com/_stcore/health` answers `ok`.
- The app shows 8 tabs. Open **Site analysis**, search "Talcher", press **Analyse this area**: results appear below the map.
- Free instances sleep after about 15 minutes without visitors. The first visit after that takes about a minute to wake up, so
  open the URL a few minutes before a demo.

## Measured before release (4 Dec 2026)
- `pytest -q`: every test passes (see the commit message for the count).
- The deploy-only install (`requirements.txt` only, `app/` and `.streamlit/` only) renders all tabs. Through 30 rounds of random
  slider, district and site-analysis changes, the working set stayed between about 300 and 340 MB, with a peak under 390 MB in
  every run (Render free: 512 MB). This was measured on Windows, so Linux numbers will differ a little.
- In headless Chromium, the map picker's fly-to and marker animations ran at 60 fps (95th-percentile frame 16.8 ms).
