# ExoNeural — Production Deployment Guide (Vercel + Render)

## 1. Architecture Overview

```text
Browser
  │
  ▼
Vercel (React 19 + Vite 7 + Three.js / R3F)
  │  HTTPS (VITE_API_BASE_URL)
  ▼
Render Web Service (Python + Gunicorn + Flask)
  ├── /var/data/exoneural (Render Persistent Disk)
  │     ├── exoneural_jobs.db   (SQLite WAL mode: jobs, results, archive snapshots)
  │     ├── job_outputs/        (BLS, Phase 5.2 vetting & TPF diagnostic PNGs)
  │     ├── uploads/            (Uploaded FITS files, max 50 MB)
  │     ├── raw/                (Cached NASA MAST FITS downloads)
  │     └── metadata/           (MAST lookup cache)
  ├── LightGBM + Scaler + Imputer (.pkl artifacts in web/backend/)
  ├── BLS + Phase 5.2 Vetting (experiments/raw_lightcurve/src/)
  ├── NASA MAST (astroquery)
  └── NASA Exoplanet Archive TAP & Science Catalog Media
```

---

## 2. Files Created or Modified

### Backend (`web/backend/` & root)
- `render.yaml` *(created)* — Render Blueprint defining the `exoneural-api` Python web service, persistent disk mount, health check, and environment variables.
- `web/backend/app.py` *(modified)* — Production `FLASK_DEBUG` guard, `STORAGE_DIR` / `UPLOADS_DIR` support, sanitized `CORS_ORIGINS` + optional `CORS_ORIGIN_REGEX` (no wildcard in production), `PORT` binding fallback, and upload path traversal guard.
- `web/backend/lightcurve_service.py` *(modified)* — Added `STORAGE_DIR` / `EXONEURAL_STORAGE_DIR` support for SQLite DB, `job_outputs`, `raw`, and `metadata` directories; enabled SQLite `WAL` mode and `30s` busy timeout; configurable `LC_MAX_WORKERS`.
- `web/backend/requirements.txt` *(modified)* — Updated pinned versions to Python 3.11–3.13 compatible ranges (`numpy>=1.26.0`, `pandas>=2.1.0`, `scikit-learn>=1.5.0`, `Flask>=3.0.0`, `gunicorn>=21.2.0`, `astropy>=6.0.0`, `astroquery>=0.4.7`, `lightgbm>=4.0.0`, `scipy>=1.11.0`, `matplotlib>=3.8.0`).
- `web/backend/Procfile` *(modified)* — Replaced Flask dev server (`python app.py`) with production Gunicorn `gthread` command bound to `$PORT`.
- `web/backend/.env.example` *(created)* — Documented backend environment variables for local development and Render.

### Frontend (`web/exoneural/`)
- `web/exoneural/src/config/api.ts` *(created)* — Centralized API configuration reading `VITE_API_BASE_URL` (with `VITE_API_URL` fallback, dev-only `localhost:5000` fallback, and no `localhost` fallback in production).
- `web/exoneural/src/App.tsx` *(modified)* — Switched to `src/config/api.ts` and increased initial jobs fetch timeout to `20000 ms` to handle Render cold starts gracefully.
- `web/exoneural/src/components/RawLightCurveAnalyzer.tsx` *(modified)* — Updated connection error messaging to avoid hardcoded `port 5000` instructions in production and surface missing `VITE_API_BASE_URL` clearly.
- `web/exoneural/vercel.json` *(created)* — Vite framework config and SPA rewrite (`/(.*) -> /index.html`).
- `web/exoneural/vitest.config.ts` *(modified)* — Scoped test discovery to `src/**/*.{test,spec}.{ts,tsx}` so `.agent/skills` test files are excluded.
- `web/exoneural/.env.example`, `.env.development.example`, `.env.production.example` *(created)* — Documented frontend environment variables.
- `web/exoneural/.gitignore` & `.gitignore` *(modified)* — Ignored `.env` / `.env.*.local` / `uploads/` / `job_outputs/` while allowing `.env*.example`.

---

## 3. Render Setup Instructions (Backend)

