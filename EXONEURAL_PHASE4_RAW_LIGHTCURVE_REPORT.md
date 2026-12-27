# EXONEURAL — PHASE 4: RAW LIGHT-CURVE EXOPLANET TRANSIT DETECTION REPORT

**Date:** 2026-12-26  
**Experiment Directory:** `experiments/raw_lightcurve/`  
**Production Impact:** None — `web/backend/` and `experiments/photometry_model/` remain completely untouched.

---

## 1. Executive Summary

ExoNeural now includes an isolated, reproducible **raw time-series light-curve transit detection pipeline** (`experiments/raw_lightcurve/`). Rather than classifying pre-tabulated NASA catalog features, the pipeline downloads **real Kepler long-cadence FITS light curves** from NASA MAST, cleans and detrends `PDCSAP_FLUX`, executes an `astropy.timeseries.BoxLeastSquares` (BLS) periodic transit search, extracts physical transit features directly from the flux measurements, and validates recovered periods against independent NASA reference periods.

Across all **7 benchmark targets** (4 Confirmed planets, 1 Candidate, 2 False Positives), the pipeline achieved **7/7 (100%) exact 1x orbital period recovery** (`rel_error_1x <= 0.000152`, i.e., `< 0.016%` error) from real downloaded Kepler FITS files.

---

## 2. Pipeline Architecture

```
NASA MAST (astroquery + HTTP FITS)
   │  └─ Cached in experiments/raw_lightcurve/data/raw/<kic_id>/*_llc.fits
   ▼
fits_loader.py (astropy.io.fits)
   │  └─ Extracts TIME, PDCSAP_FLUX, SAP_FLUX, SAP_QUALITY, FITS header metadata
   ▼
preprocessing.py (scipy / numpy)
   │  └─ SAP_QUALITY==0 -> finite/positive check -> gap segmentation (>0.5 d)
   │  └─ per-segment median norm -> upper-tail sigma clip -> dip-masked Savitzky-Golay detrend
   ▼
transit_search.py (astropy.timeseries.BoxLeastSquares)
   │  └─ Period grid [0.5, min(30.0, baseline/2.2)] d, duration grid [0.8..8.0] hrs
   ▼
feature_extraction.py & validation.py & visualization.py
   └─ Extracts 14 direct transit/odd-even features, compares P_det vs P_ref, saves 6-panel PNGs
```

---

## 3. NASA MAST Data Sources & FITS Provenance

- **Archive:** NASA Mikulski Archive for Space Telescopes (`https://mast.stsci.edu`), queried via `astroquery.mast.Observations` (`obs_collection="Kepler"`, `dataproduct_type="timeseries"`) and downloaded via `https://mast.stsci.edu/api/v0.1/Download/file`.
- **Caching:** Product lists are cached in `experiments/raw_lightcurve/data/metadata/mast_cache.json`; downloaded `*_llc.fits` files (~29.7 min Kepler long-cadence) are cached in `experiments/raw_lightcurve/data/raw/<kic_id>/`, with full FITS provenance saved in `experiments/raw_lightcurve/data/metadata/target_metadata.json`.
- **Quarters Downloaded:** 2 `_llc.fits` files per target (covering Q0–Q3 depending on target availability; `1,815` to `7,302` clean cadences, `44.44` to `179.73` days baseline).

---

## 4. Preprocessing Methodology

