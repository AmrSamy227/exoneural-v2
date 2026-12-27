# EXONEURAL — PHASE 5.1: VETTING CALIBRATION & 2D PIXEL VALIDATION REPORT

**Date:** 2026-12-26  
**Code & Outputs:** `experiments/raw_lightcurve/src/vetting/calibrated_vetting.py`, `src/vetting/tpf_analysis.py`, `run_vetting_phase5_1.py`, `results/vetting_phase5_1/`, `results/tables/vetting_results_phase5_1.csv`, `vetting_comparison_phase5_vs_5_1.csv`  
**Preservation:** All Phase 4, Phase 5 (`vetting_results.csv`, `vetting_engine.py`), Phase 3, and production `web/backend/` files remain untouched.

---

## 1. Executive Summary

Phase 5.1 investigated why two confirmed exoplanets (`Kepler-1 b` and `Kepler-2 b`) were flagged as `POSSIBLE_ECLIPSING_BINARY` in Phase 5, implemented **real 2D Target Pixel File (TPF) difference-image centroid analysis** from NASA MAST, and calibrated the vetting rules using physical context rather than label-tuned thresholds.

After calibration and 2D TPF validation on the 7-target benchmark:
- **Confirmed Planets:** `4/4` (`Kepler-1 b`, `Kepler-2 b`, `Kepler-8 b`, `Kepler-660 b`) -> `PLANETARY_TRANSIT_LIKE`.
- **Candidate:** `1/1` (`K00914.01`) -> `PLANETARY_TRANSIT_LIKE`.
- **False Positives:** `2/2` (`K00742.01 (FP-EB)`, `K00803.01 (FP-NT)`) -> `POSSIBLE_ECLIPSING_BINARY`.
- **All 12 unit & synthetic tests pass** (`12/12 passed in 5.17s`).

---

## 2. Root-Cause Investigation of Confirmed-Planet False Alarms

### A. Kepler-1 b (TrES-2b, `KIC 11446443`, `KEPMAG = 11.338`)
- **Phase 5 Anomaly:** `odd_even_sigma = 7.36`, `centroid_shift_sigma = 4.18`, `BLS duration = 1.20 hr` (vs. true `1.74 hr`).
- **Actual Diagnostic Findings:**
  - At `dur = 1.20 hr`, `odd_depth = 12,637.69 ppm` and `even_depth = 12,437.38 ppm` — an absolute difference of only `200.31 ppm` (**1.60% relative difference**).
  - Because `Kepler-1 b` is bright (`PDCSAP_FLUX ~ 406,166 e-/s`, `OOT scatter = 88.16 ppm`), dividing `88.16 ppm` by $\sqrt{21}$ gave an artificially tiny uncertainty (`27.2 ppm`), inflating a 1.6% difference to `7.36 sigma`.
  - Sweeping duration across `[1.2, 1.5, 1.74, 2.0, 2.4] hr` caused the odd-even difference to flip sign (`+200 -> -581 -> +799 -> +27 -> -1,195 ppm`), proving it is **29.4-minute long-cadence phase-sampling jitter** across steep ingress/egress, not an alternating eclipsing binary.
  - **2D TPF Validation (`kplr011446443-2009131105131_lpd-targ.fits.gz`):** Difference-image centroid shift is `0.0813 px` (`< 0.35 px`), confirming the transit occurs on the target star.

### B. Kepler-2 b (HAT-P-7b, `KIC 10666592`, `KEPMAG = 9.71`)
- **Phase 5 Anomaly:** `secondary_snr = 12.04` (`sec/pri = 0.0179`), `centroid_shift_sigma = 19.30` (`0.000603 px`).
- **Actual Diagnostic Findings:**
  - **Planetary Occultation:** A secondary eclipse of `1.79%` of the primary depth (`~111 ppm`) at phase ~`0.5` on a bright ultra-hot Jupiter is consistent with **planetary thermal/reflected-light occultation**, not a stellar companion.
  - **Bright-Star Saturation:** At `KEPMAG = 9.71` (`PDCSAP_FLUX ~ 1,034,803 e-/s`), Kepler CCDs saturate and bleed charge along columns, making 1D `MOM_CENTR1/2` OOT scatter artificially small (`0.00154 px`).
  - **2D TPF Validation (`kplr010666592-2009131105131_lpd-targ.fits.gz`):** The 2D difference image directly shows saturated core pixels with bleed-trail dimming and a small centroid shift (`0.2049 px < 0.35 px`).

---

## 3. 2D Target Pixel File (TPF) Diagnostics (`src/vetting/tpf_analysis.py`)

Real Kepler `_lpd-targ.fits.gz` files were downloaded from NASA MAST for all 4 priority targets:

