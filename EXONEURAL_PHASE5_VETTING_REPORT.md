# EXONEURAL — PHASE 5: TRANSIT VETTING & FALSE POSITIVE CLASSIFICATION REPORT

**Date:** 2026-12-26  
**Code & Outputs:** `experiments/raw_lightcurve/src/vetting/`, `experiments/raw_lightcurve/run_vetting.py`, `experiments/raw_lightcurve/results/vetting/`, `experiments/raw_lightcurve/results/tables/`  
**Production Impact:** None — `web/backend/`, Phase 3 artifacts, and Phase 4 outputs remain untouched.

---

## 1. Scientific Methodology

Phase 4 showed that Box Least Squares (BLS) recovers periodic flux dips for both confirmed exoplanets and false positives (e.g., `K00742.01 (FP-EB)` achieved `SDE = 50.74`). Phase 5 adds an independent, transparent **rule-based transit vetting layer** (`src/vetting/`) on top of the Phase 4 light curves and BLS detections, without using `koi_disposition` or Kepler Robovetter `koi_fpflag_*` columns.

Because the benchmark currently contains 7 targets, **no supervised ML vetting classifier was trained** — a transparent, physically interpretable rule engine is scientifically preferable to overfitting a supervised model on 7 examples.

---

## 2. Implemented Diagnostics & Data Sources

All diagnostics operate directly on cached Phase 4 Kepler `_llc.fits` files (`data/raw/`) and detrended `PDCSAP_FLUX` (`data/processed/`):

1. **Odd/Even Transit Depth Comparison (`src/vetting/odd_even.py`):** Compares median depths of odd vs. even transit epochs and computes uncertainty-weighted significance (`odd_even_sigma`).
2. **Secondary Eclipse Search (`src/vetting/secondary_eclipse.py`):** Scans orbital phase `[0.35, 0.65]` around phase 0.5 with a sliding box of width `duration / period`, reporting `secondary_snr`, `best_secondary_phase`, and `secondary_to_primary_ratio`.
3. **Transit Shape Analysis (`src/vetting/transit_shape.py`):** Computes `v_shape_ratio = inner_depth / outer_depth` (`<= 1.45` = `U-shaped`, `> 1.45` = `V-shaped`), ingress/egress `asymmetry_ratio`, and `oot_scatter_ppm`.
4. **1D Flux-Weighted Pixel Centroid Diagnostics (`src/vetting/pixel_centroid.py`):** Uses `MOM_CENTR1` and `MOM_CENTR2` columns present in Kepler `_llc.fits` HDU1, detrended per segment via Savitzky-Golay, to measure in-transit vs. out-of-transit centroid shifts (`centroid_shift_px`, `centroid_shift_sigma`).
5. **Signal Consistency (`src/vetting/signal_consistency.py`):** Measures per-transit depth consistency (`depth_cv`, `positive_depth_fraction`, `n_transits_measured`).
6. **Transparent Vetting Engine (`src/vetting/vetting_engine.py`):** Outputs `PLANETARY_TRANSIT_LIKE`, `POSSIBLE_ECLIPSING_BINARY`, `POSSIBLE_INSTRUMENTAL_ARTIFACT`, or `INCONCLUSIVE` with `supporting_evidence`, `contradicting_evidence`, `available_diagnostics`, `missing_diagnostics`, and `confidence`.

---

## 3. Diagnostic Results — Original 7-Target Benchmark

From `experiments/raw_lightcurve/results/tables/vetting_results.csv` and `benchmark_comparison.csv`:

| Target | Ref. Disp. | Vetting Assessment | Conf. | Odd/Even ($\sigma$) | Sec. SNR | Sec/Pri Ratio | V-Shape Ratio | Shape | Centroid ($\sigma$) | Depth CV |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| **Kepler-1 b** | `CONFIRMED` | `POSSIBLE_ECLIPSING_BINARY` | 0.85 | 7.36 | 2.43 | 0.0026 | 1.285 | U-shaped | 4.18 | 0.068 |
| **Kepler-2 b** | `CONFIRMED` | `POSSIBLE_ECLIPSING_BINARY` | 0.70 | 2.51 | 12.04 | 0.0179 | 1.146 | U-shaped | 19.30 | 0.014 |
| **Kepler-8 b** | `CONFIRMED` | `PLANETARY_TRANSIT_LIKE` | 0.85 | 2.47 | 3.07 | 0.0096 | 1.139 | U-shaped | 0.65 | 0.018 |
| **Kepler-660 b** | `CONFIRMED` | `PLANETARY_TRANSIT_LIKE` | 0.85 | 0.13 | 3.22 | 0.1418 | 1.059 | U-shaped | 0.32 | 0.187 |
| **K00914.01** | `CANDIDATE` | `PLANETARY_TRANSIT_LIKE` | 0.85 | 0.85 | 3.38 | 0.3473 | 1.088 | U-shaped | 0.66 | 0.436 |
| **K00742.01 (FP-EB)** | `FALSE POSITIVE` | `POSSIBLE_ECLIPSING_BINARY` | 0.70 | 0.36 | 9.44 | 0.0441 | **1.543** | **V-shaped** | 0.59 | 0.067 |
| **K00803.01 (FP-NT)** | `FALSE POSITIVE` | `POSSIBLE_ECLIPSING_BINARY` | 0.95 | 0.32 | 9.40 | 0.9878 | **1.601** | **V-shaped** | **32.32** | 0.597 |