| Setting | Exact Value |
| :--- | :--- |
| **Service Type** | Web Service |
| **Runtime** | Python 3 (`PYTHON_VERSION=3.12.8`) |
| **Root Directory** | `web/backend` |
| **Build Command** | `pip install --upgrade pip && pip install -r requirements.txt` |
| **Start Command** | `gunicorn --bind 0.0.0.0:$PORT --worker-class gthread --workers 1 --threads 4 --timeout 180 --graceful-timeout 30 --access-logfile - --error-logfile - app:app` |
| **Health Check Path** | `/health` |
| **Plan** | **Starter** (or higher) — required for Persistent Disk support |

> **Why `--workers 1 --threads 4 --worker-class gthread`?**
> `LightCurveJobManager` runs an in-process `ThreadPoolExecutor` and marks orphaned `PENDING`/`RUNNING` SQLite jobs as `FAILED` on startup. Multiple Gunicorn worker processes would duplicate the ML model in RAM, contend on SQLite writes, and risk marking another worker's active job as `FAILED`. A single `gthread` worker with 4 threads + SQLite WAL mode avoids these issues while staying within Render Starter memory limits.

### Persistent Disk Configuration (Render)
Render's default container filesystem is **ephemeral** (wiped on every redeploy or restart). To preserve Analysis History (`exoneural_jobs.db`), diagnostic PNGs (`job_outputs/`), uploaded FITS files (`uploads/`), and cached MAST downloads (`raw/`):
- **Disk Name:** `exoneural-data`
- **Mount Path:** `/var/data/exoneural`
- **Size:** `2 GB` (minimum recommended)
- **Environment Variable:** `STORAGE_DIR=/var/data/exoneural`

