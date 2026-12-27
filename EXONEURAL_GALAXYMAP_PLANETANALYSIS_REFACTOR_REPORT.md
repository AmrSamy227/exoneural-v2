# EXONEURAL — GALAXY MAP & PLANET ANALYSIS REFACTOR REPORT

**Date:** 2026-12-26  
**Scope:** Refactoring `GalaxyMap.tsx` (Stellar Systems Explorer), `PlanetAnalysis.tsx` (Target Analysis Explorer), `App.tsx`, and adding `web/backend/services/nasa_catalog_media.py`.

---

## 1. Files Changed & Created

- **Created:**
  - `web/backend/services/nasa_catalog_media.py` — `NasaCatalogMediaService` (queries `https://science.nasa.gov/exoplanet-catalog/<slug>/`, extracts `og:image` artist's concepts and `https://eyes.nasa.gov/apps/exo/...` 3D links, caches in-memory for 24h, never invents missing media).
  - `web/backend/tests/test_nasa_catalog_media.py` — Unit & endpoint tests for NASA Catalog media discovery.
  - `web/exoneural/src/types/analysis.ts` — Shared TypeScript interfaces (`AnalysisJobSummary`, `AnalysisJobDetail`, `StellarTargetGroup`, `PlanetMedia`, `VETTING_DISPLAY`).
  - `web/exoneural/src/components/__tests__/GalaxyMapAndPlanetAnalysis.test.tsx` — Unit tests for both refactored views.
- **Modified:**
  - `web/backend/lightcurve_service.py` — Enriched `list_jobs()` summary with `detected_period_days`, `measured_depth_ppm`, `bls_snr`, `match_outcome`, `confirmed_planet_names`, and `koi_count`.
  - `web/backend/app.py` — Added `GET /api/catalog/media/<planet_name>`.
  - `web/exoneural/src/App.tsx` — Connected `GalaxyMap` and `PlanetAnalysis` to persistent SQLite Analysis History (`GET /api/lightcurve/jobs`), syncing on mount, navigation, job completion, and deletion.
  - `web/exoneural/src/components/RawLightCurveAnalyzer.tsx` — Added `onJobsChanged` callback.
  - `web/exoneural/src/components/GalaxyMap.tsx` — Refactored into **Stellar Systems Explorer**.
  - `web/exoneural/src/components/PlanetAnalysis.tsx` — Refactored into **Target Analysis Explorer** (removed all synthetic `sin`/`cos` light curves and hardcoded physical defaults).

---

## 2. How GalaxyMap & PlanetAnalysis Get Their Data

- **Single Source of Truth:** Both components read from `savedJobs` (`GET /api/lightcurve/jobs`) backed by SQLite `web/backend/exoneural_jobs.db`.
- **GalaxyMap (Stellar Systems Explorer):** Groups all saved runs by unique `kepid` (or uploaded filename) so each star appears once, displaying run count, latest status, ExoNeural vetting outcome, schematic signal markers, and NASA Archive confirmed planet thumbnails. Selecting a target opens its saved runs list and lets the user open any specific `job_id` in `PlanetAnalysis`.
- **PlanetAnalysis (Target Analysis Explorer):** Lists all individual saved analysis runs, fetches the exact run via `GET /api/lightcurve/jobs/<job_id>`, and renders:
  - Real `series` (`folded_light_curve`, `bls_periodogram`, `detrended_light_curve`, `raw_light_curve`) and real PNGs (`GET /api/lightcurve/plots/<job_id>/<plot>.png`), or an explicit unavailable message.
  - Real BLS transit metrics (showing `"Not available"` when missing), Phase 5.2 vetting diagnostics, NASA Archive matching, and `pscomppars` physical properties (only when a confirmed planet exists).

---

## 3. NASA Exoplanet Catalog Media & 3D Integration

- Verified live against `https://science.nasa.gov/exoplanet-catalog/`:
  - `TrES-2 b` (`KIC 11446443`): Official `Artist's Concept` image + `https://eyes.nasa.gov/apps/exo/#/planet/TrES-2_b` (`X-Frame-Options: None`, `CSP: None`).
  - `HAT-P-7 b` (`KIC 10666592`): Official `Artist's Concept` image + `https://eyes.nasa.gov/apps/exo/#/planet/HAT-P-7_b`.
  - `Kepler-8 b` (`KIC 6922244`): Official `Artist's Concept` image + `https://eyes.nasa.gov/apps/exo/#/planet/Kepler-8_b`.
- **Lazy Loading & Safeguards:** NASA Eyes 3D `<iframe>` is only mounted when the user clicks **"Open Interactive NASA Eyes 3D"**, alongside an external **"Explore in NASA 3D"** link. Unmatched signals (`NO_KNOWN_MATCH`) and targets without confirmed planets never display NASA planet imagery or 3D models.

---

## 4. Verification Results

- **Backend Pytest Suite:** **27/27 passed** (`test_app.py`, `test_archive_and_matching.py`, `test_lightcurve_integration.py`, `test_nasa_catalog_media.py`).
- **Frontend TypeScript (`tsc --noEmit`):** **0 errors**.
- **Frontend Unit Tests (`npx.cmd vitest run src/`):** **4 files / 14 tests passed** (`5.14s`).
- **Frontend Production Build (`npm.cmd run build`):** **Passed** (`vite build` in `17.08s`).
