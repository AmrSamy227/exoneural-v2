# EXONEURAL — FINAL ARCHIVE INTEGRATION AUDIT

**Date:** 2026-12-26  
**Scope:** Final scientific and technical audit of `web/backend/services/exoplanet_archive.py`, `web/backend/services/signal_matching.py`, `web/backend/lightcurve_service.py`, and frontend result semantics in `RawLightCurveAnalyzer.tsx`.

---

## 1. Live Verification Exit Code Investigation

- **Finding:** The earlier `Command exited with code 1` occurred *before* `task-534` ran, caused by a PowerShell quoting `SyntaxError` (`archive_status\]`) in the inline `python -c` command. The subsequent fixed run (`task-534`) and the final audit run (`task-567`, with `force_refresh=True` so `cached=False` on all 5 targets) both exited with **code `0`**.
- **Final Live Verification (`task-567`, `exit code 0`, 19s):**
  - `KIC 11446443`: `status=ok`, `cached=False`, `planets=['TrES-2 b']`, `match=EXACT_OR_STRONG_MATCH K00001.01`, `sep=0.1532 arcsec`
  - `KIC 10666592`: `status=ok`, `cached=False`, `planets=['HAT-P-7 b']`, `match=EXACT_OR_STRONG_MATCH K00002.01`, `sep=0.2308 arcsec`
  - `KIC 6922244`: `status=ok`, `cached=False`, `planets=['Kepler-8 b']`, `match=EXACT_OR_STRONG_MATCH K00010.01`
  - `KIC 10419211`: `status=ok`, `cached=False`, `planets=[]`, `match=EXACT_OR_STRONG_MATCH K00742.01` (`False Positive`)
  - `KIC 3554600`: `status=ok`, `cached=False`, `planets=[]`, `match=EXACT_OR_STRONG_MATCH K00803.01` (`False Positive`)

---

## 2. Coordinate-Based Planet Matching Audit (`exoplanet_archive.py`)

- **Issue Identified:** The initial fallback used a rectangular `ra/dec` box (`±0.002°`, ~7.2 arcsec) without spherical angular separation, RA `0°/360°` wraparound handling, or multi-host ambiguity rejection.
- **Fix Implemented:**
  - Added `ra` and `dec` to `PSCOMPPARS_FIELDS`.
  - Implemented `angular_separation_arcsec(ra1, dec1, ra2, dec2)` using the spherical haversine formula and RA `0°/360°` wraparound-safe ADQL prefiltering.
  - Enforced a strict `<= 2.0 arcsec` angular separation threshold (`MAX_COORD_MATCH_ARCSEC = 2.0`) and rejected matches if `> 1` distinct `hostname` falls within `2.0 arcsec`.
  - Verified against live NASA TAP: `TrES-2 b` (`0.1532 arcsec` from `KIC 11446443`) and `HAT-P-7 b` (`0.2308 arcsec` from `KIC 10666592`), and unit-tested against an unrelated star at `5.0 arcsec` and an ambiguous two-host field.

---

## 3. Signal Matching Audit (`signal_matching.py`)

- **Issue Identified:** `match_signal_to_catalog` previously allowed `EXACT_OR_STRONG_MATCH` when `epoch_diff is None` (missing epoch).
- **Fix Implemented:** `EXACT_OR_STRONG_MATCH` now requires **both** `1:1` period agreement and `epoch_diff is not None and epoch_diff <= max(0.25, 0.1 * cat_p)`. Missing or incompatible epochs downgrade the outcome to `POSSIBLE_MATCH`.
- **Verified Behaviors:** `BJD -> BKJD` conversion (`BJD - 2454833.0`), `1:1`/`1:2`/`2:1` harmonics, adaptive period tolerance `[0.5%, 2.0%]`, multiple catalog matches, and multiple detected signals.

---

## 4. Result Semantics & Persistence

- **Result Semantics (`RawLightCurveAnalyzer.tsx`):** Separates NASA `Known Planets` (`pscomppars`), `Previously Reported Signals` (`cumulative` KOIs), `Signals Detected in This Analysis` (BLS), `Comparison With Known Discoveries` (matching outcome), and ExoNeural's independent `What did we find?` assessment (`Possible Planet Signal` ≠ confirmed planet; `NO_KNOWN_MATCH` -> `New Transit Signal Candidate`).
- **Persistence:**
  - Completed analysis jobs (including `archive` snapshots and `signal_matches`) are persisted in SQLite (`web/backend/exoneural_jobs.db`, `analysis_jobs.result_json`) and **survive backend restarts**.
  - Standalone `GET /archive/target/<kepid>` caching (`ExoplanetArchiveService._cache`) is in-memory per worker process (`TTL = 3600s`) and resets on server restart (documented limitation; no new DB table added).

---

## 5. Final Verification Results

| Check | Result |
| --- | --- |
| **Backend Pytest Suite (`web/backend/.venv/Scripts/python.exe -m pytest -v`)** | **24/24 passed** (`test_app.py`, `test_archive_and_matching.py`, `test_lightcurve_integration.py`) |
| **Frontend Unit Tests (`npx.cmd vitest run src/`)** | **10/10 passed** (3 files, `3.63s`) |
| **Frontend Production Build (`npm.cmd run build`)** | **Passed** (`vite build` in `6.34s`, exit code `0`) |
| **5-Target Live NASA Archive Verification (`force_refresh=True`)** | **5/5 succeeded** (exit code `0`) |