Implemented in `experiments/raw_lightcurve/src/preprocessing.py`:
1. **Quality Filtering:** Rejects all cadences where `SAP_QUALITY != 0` (cosmic rays, attitude tweaks, reaction wheel zero crossings, safe modes).
2. **Invalid Measurement Removal:** Drops non-finite or non-positive `TIME` / `PDCSAP_FLUX` cadences.
3. **Gap Segmentation:** Splits the time series into contiguous segments wherever `dt > 0.5` days (handling quarter boundaries and safe-mode gaps without distorting trends).
4. **Per-Segment Normalization:** Divides each segment by its median `PDCSAP_FLUX` (removing quarter-to-quarter flux jumps, e.g., Kepler-1 b's Q0->Q1 step at BKJD ~131).
5. **Upper-Tail Outlier Clipping:** Clips only positive flux excursions (`> 1.0 + 4.0 * MAD_sigma`), intentionally preserving negative transit dips.
6. **Dip-Masked Iterative Savitzky-Golay Detrending:** Fits a 97-cadence (~48.5 hr) quadratic Savitzky-Golay trend per segment, masks points `> 2.5 sigma` below the initial trend, and re-fits so deep transits do not bias the baseline upward.

---

## 5. Transit-Search Algorithm & Extracted Features

- **Algorithm:** `astropy.timeseries.BoxLeastSquares` (`run_bls_search` in `src/transit_search.py`), `minimum_period = 0.5 d`, `maximum_period = min(30.0, baseline / 2.2) d`, `durations_hours = [0.8, 1.2, 1.8, 2.5, 3.5, 4.5, 6.0, 8.0]`, `frequency_factor = 5.0`.
- **Features Extracted Directly from Light Curves (`src/feature_extraction.py`):**
  - `detected_period_days`, `detected_duration_hours`, `detected_epoch_bkjd`
  - `bls_depth_ppm`, `measured_depth_ppm`, `sde` (Signal Detection Efficiency), `bls_snr`
  - `observed_transits`, `in_transit_cadences`, `oot_scatter_ppm`, `duty_cycle`
  - `odd_depth_ppm`, `even_depth_ppm`, `odd_even_diff_sigma` (eclipsing-binary diagnostic)
- **Leakage Guarantee:** `koi_disposition`, `koi_fpflag_*`, and `Data/Kepler.csv` reference periods are **never** passed into preprocessing, BLS, or feature extraction; they are used strictly in `validation.py` after detection completes.

---

## 6. Actual Detection Results & Period Recovery Evaluation

From `experiments/raw_lightcurve/results/tables/detection_results.csv` and `validation_metrics.json`:

| Target | KIC ID | Ref. Disp. | Ref. Period (d) | Detected Period (d) | Rel. Error | Match | SDE | BLS SNR | Measured Depth (ppm) | Ref. Depth (ppm) |
| --- | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| **Kepler-1 b** | `11446443` | `CONFIRMED` | 2.470613 | **2.470370** | 0.000099 | `exact_1x` | 20.90 | 172.79 | 12,571.4 | 14,231.0 |
| **Kepler-2 b** | `10666592` | `CONFIRMED` | 2.204735 | **2.204667** | 0.000031 | `exact_1x` | 16.08 | 329.22 | 6,196.3 | 6,674.7 |
| **Kepler-8 b** | `6922244` | `CONFIRMED` | 3.522498 | **3.522420** | 0.000022 | `exact_1x` | 19.93 | 169.66 | 8,534.3 | 9,145.7 |
| **Kepler-660 b** | `10526549` | `CONFIRMED` | 9.273582 | **9.272172** | 0.000152 | `exact_1x` | 42.24 | 23.60 | 1,142.2 | 1,288.3 |
| **K00914.01** | `8552202` | `CANDIDATE` | 3.886655 | **3.886254** | 0.000103 | `exact_1x` | 12.64 | 8.61 | 570.9 | 581.6 |
| **K00742.01 (FP-EB)** | `10419211` | `FALSE POSITIVE` | 11.521446 | **11.521377** | 0.000006 | `exact_1x` | 50.74 | 184.54 | 14,451.4 | 17,984.0 |
| **K00803.01 (FP-NT)** | `3554600` | `FALSE POSITIVE` | 7.544039 | **7.544139** | 0.000013 | `exact_1x` | 12.05 | 8.61 | 374.7 | 322.6 |

- **Period Recovery Rate (All 7 Targets):** `7 / 7` (**100.0%**)
- **Period Recovery Rate (Confirmed + Candidate):** `5 / 5` (**100.0%**)
- **Key Scientific Observation on False Positives:** BLS recovers periodic dips for `K00742.01` (`FP-EB`, `SDE = 50.74`) and `K00803.01` (`FP-NT`, `SDE = 12.05`). This demonstrates an essential astrophysical truth: **BLS detects periodic flux dips, not planet confirmation** — distinguishing eclipsing binaries and instrumental artifacts from true exoplanets requires secondary-eclipse, odd-even depth, transit-shape, and pixel-centroid vetting.

---

## 7. Generated Scientific Plots

All plots were generated directly from the downloaded NASA FITS observations under `experiments/raw_lightcurve/results/plots/`:
- `period_recovery_comparison.png` — Detected BLS period vs. NASA reference orbital period across all 7 targets.
- `kplr011446443_diagnostics.png` (`Kepler-1 b`), `kplr010666592_diagnostics.png` (`Kepler-2 b`), `kplr006922244_diagnostics.png` (`Kepler-8 b`), `kplr010526549_diagnostics.png` (`Kepler-660 b`), `kplr008552202_diagnostics.png` (`K00914.01`), `kplr010419211_diagnostics.png` (`K00742.01`), `kplr003554600_diagnostics.png` (`K00803.01`).

---

## 8. Runtime & Performance

- **MAST Query + Download (uncached):** ~220–393 s per target (dominated by `astroquery.mast` CAOM metadata queries; transient MAST 500/timeout errors occurred on initial attempt for 2 targets and succeeded on re-run).
- **Cached End-to-End Processing (FITS load + preprocess + BLS + plots):**
  - `Kepler-1 b` (`1,815` cadences): `3.37 s` (`preprocess = 0.09 s`, `BLS = 1.47 s`)
  - `Kepler-2 b` (`1,872` cadences): `0.93 s` (`preprocess = 0.02 s`, `BLS = 0.40 s`)
  - `Kepler-660 b` (`5,276` cadences): `4.87 s` (`preprocess = 0.05 s`, `BLS = 4.82 s`)
  - `K00803.01` (`7,302` cadences): `11.84 s` (`preprocess = 0.03 s`, `BLS = 11.81 s`)

---

## 9. Testing (Real Observations vs. Synthetic Unit Tests)

Synthetic tests in `experiments/raw_lightcurve/tests/test_pipeline.py` are strictly separated from the NASA MAST benchmark:
- `test_kic_formatting` — PASSED
- `test_fits_loading_and_quality_filtering` (synthetic FITS with `SAP_QUALITY != 0`, `NaN`, and positive spike) — PASSED
- `test_synthetic_bls_period_recovery` (synthetic 90-day light curve with `P = 4.25 d`, `depth = 10,000 ppm`, sinusoidal stellar variability, and Gaussian noise) — **PASSED** (`3 / 3 passed in 4.03s`).

---

## 10. Known Limitations & Reproduction

### Known Limitations
1. **2-Quarter Baseline:** Using 2 quarters (`44`–`180` days) restricts BLS detection to periods `<= 30` days; long-period planets (e.g., `Kepler-22 b` at `289.86 d`) require stitching all 17 Kepler quarters.
2. **BLS Box Approximation:** BLS uses a flat-bottomed box model (slightly underestimating depth on V-shaped/limb-darkened transits compared to Transit Least Squares / Mandel-Agol fits).
3. **No Automated False-Positive Vetting Yet:** Periodic eclipsing binaries (`K00742.01`) are detected by BLS as periodic dips; secondary-eclipse search and pixel-centroid analysis are needed to separate planets from eclipsing binaries.

### Reproduction Instructions

```powershell
cd experiments\raw_lightcurve
.\.venv\Scripts\python.exe -m pytest tests/ -v
.\.venv\Scripts\python.exe run_experiment.py
```
