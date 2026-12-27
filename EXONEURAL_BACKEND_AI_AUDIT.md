# EXONEURAL — FULL BACKEND & AI DETECTION AUDIT

**Audit Date:** 2026-12-26  
**Scope:** `web/backend/`, `Data/`, `Notebook/`, and frontend API integration in `web/exoneural/`

---

## 1. Executive Summary

The ExoNeural backend (`web/backend/app.py`) is a synchronous Flask 2.x/3.x REST API serving a 31-feature `LightGBM` multiclass classifier (`exoplanet_model_multiclass.pkl`) trained on NASA Kepler Objects of Interest (`Data/Kepler.csv`).

Prior to this audit's fixes, the backend and its frontend integration suffered from multiple **Critical** and **High** severity defects that caused startup crashes, silent failures, rejected requests, and degraded scientific accuracy:

1. **Backend Startup Crash:** `Flask-Limiter==3.5.0` was initialized with `app` as the first positional argument (`Limiter(app, key_func=...)`), raising `TypeError: Limiter.__init__() got multiple values for argument 'key_func'` at import time.
2. **Incorrect Feature Engineering Formula:** `calculate_derived_features()` computed `signal_strength = koi_depth * koi_model_snr` (mean ~44.12M) instead of `koi_depth * koi_duration` (mean ~170.49K), contradicting `Notebook/ExoNeural.ipynb` (Cell 20) and the fitted `web/backend/scaler.pkl` (`mean_ = 155223.37`).
3. **Frontend–Backend Contract Breakage:** `web/exoneural/src/App.tsx` hardcoded an external Render URL (`https://exoneural-backend-repo-b2x7.onrender.com`), ignored `VITE_API_URL`, had no Axios timeout, routed CSV batch uploads to `/predict` instead of `/batch_predict`, and `PredictionForm.tsx` sent extra metadata fields (`model_name`, `n_estimators`, `max_depth`, `learning_rate`) that Marshmallow `PredictionSchema` rejected with HTTP `400`.
4. **Silent Failure & Schema Rejections:** `/predict` returned HTTP `200` with `"status": "success"` even when `predictor.predict()` returned `"prediction": "Error"`, and `PredictionSchema` rejected `null` values (preventing `imputer.pkl` from working) as well as valid NASA `Kepler.csv` physical ranges.
5. **Unverified Multi-Model UI Claims:** The frontend offers `LightGBM`, `XGBoost`, `RandomForest`, and `Ensemble`, but the backend only loads and serves `LightGBM` (`exoplanet_model_multiclass.pkl`).

All confirmed backend startup, feature-engineering, validation, vectorized batching, error-handling, and frontend-API integration defects have been fixed and verified with automated tests and live HTTP checks.

---

## 2. NASA Dataset Verification

### Files Discovered (`Data/`)

| Filename | Size (bytes) | Rows | Columns | Duplicates | Total NaNs | Used by Training / Backend |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `Data/Kepler.csv` | 11,729,957 | 9,564 | 141 | 0 | 237,112 | **Yes** (`Notebook/ExoNeural.ipynb` training source; `/datasets` metadata) |
| `Data/K2.csv` | 7,957,229 | 4,004 | 295 | 0 | 552,676 | **No** (present in `Data/`, not used in model training or inference) |
| `Data/TESS.csv` | 4,380,577 | 7,699 | 87 | 0 | 110,961 | **No** (present in `Data/`, not used in model training or inference) |

### Provenance & Authenticity Evidence

All three CSV files contain authentic NASA Exoplanet Archive header comment blocks (`#` prefixed):
- **Source URL:** `http://exoplanetarchive.ipac.caltech.edu`
- **Export Timestamps:**
  - `Kepler.csv`: `# Wed Oct  1 10:22:41 2025` (144 comment lines)
  - `TESS.csv`: `# Wed Oct  1 10:23:03 2025` (90 comment lines)
  - `K2.csv`: `# Wed Oct  1 10:23:20 2025` (150 comment lines)
- **Real Astronomical Observations Verified:**
  - `Kepler.csv` disposition counts: `FALSE POSITIVE` (4,839), `CONFIRMED` (2,746), `CANDIDATE` (1,979).
  - Spot-checked real confirmed exoplanets in `Kepler.csv`:
    - `Kepler-10 b` (`K00072.01`): `koi_period=0.837491`, `koi_prad=1.43`, `koi_teq=1980.0`, `CONFIRMED`
    - `Kepler-22 b` (`K00087.01`): `koi_period=289.864067`, `koi_prad=2.34`, `koi_teq=257.0`, `CONFIRMED`
    - `Kepler-186 f` (`K00571.05`): `koi_period=129.945392`, `koi_prad=1.18`, `koi_teq=177.0`, `CONFIRMED`
  - `K2.csv` disposition counts: `CONFIRMED` (2,315), `CANDIDATE` (1,374), `FALSE POSITIVE` (293), `REFUTED` (22).
  - `TESS.csv` `tfopwg_disp` counts: `PC` (4,678), `FP` (1,196), `CP` (683), `KP` (583), `APC` (461), `FA` (98).