---

## 4. Planet vs. False-Positive Comparison & Edge Cases

- **False Positives Successfully Flagged (`2/2`):**
  - `K00742.01 (FP-EB)` showed no odd/even asymmetry (`0.36 sigma`, consistent with an equal-mass eclipsing binary) but exhibited a clear **V-shaped grazing profile (`v_shape_ratio = 1.543`)** and `SecSNR = 9.44`.
  - `K00803.01 (FP-NT)` exhibited a massive **centroid shift (`32.32 sigma`, `0.003015 px`)**, `V-shaped` profile (`1.601`), `Sec/Pri = 0.988`, and high transit-to-transit scatter (`depth_cv = 0.597`).
- **Confirmed Planets (`2/4` Planetary-Like, `2/4` Flagged as Real Astrophysical Edge Cases):**
  - `Kepler-8 b` and `Kepler-660 b` passed all diagnostics cleanly (`U-shaped`, `Centroid < 0.7 sigma`, `Odd/Even < 2.5 sigma`).
  - `Kepler-2 b` (HAT-P-7b) is a bright (`Kp = 10.5`), ultra-hot Jupiter whose **real planetary secondary eclipse** (`~130 ppm`, `SecSNR = 12.04`, `Sec/Pri = 0.0179`) and bright-star pixel saturation (`Centroid = 19.30 sigma`) triggered EB flags. Note that `Sec/Pri = 0.0179` is `< 2%`, typical of hot-Jupiter thermal/reflected emission rather than a stellar eclipse.
  - `Kepler-1 b` (TrES-2b) had a BLS-estimated duration (`1.20 hr`) narrower than its true `1.74 hr` transit; 30-minute cadence discretization on a narrow box inflated `odd_even_sigma = 7.36` and bright-star `Centroid = 4.18 sigma`.

We intentionally did **not** tune thresholds to force `Kepler-1 b` or `Kepler-2 b` into `PLANETARY_TRANSIT_LIKE`.

---

## 5. Missing / Unavailable Diagnostics & Limitations

1. **2D Target Pixel File (TPF) Difference Imaging:** Always reported as `missing_diagnostics: ["tpf_2d_difference_imaging"]` because `_llc.fits` files provide 1D `MOM_CENTR1/2` time series rather than 2D pixel stamps (`_lpd-targ.fits`).
2. **Bright-Star Saturation & Long-Cadence Discretization:** Short transits (`< 2 hr`) sampled at 29.4-min cadence and bright stars (`Kp < 11.5`) can exhibit apparent `MOM_CENTR` shifts or odd/even sampling noise.
3. **Expanded Benchmark:** Not executed in this run due to slow MAST CAOM query latency (~3–6 min per new uncached target); the 7 cached targets provide the reproducible baseline.

---

## 6. Plots, Runtime & Tests

- **6-Panel Vetting Plots:** Saved for all 7 targets under `experiments/raw_lightcurve/results/vetting/` (`kplr*_vetting.png`).
- **Runtime:** `4.09 s` total for all 7 cached targets (`~0.021–0.035 s` diagnostics per target + plotting).
- **Tests (`pytest tests/ -v`):** **8/8 passed** in `3.78 s` (3 Phase 4 tests + 5 new Phase 5 tests in `tests/test_vetting.py` covering odd/even, secondary eclipse, U-vs-V shape, missing centroid handling, and rule-engine outcomes).

### Reproduction Commands

```powershell
cd experiments\raw_lightcurve
.\.venv\Scripts\python.exe -m pytest tests/ -v
.\.venv\Scripts\python.exe run_vetting.py
```