*(Note: Persistent Disks are not included on Render's Free plan. If you deploy on the Free plan without a disk, SQLite history and diagnostic PNGs will be lost whenever the instance spins down or redeploys.)*

---

## 4. Vercel Setup Instructions (Frontend)

| Setting | Exact Value |
| :--- | :--- |
| **Framework Preset** | Vite |
| **Root Directory** | `web/exoneural` |
| **Build Command** | `npm run build` |
| **Output Directory** | `dist` |
| **Install Command** | `npm ci` (or `npm install`) |

`web/exoneural/vercel.json` is already configured for SPA routing rewrites.

---

## 5. Required Environment Variables

### Render (Backend)
| Variable | Value / Example | Required | Notes |
| :--- | :--- | :--- | :--- |
| `PYTHON_VERSION` | `3.12.8` | Yes | Ensures prebuilt wheels for Astropy/SciPy/LightGBM |
| `FLASK_ENV` | `production` | Yes | Disables Flask debug mode |
| `FLASK_DEBUG` | `False` | Yes | Explicit production guard |
| `STORAGE_DIR` | `/var/data/exoneural` | Yes (with Disk) | Stores SQLite DB, plots, uploads, MAST cache |
| `SECRET_KEY` | *(auto-generated)* | Yes | Strong random secret |
| `JWT_SECRET_KEY` | *(auto-generated)* | Yes | Strong random secret |
| `CORS_ORIGINS` | `https://<your-vercel-domain>.vercel.app` | Yes | **Fill in after Vercel deploy** (no trailing slash, no `*`) |
| `CORS_ORIGIN_REGEX` | `^https://exoneural-[a-z0-9-]+\.vercel\.app$` | Optional | Only if you need Vercel preview deployments |
| `MAX_UPLOAD_MB` | `50` | Optional | Preserves 50 MB FITS upload limit |
| `LC_MAX_WORKERS` | `2` | Optional | Concurrent light-curve analysis threads |
| `RATE_LIMIT_PER_MINUTE` | `60` | Optional | API rate limit |

### Vercel (Frontend)
| Variable | Value / Example | Required | Notes |
| :--- | :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `https://<your-render-service>.onrender.com` | Yes | **Fill in after Render deploy** (HTTPS, no trailing slash) |
| `VITE_API_TIMEOUT` | `30000` | Optional | Request timeout in ms |

---

## 6. Deployment Order

1. **Initialize Git & Push to GitHub** (if not already a Git repo: `git init`, commit, push to GitHub).
2. **Create the Render Backend Service** using `render.yaml` (or manually with the settings in Section 3).
3. **Configure Render Environment Variables & Persistent Disk** (`/var/data/exoneural`, `STORAGE_DIR=/var/data/exoneural`, `FLASK_ENV=production`, `SECRET_KEY`, `JWT_SECRET_KEY`).
4. **Deploy the Backend** on Render.
5. **Verify Backend Health:** Open `https://<your-render-service>.onrender.com/health` and confirm HTTP 200 with `"status": "healthy"` and `"model_loaded": true`.
6. **Copy the Render Backend URL** (e.g. `https://exoneural-api.onrender.com`).
7. **Configure `VITE_API_BASE_URL` in Vercel** (Project Settings → Environment Variables) using the Render URL.
8. **Deploy the Vercel Frontend** (Root Directory: `web/exoneural`).
9. **Configure the Vercel Domain in Render CORS:** Set `CORS_ORIGINS=https://<your-vercel-domain>.vercel.app` in Render and redeploy/restart the Render service.
10. **Run the Post-Deployment Testing Checklist** below.

---

## 7. Post-Deployment Testing Checklist (Pending Manual Verification After Deploy)

- [ ] `GET https://<render-url>/health` returns `200 OK` with `"model_loaded": true`.
- [ ] Frontend loads on `https://<vercel-url>` with no console errors and 3D GalaxyMap WebGL renders properly.
- [ ] Direct navigation / page refresh on `#map`, `#analysis`, `#logbook`, `#team`, and subpaths works without 404.
- [ ] Tabular KOI prediction (`POST /predict`) returns classification and probabilities.
- [ ] Raw Light-Curve analysis for a Kepler KIC ID (e.g. `11446443`) completes, shows BLS + Phase 5.2 vetting + NASA Archive match, and loads diagnostic PNGs (`/api/lightcurve/plots/<job_id>/...`).
- [ ] FITS file upload (`POST /api/lightcurve/analyze` multipart/form-data, up to 50 MB) succeeds and rejects invalid/oversized files.
- [ ] Analysis History (`GET /api/lightcurve/jobs`) lists completed runs, opening an existing run works, and deleting a run (`DELETE /api/lightcurve/jobs/<job_id>`) removes it.
- [ ] NASA catalog media (`GET /api/catalog/media/<planet_name>`) returns media metadata in GalaxyMap / PlanetAnalysis.
- [ ] **Persistence check:** Trigger a manual Render redeploy/restart and verify previously completed jobs and diagnostic PNGs are still present.

---

## 8. Known Limitations & Risks

1. **Render Free Tier Ephemeral Storage:** Render Persistent Disks require at least the **Starter** paid plan. On Free tier, SQLite history and diagnostic PNGs will not survive restarts/redeploys.
2. **SQLite Concurrency:** SQLite in WAL mode with 1 Gunicorn `gthread` worker is safe for moderate traffic, but cannot scale to multiple horizontal Render instances or multi-worker Gunicorn without migrating `analysis_jobs` to **PostgreSQL** and `job_outputs/`/`uploads/` to object storage (e.g. S3/R2).
3. **Long-Running NASA MAST Downloads:** Uncached MAST FITS downloads + BLS + Phase 5.2 vetting run asynchronously in `ThreadPoolExecutor` (so HTTP requests return `202 Accepted` immediately and do not hit Gunicorn's 180s request timeout), but a Render instance restart mid-job will mark in-flight jobs as `FAILED` (`Server restarted before completion`). If job throughput grows, move the executor to a dedicated Render Background Worker + Redis/Postgres queue.
4. **In-Memory Rate Limiter:** `Flask-Limiter` uses `memory://` storage, which works accurately with `--workers 1` but would not share counters across multiple workers/instances.
5. **Render Cold Starts:** If using a tier that sleeps, the first request after inactivity may take 15–30 seconds; the frontend uses a 20–30s timeout and surfaces a retryable connection message.