### Dataset Integrity Issues

- **Missing Values:** `Kepler.csv` contains 363 NaNs in `koi_srad`, `koi_teq`, `koi_prad`, `koi_depth`, and `koi_model_snr` (out of 9,564 rows). Prior to fixes, `PredictionSchema` rejected `null` values before `imputer.pkl` could run.
- **Extreme Physical Ranges:** Real `Kepler.csv` rows include giant host stars (`koi_srad` up to `229.908`), long periods (`koi_period` up to `129995.78`), short durations (`koi_duration` down to `0.052`), and `koi_depth`/`koi_model_snr` down to `0.0` — all previously rejected by `PredictionSchema`.
- **Unused Datasets:** `K2.csv` and `TESS.csv` have different schemas (`pl_name`/`disposition` and `toi`/`tfopwg_disp`) and are not ingested by the KOI-based model or backend prediction endpoints.

---

## 3. AI Models Assessment

| Artifact | Location | Type / Framework | Features | Status in Backend |
| --- | --- | --- | ---: | --- |
| `exoplanet_model_multiclass.pkl` | `web/backend/` | `LGBMClassifier` (LightGBM) | 31 | **Active** (primary inference model) |
| `imputer.pkl` | `web/backend/` | `SimpleImputer(strategy='median')` | 31 | **Active** (preprocessing) |
| `scaler.pkl` | `web/backend/` | `StandardScaler` | 31 | **Active** (preprocessing) |
| `lightgbm_model.pkl` | `web/backend/` | `LGBMClassifier` (LightGBM) | 9 | **Unused legacy** (`orbital_period`, `planet_radius`, etc.) |
| `exoplanet_model_multiclass.pkl` | `Notebook/` | `LGBMClassifier` | 31 | **Not used** (different SHA-256: `aae720f369af39be` vs backend `86b5ae1fc221a440`) |
| `imputer.pkl`, `scaler.pkl` | `Notebook/` | `SimpleImputer`, `StandardScaler` | 31 | **Not used** (different SHA-256; `Notebook/scaler.pkl` `signal_strength` mean is `0.709` vs backend `155223.37`) |
| `best_model.pt`, `best_model.pth`, `best_tabtransformer.pth` | `Notebook/` | PyTorch checkpoints | — | **Not integrated** (`torch` not in `web/backend/requirements.txt`) |

### Active Model Details (`web/backend/exoplanet_model_multiclass.pkl`)

- **Purpose:** 3-class exoplanet classification (`0: False Positive`, `1: Candidate Exoplanet`, `2: Confirmed Exoplanet`).
- **Hyperparameters:** `objective='multiclass'`, `n_estimators=500`, `max_depth=6`, `num_leaves=31`, `learning_rate=0.03`.
- **Training Provenance:** Trained in `Notebook/ExoNeural.ipynb` on `Data/Kepler.csv` using 25 `koi_*` features + 6 engineered features (`planet_star_radius_ratio`, `period_duration_ratio`, `star_density_proxy`, `insol_teq_ratio`, `signal_strength`, `total_fp_flags`).
- **Validation on Full `Data/Kepler.csv` (9,564 rows):**
  - With buggy `signal_strength = koi_depth * koi_model_snr`: **96.07%** accuracy.
  - With corrected `signal_strength = koi_depth * koi_duration`: **96.31%** accuracy.

---

## 4. Detection Pipeline

1. **Request Reception:** Frontend (`App.tsx` / `PredictionForm.tsx`) sends JSON to `POST /predict` (single target) or `POST /batch_predict` (CSV upload, up to 100 rows) with a configurable timeout (`VITE_API_TIMEOUT`, default `30000` ms).
2. **Schema Validation:** Marshmallow (`PredictionSchema` / `BatchPredictionSchema` with `unknown = EXCLUDE`) validates the 25 `koi_*` input fields, allowing `null` values for median imputation and ignoring extra UI metadata (`model_name`, `n_estimators`, `max_depth`, `learning_rate`).
3. **Feature Engineering (`_preprocess` / `calculate_derived_features`):** Computes the 6 derived features with `1e-10` epsilon guards on denominators and `signal_strength = koi_depth * koi_duration`.
4. **Imputation & Scaling:** Applies `imputer.pkl` (`SimpleImputer`) and `scaler.pkl` (`StandardScaler`) while preserving `DataFrame` column names.
5. **Inference & Serialization:** Runs `LGBMClassifier.predict` and `predict_proba` (vectorized across all rows in `predict_batch`), returning JSON with `prediction`, `confidence`, `raw_prediction`, `probabilities`, `inference_ms`, and `timestamp`. Errors return explicit `400`/`429`/`500`/`503` JSON responses.