| Target | TPF File | `KEPMAG` | OOT Centroid `(x, y)` | Diff Centroid `(x, y)` | 2D Shift (`px`) | Interpretation |
| --- | --- | ---: | --- | --- | ---: | --- |
| **Kepler-1 b** | `kplr011446443-2009131105131_lpd-targ.fits.gz` | 11.338 | `(1.547, 1.564)` | `(1.466, 1.561)` | **0.0813** | On-target |
| **Kepler-2 b** | `kplr010666592-2009131105131_lpd-targ.fits.gz` | 9.710 | `(7.530, 5.479)` | `(7.479, 5.280)` | **0.2049** | On-target (saturated core visible) |
| **K00742.01 (FP-EB)** | `kplr010419211-2009166043257_lpd-targ.fits.gz` | 15.472 | `(1.682, 1.588)` | `(1.576, 1.535)` | **0.1186** | On-target EB (not background blend) |
| **K00803.01 (FP-NT)** | `kplr003554600-2009259160929_lpd-targ.fits.gz` | 15.559 | `(1.978, 1.132)` | `(2.598, 0.969)` | **0.6412** | **Off-target contaminating blend** |

4-panel TPF difference-image plots are saved under `experiments/raw_lightcurve/results/vetting_phase5_1/`.

---

## 4. Calibrated Vetting Rules Audit (`src/vetting/calibrated_vetting.py`)

| Diagnostic | Phase 5 Rule | Phase 5.1 Calibrated Rule & Justification |
| --- | --- | --- |
| **Odd/Even Depth** | `odd_even_sigma >= 3.0` | Requires **both** `odd_even_sigma >= 3.0` **and** `|odd - even| / mean_depth >= 0.05` (5%), preventing 30-min cadence sampling jitter on bright stars from triggering EB flags. |
| **Secondary Eclipse** | `sec_snr >= 4.0` & `ratio >= 0.05` | Explicitly classifies `ratio < 0.05` and `depth < 500 ppm` as `planetary_occultation_candidate` (`eb_suspicion = False`); deeper secondaries add `1.0` (`ratio < 0.20`) or `1.5` (`ratio >= 0.20`) to `eb_score`. |
| **1D & 2D Centroids** | 1D `centroid_shift_sigma >= 4.0` | Prefers 2D TPF (`tpf_shift_px >= 0.35` & `tpf_shift_sigma >= 3.5`); discounts 1D `MOM_CENTR` shifts `< 0.002 px` when `KEPMAG <= 11.3` due to CCD saturation. |
| **Decision Logic** | `eb_flags >= 2` or single strong flag | `eb_score >= 2.0` -> `POSSIBLE_ECLIPSING_BINARY`; conflicting/single borderline indicator (`0 < eb_score < 2.0`) -> `INCONCLUSIVE`. |

---

## 5. Phase 5 vs. Phase 5.1 Benchmark Comparison

From `experiments/raw_lightcurve/results/tables/vetting_comparison_phase5_vs_5_1.csv`:

| Target | Ref. Disp. | Phase 5 Assessment | Phase 5.1 Assessment | Changed? | Key Evidence |
| --- | --- | --- | --- | --- | --- |
| **Kepler-1 b** | `CONFIRMED` | `POSSIBLE_ECLIPSING_BINARY` | **`PLANETARY_TRANSIT_LIKE`** | Yes | 1.6% odd/even rel. diff + `tpf_px = 0.0813` |
| **Kepler-2 b** | `CONFIRMED` | `POSSIBLE_ECLIPSING_BINARY` | **`PLANETARY_TRANSIT_LIKE`** | Yes | Planetary occultation (`1.79%`) + `tpf_px = 0.2049` (saturated) |
| **Kepler-8 b** | `CONFIRMED` | `PLANETARY_TRANSIT_LIKE` | `PLANETARY_TRANSIT_LIKE` | No | Clean U-shape, no secondary, 1D centroid stable |
| **Kepler-660 b** | `CONFIRMED` | `PLANETARY_TRANSIT_LIKE` | `PLANETARY_TRANSIT_LIKE` | No | Clean U-shape, no secondary, 1D centroid stable |
| **K00914.01** | `CANDIDATE` | `PLANETARY_TRANSIT_LIKE` | `PLANETARY_TRANSIT_LIKE` | No | Clean U-shape, no secondary, 1D centroid stable |
| **K00742.01 (FP-EB)** | `FALSE POSITIVE` | `POSSIBLE_ECLIPSING_BINARY` | `POSSIBLE_ECLIPSING_BINARY` | No | V-shaped (`1.543`) + `SecSNR = 9.44` (`eb_score = 2.00`) |
| **K00803.01 (FP-NT)** | `FALSE POSITIVE` | `POSSIBLE_ECLIPSING_BINARY` | `POSSIBLE_ECLIPSING_BINARY` | No | **2D TPF shift `0.6412 px`** + V-shape + `Sec/Pri = 0.988` (`eb_score = 5.00`) |

---

## 6. Testing & Reproduction

- **Unit & Synthetic Tests (`pytest tests/ -v`):** **12/12 passed** in `5.17s` (3 Phase 4 + 5 Phase 5 + 4 new Phase 5.1 tests in `tests/test_vetting_phase5_1.py`).
- **Cached Phase 5.1 Benchmark Runtime:** `1.61s` across all 7 targets.

```powershell
cd experiments\raw_lightcurve
.\.venv\Scripts\python.exe -m pytest tests/ -v
.\.venv\Scripts\python.exe run_vetting_phase5_1.py
```
