# EXONEURAL — PHASE 6: END-TO-END INTEGRATION REPORT

**Date:** 2026-12-26  
**Scope:** Integrating Phase 4 (MAST FITS + BLS) and Phase 5.2 (Event-Level Odd/Even, Bootstrap 2D TPF, 6-Class Taxonomy) into the Flask Backend (`web/backend/`) and React Frontend (`web/exoneural/`), while preserving the production LightGBM KOI classifier.

---

## 1. Architecture Overview

### Previous Architecture
- **Backend (`web/backend/app.py`):** Synchronous Flask API serving only the 31-feature LightGBM KOI catalog classifier (`/predict`, `/batch_predict`).
- **Scientific Pipeline (`experiments/raw_lightcurve/`):** Standalone CLI scripts (`run_experiment.py`, `run_vetting_phase5_2.py`) disconnected from the web application.
- **Frontend (`web/exoneural/`):** React UI with KOI catalog form, simulated/preset light-curve preview, and no live raw-FITS/MAST analysis.

### Integrated Architecture
```
React Frontend (RawLightCurveAnalyzer.tsx)
   │  POST /api/lightcurve/analyze  (JSON { kepid } or multipart .fits/.fits.gz)
   ▼
Flask API (web/backend/app.py) ──► 202 Accepted { job_id, status: PENDING }
   │
   ▼
LightCurveJobManager (web/backend/lightcurve_service.py)
   ├─ SQLite Persistence (web/backend/exoneural_jobs.db): PENDING -> RUNNING -> COMPLETED | FAILED
   ├─ Bounded ThreadPoolExecutor (max_workers=2) + active/completed job deduplication
   └─ Reuses experiments/raw_lightcurve/src/:
        MAST/Cache FITS -> preprocessing.py -> transit_search.py (BLS)
        -> feature_extraction.py -> odd_even_v2.py + secondary_eclipse.py
        + transit_shape.py + pixel_centroid.py + tpf_analysis_v2.py + taxonomy_vetting.py
   │
   ▼
GET /api/lightcurve/jobs/<job_id>  ──► Detection, 6-Class Vetting, Downsampled Series, Plot URLs
GET /api/lightcurve/plots/<job_id>/<plot>.png  ──► Diagnostic PNGs
```

---

## 2. Files Created & Modified

- **Created:**
  - `web/backend/lightcurve_service.py` — `LightCurveJobManager` (SQLite job store, `ThreadPoolExecutor`, cached FITS/TPF reuse, downsampled chart series, PNG plot generation, no internal paths exposed).
  - `web/backend/tests/test_lightcurve_integration.py` — End-to-end integration tests for validation, cached KIC with TPF, cached KIC without TPF, failed FITS upload, and plot serving.
  - `web/exoneural/src/components/RawLightCurveAnalyzer.tsx` — React UI for KIC ID / FITS upload, async job polling, 6-class taxonomy badge, interactive Recharts (`Folded Transit + BLS`, `BLS Periodogram`, `Detrended Flux`, `Raw PDCSAP_FLUX`), diagnostic PNGs, and honest unavailable/limitation reporting.
  - `web/exoneural/src/components/__tests__/RawLightCurveAnalyzer.test.tsx` — Frontend unit test.
- **Modified:**
  - `web/backend/app.py` — Added `/api/lightcurve/analyze`, `/api/lightcurve/jobs`, `/api/lightcurve/jobs/<job_id>`, and `/api/lightcurve/plots/<job_id>/<plot_name>`. Existing `/predict` and `/batch_predict` endpoints remain unchanged.
  - `web/backend/requirements.txt` — Added `astropy`, `astroquery`, `matplotlib`, `scipy`, `requests`.
  - `web/exoneural/src/App.tsx` — Mounted `<RawLightCurveAnalyzer apiBaseUrl={API_BASE_URL} />` on the `home` page.

---

## 3. API Endpoints & Response Structure

- **`POST /api/lightcurve/analyze`** (`202 Accepted`):
  - JSON `{ "kepid": 11446443, "force_refresh": false }` or `multipart/form-data` with `.fits`/`.fits.gz` `file`.
  - Returns `{ "status": "accepted", "job_id": "...", "target_key": "kplr011446443", "status": "PENDING", "reused": false }`.
- **`GET /api/lightcurve/jobs/<job_id>`** (`200 OK` / `404 Not Found`):
  - Returns `job` with `status` (`PENDING | RUNNING | COMPLETED | FAILED`), `stage`, `error`, and `result` containing `detection`, `vetting` (6-class taxonomy), `diagnostics` (`preprocessing`, `odd_even`, `secondary_eclipse`, `transit_shape`, `pixel_centroid_1d`, `tpf_2d`, `signal_consistency`), `series`, `plots`, and `provenance`.
- **`GET /api/lightcurve/plots/<job_id>/<plot_name>`** (`200 OK` / `404 Not Found`):
  - Serves `bls_diagnostics.png`, `vetting_diagnostics.png`, and (when TPF is available) `tpf_difference.png`.

---

## 4. Verification & Test Results

| Suite | Command | Result |
| --- | --- | --- |
| **Backend + Integration (`web/backend`)** | `.\.venv\Scripts\python.exe -m pytest -v` | **19/19 passed** (`10.93s`) |
| **Scientific Pipeline (`experiments/raw_lightcurve`)** | `.\.venv\Scripts\python.exe -m pytest tests/ -v` | **15/15 passed** (`5.23s`) |
| **Frontend Unit Tests (`web/exoneural`)** | `npx.cmd vitest run src/` | **8/8 passed** (3 files, `3.01s`) |
| **Frontend Production Build (`web/exoneural`)** | `npm.cmd run build` | **Passed** (`5.41s`) |
| **Live Flask Server (`127.0.0.1:5000`)** | `POST /api/lightcurve/analyze` (`KIC 11446443`) + `POST /predict` | `COMPLETED` (`P=2.47037 d`, `PLANETARY_TRANSIT_LIKE`, `TPF=0.0813 px`); `/predict` -> `Confirmed Exoplanet (0.9946)` |

---

## 5. Known Limitations & Run Commands

1. **Uncached MAST Latency:** Cached targets complete in ~1–5s; uncached KIC targets require ~3–6 min for NASA MAST `astroquery` metadata + FITS download (handled asynchronously without blocking HTTP).
2. **2D TPF Coverage:** `tpf_2d` is marked `available: false` unless a cached `_lpd-targ.fits*` file is present for the target.
3. **Single-Process SQLite + ThreadPool:** Suitable for single-instance Flask/Gunicorn (`--workers 1 --threads 4`); multi-process Gunicorn would require an external task queue.

### Run Locally

```powershell
# Terminal 1 — Backend
cd web\backend
.\.venv\Scripts\python.exe app.py

# Terminal 2 — Frontend
cd web\exoneural
npm.cmd run dev
```