---

## 5. Root Cause Analysis

| # | Problem | Location | Root Cause | Impact | Severity |
| --- | --- | --- | --- | --- | --- |
| 1 | Backend crashes on startup/import | `web/backend/app.py:53` | `Limiter(app, key_func=...)` invalid in `Flask-Limiter==3.5.0` | API cannot start or run tests | **Critical** |
| 2 | Wrong `signal_strength` feature | `web/backend/app.py:130` | Used `koi_depth * koi_model_snr` instead of `koi_depth * koi_duration` | ~260x scale mismatch vs `scaler.pkl`; degraded accuracy | **Critical** |
| 3 | Frontend requests fail with 400 | `PredictionForm.tsx:187`, `app.py:185` | Frontend sends `model_name`/hyperparams; Marshmallow defaulted to `unknown=RAISE` | Every UI prediction rejected with 400 | **Critical** |
| 4 | Frontend hardcoded external URL & no timeout | `web/exoneural/src/App.tsx:32,183` | Hardcoded Render URL, ignored `VITE_API_URL`, no Axios timeout | Requests hang/fail on cold Render or ignore local backend | **High** |
| 5 | CSV batch upload routed to `/predict` | `web/exoneural/src/App.tsx:183` | `handlePredict` never routed `data.batch === true` to `/batch_predict` | All CSV batch detections failed with 400 | **High** |
| 6 | Silent failure on prediction error | `web/backend/app.py:243` | `/predict` overwrote `"status": "success"` and returned HTTP 200 on `"Error"` | Errors masked as successful detections | **High** |
| 7 | `null` & valid NASA ranges rejected | `web/backend/app.py:185-215` | `allow_none` omitted; tight ranges excluded real `Kepler.csv` stars/planets | `imputer.pkl` bypassed; valid NASA targets rejected | **Medium** |
| 8 | Row-by-row batch loop & sklearn warning | `web/backend/app.py:159,289` | `batch_predict` looped `predict()` per row; NumPy array passed to LGBM | Unnecessary latency & log noise | **Medium** |
| 9 | Probability key mismatch in UI | `ResultsCard.tsx:242`, `app.py:173` | Backend returns snake_case keys; UI expected display names | Broken probability sorting/highlighting | **Medium** |
| 10 | Relative model paths & `vercel.json` typo | `web/backend/app.py:86`, `vercel.json:2` | Hardcoded relative `.pkl` paths; `"src": "appv.py"` | Fails outside `web/backend/`; broken Vercel deploy | **Medium** |
| 11 | HTML 429 rate-limit response | `web/backend/app.py:57` | No JSON error handler for HTTP 429 | Frontend fails to parse rate-limit errors | **Low** |

---

## 6. Performance Findings

Measured in `web/backend/.venv` (Python 3.13.7, LightGBM 4.6.0, scikit-learn 1.7.2) against `Data/Kepler.csv`:

- **Model + Preprocessor Initialization:** `551.51 ms` – `612.32 ms` (loaded once at startup).
- **Single-Row Inference:** `4.97 ms` (including imputation, scaling, and `predict_proba`).
- **100-Row `/batch_predict` (vectorized):**
  - Cold first call: `1395.95 ms`
  - Warm call: **`11.67 ms`**
- **Full `Data/Kepler.csv` (9,564 rows):**
  - Preprocessing (`imputer` + `scaler`): `5.90 ms`
  - Inference (`predict` + `predict_proba`): `2871.59 ms`

---

## 7. Changes Implemented

- **`web/backend/app.py`:**
  - Fixed `Limiter(key_func=get_remote_address, app=app, ...)` and added JSON `@app.errorhandler(429)`.
  - Resolved `MODEL_PATH`, `SCALER_PATH`, `IMPUTER_PATH` relative to `BASE_DIR` with env var overrides; added initialization timing logs.
  - Fixed `signal_strength = koi_depth * koi_duration` and added `+ 1e-10` epsilon guards in `calculate_derived_features()`.
  - Preserved `DataFrame` column names through `_preprocess()` and added vectorized `predict_batch()`.
  - Updated `PredictionSchema` & `BatchPredictionSchema` with `unknown = EXCLUDE`, `allow_none=True`, and NASA `Kepler.csv`-compatible physical ranges.
  - Fixed `/predict` to return HTTP `503`/`500` on model/prediction errors; added `/health` alias and `/datasets` metadata endpoint.
- **`web/backend/vercel.json`:** Fixed `"appv.py"` -> `"app.py"`.
- **`web/exoneural/src/App.tsx`:** Switched `API_BASE_URL` to `import.meta.env.VITE_API_URL || "http://localhost:5000"`, added `API_TIMEOUT` (`30000` ms default) and `ECONNABORTED` handling, and routed `data.batch === true` to `POST /batch_predict`.
- **`web/exoneural/src/components/ResultsCard.tsx`:** Normalized `false_positive`/`candidate`/`confirmed` probability keys to display labels.
- **`web/backend/tests/test_app.py`:** Added 5 regression tests covering `/health`, `/datasets`, frontend metadata + `null` imputation, real `Data/Kepler.csv` batch inference, `503` when model unloaded, and concurrent requests.

---

## 8. Testing Results

- **Backend Pytest Suite (`web/backend/.venv/Scripts/python.exe -m pytest`):**
  - **Before fixes:** Failed collection (`TypeError` in `Limiter`).
  - **After fixes:** **15 passed, 0 failed** in `3.19s` (10 original tests + 5 new audit regression tests).
- **Live Flask Server Check (`app.py` on `127.0.0.1:5000`):**
  - `GET /health` -> HTTP `200`, `model_loaded: true`.
  - `GET /datasets` -> HTTP `200`, listed `Kepler.csv`, `K2.csv`, `TESS.csv`.
- **Frontend Production Build (`npm.cmd run build` in `web/exoneural`):**
  - **Passed** (`vite build` completed in `5.27s`).
- **Frontend Unit Tests (`npx.cmd vitest run src/` in `web/exoneural`):**
  - **Passed** (2 test files, 7/7 tests passed in `970ms`). *(Note: running `npm test` without `src/` also sweeps `.agent/skills/...` third-party `bun:test` files, which is unrelated to `src/`.)*

---

## 9. Remaining Risks

1. **Multi-Model UI vs. Single Backend Model:** `PredictionForm.tsx` still exposes `XGBoost`, `RandomForest`, and `Ensemble` options plus hyperparameter inputs, but the backend only serves `LightGBM` (`exoplanet_model_multiclass.pkl`).
2. **Unused `K2.csv` and `TESS.csv`:** Present in `Data/` and surfaced in `/datasets`, but no feature-mapping pipeline exists to run inference on K2 or TESS schemas.
3. **Production Rate-Limit Storage:** `Flask-Limiter` uses in-memory storage; multi-worker Gunicorn (`--workers 4`) requires Redis or Memcached for shared rate limiting.
4. **Package Version Drift:** `requirements.txt` pins `scikit-learn==1.3.0` / `lightgbm==4.0.0`, while local testing ran on `scikit-learn==1.7.2` / `lightgbm==4.6.0`.

---

## 10. Final Assessment

- **Is the backend functioning correctly?** Yes, after the fixes; previously it crashed on startup due to `Flask-Limiter`.
- **Is the NASA dataset authentic and verifiable?** Yes. `Kepler.csv`, `K2.csv`, and `TESS.csv` contain authentic NASA Exoplanet Archive headers (`http://exoplanetarchive.ipac.caltech.edu`, Oct 1, 2025) and real cataloged astronomical observations.
- **Is the system actually using real astronomical observations?** Yes for training (`Kepler.csv`) and `/datasets` reporting; `K2.csv` and `TESS.csv` are not used in inference.
- **Are the AI models performing real inference?** Yes. `exoplanet_model_multiclass.pkl` (`LGBMClassifier`) performs real 31-feature inference with `imputer.pkl` and `scaler.pkl`.
- **What exactly caused detection to hang or become slow?** Hardcoded external Render URL with no Axios timeout, plus row-by-row Python looping in `/batch_predict`.
- **What caused detection to fail or return no results?** `Limiter` startup crash, Marshmallow rejecting frontend metadata fields and `null` values, CSV batches hitting `/predict`, and `/predict` masking errors as HTTP 200.
- **Have the confirmed issues been fixed?** Yes, all confirmed backend and frontend-API integration issues have been fixed and verified.
- **Is the current detection pipeline reliable enough for real usage?** Yes for Kepler/KOI-schema `LightGBM` single and batch (≤100 rows) inference, subject to the remaining multi-model UI and Redis rate-limit storage caveats noted above.
