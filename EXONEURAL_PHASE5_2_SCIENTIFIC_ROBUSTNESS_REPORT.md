# EXONEURAL — PHASE 5.2: SCIENTIFIC ROBUSTNESS, CENTROID UNCERTAINTY & FALSE-POSITIVE TAXONOMY REPORT

**Date:** 2026-12-26  
**Code & Outputs:** `experiments/raw_lightcurve/src/vetting/odd_even_v2.py`, `tpf_analysis_v2.py`, `taxonomy_vetting.py`, `run_vetting_phase5_2.py`, `results/tables/vetting_results_phase5_2.csv`, `vetting_comparison_phase5_1_vs_5_2.csv`  
**Preservation:** All Phase 4, Phase 5, Phase 5.1, Phase 3, and production `web/backend/` files remain untouched.

---

## 1. Executive Summary

Phase 5.2 audited the statistical foundations of Phase 5.1, replaced cadence-level odd/even errors with **event-level uncertainties**, replaced heuristic 2D TPF uncertainties with **frame-level bootstrap uncertainties (`n_boot = 200`)**, and introduced a **6-class false-positive taxonomy** that separates on-target eclipsing binaries, background eclipsing binaries, and unidentified off-target contaminants.

All **15/15 unit and synthetic tests** pass (`12.88s`), and the 7-target benchmark completed in `5.52s`.

---

## 2. Kepler-1 b Odd/Even Arithmetic & Statistical Audit

### Verified Finding: Origin of the `27.2 ppm` vs `19.23 ppm` Discrepancy
- `88.16 / sqrt(21) = 19.238 ppm` is the standard error of a **single** set (odd or even) of `21` cadences.
- In `src/vetting/odd_even.py`, the combined uncertainty of `|odd - even|` was computed as $\sqrt{19.238^2 + 19.238^2} = 19.238\sqrt{2} = 27.207\text{ ppm}$.
- The Phase 5.1 report prose omitted the $\sqrt{2}$ factor when writing `88.16 / sqrt(21) = 27.2 ppm`.

### Verified Finding: Event-Level vs. Cadence-Level Uncertainty (`src/vetting/odd_even_v2.py`)
Cadence-level OOT scatter (`88.16 ppm`) treats all `21` in-transit cadences as independent, ignoring **correlated transit-to-transit variance** caused by 29.4-minute cadence phase sampling across steep ingress/egress. Computing per-transit median depths across `N_odd` and `N_even` events and propagating `std(events) / sqrt(N_events)`:

| Target | `N_odd / N_even` Events | Event-Level Odd/Even ($\sigma$) | Event Unc. (ppm) | Cadence-Level ($\sigma$) |
| --- | :---: | ---: | ---: | ---: |
| **Kepler-1 b** | `9 / 9` | **0.69** | 656.03 | 7.36 |
| **Kepler-2 b** | `9 / 10` | **0.09** | 147.80 | 2.51 |
| **Kepler-8 b** | `6 / 6` | **0.10** | 254.68 | 2.47 |
| **Kepler-660 b** | `5 / 7` | **0.61** | 139.35 | 0.13 |
| **K00914.01 (Cand)** | `11 / 10` | **1.24** | 143.30 | 0.85 |
| **K00742.01 (FP-EB)** | `5 / 5` | **0.05** | 607.03 | 0.36 |
| **K00803.01 (FP-NT)** | `12 / 11` | **0.11** | 109.41 | 0.32 |

**Result:** On `Kepler-1 b`, event-level uncertainty (`656.03 ppm`) naturally reduces `odd_even_sigma` from `7.36` to **`0.69 sigma`** without any threshold tuning.

---

## 3. 2D TPF Centroid Bootstrap Uncertainty Audit (`src/vetting/tpf_analysis_v2.py`)

Replacing the Phase 5.1 heuristic (`0.5 / diff_snr`) with a **200-sample frame-level bootstrap** over in-transit and out-of-transit TPF frames (plus background subtraction outside the optimal aperture and explicit pixel saturation checks `max_pixel > 1.5e5` or `KEPMAG <= 11.3`):

| Target | TPF Shift (px) | Bootstrap Unc. (px) | Bootstrap $\sigma$ | Saturated? | Interpretation |
| --- | ---: | ---: | ---: | :---: | --- |
| **Kepler-1 b** | 0.0813 | 0.1991 | **0.54** | No | Consistent with target position |
| **Kepler-2 b** | 0.2049 | 0.0817 | 3.61 | **Yes** (`Kp=9.71`) | Saturated core pixels distort difference centroid |
| **K00742.01 (FP-EB)** | 0.1186 | 0.2674 | **1.39** | No | On-target eclipsing binary |
| **K00803.01 (FP-NT)** | **0.6412** | 0.3025 | **2.92** | No | Off-target shift (`1D MOM_CENTR = 32.32 sigma`) |

---

## 4. 6-Class False-Positive Taxonomy & K00803.01 Investigation

Implemented in `src/vetting/taxonomy_vetting.py`:
- `PLANETARY_TRANSIT_LIKE`
- `POSSIBLE_ECLIPSING_BINARY`
- `POSSIBLE_BACKGROUND_ECLIPSING_BINARY`
- `POSSIBLE_OFF_TARGET_CONTAMINANT`
- `POSSIBLE_INSTRUMENTAL_ARTIFACT`
- `INCONCLUSIVE`

### K00803.01 (`KIC 3554600`) Evaluation
- **Observed Diagnostics (without reading catalog flags):**
  - 2D TPF shift = `0.6412 ± 0.3025 px` (`2.92 sigma`) AND 1D `MOM_CENTR` shift = `0.003015 px` (`32.32 sigma`) -> strong off-target evidence.
  - Transit shape = `V-shaped` (`v_shape_ratio = 1.601`) + deep secondary (`SecSNR = 9.40`, `Sec/Pri = 0.9878`) -> `eb_score = 2.50`.
  - **Phase 5.2 Classification:** **`POSSIBLE_BACKGROUND_ECLIPSING_BINARY`** (upgraded from generic `POSSIBLE_ECLIPSING_BINARY` in Phase 5.1).
- **Retrospective Catalog Check:** `Data/Kepler.csv` lists `koi_fpflag_nt = 1` and **`koi_fpflag_co = 1`** (Centroid Offset False Positive Flag), independently corroborating our off-target centroid detection.

---

## 5. Seven-Target Benchmark Summary (`vetting_results_phase5_2.csv`)

| Target | Ref. Disp. | Phase 5.1 | Phase 5.2 | Key Evidence |
| --- | --- | --- | --- | --- |
| **Kepler-1 b** | `CONFIRMED` | `PLANETARY_TRANSIT_LIKE` | `PLANETARY_TRANSIT_LIKE` | `event_OE = 0.69 sig`, `TPF = 0.081 px (0.54 sig)` |
| **Kepler-2 b** | `CONFIRMED` | `PLANETARY_TRANSIT_LIKE` | `PLANETARY_TRANSIT_LIKE` | Planetary occultation (`1.79%`), saturated TPF caution |
| **Kepler-8 b** | `CONFIRMED` | `PLANETARY_TRANSIT_LIKE` | `PLANETARY_TRANSIT_LIKE` | `event_OE = 0.10 sig`, 1D centroid stable (no TPF) |
| **Kepler-660 b** | `CONFIRMED` | `PLANETARY_TRANSIT_LIKE` | `PLANETARY_TRANSIT_LIKE` | `event_OE = 0.61 sig`, 1D centroid stable (no TPF) |
| **K00914.01** | `CANDIDATE` | `PLANETARY_TRANSIT_LIKE` | `PLANETARY_TRANSIT_LIKE` | `event_OE = 1.24 sig`, 1D centroid stable (no TPF) |
| **K00742.01 (FP-EB)** | `FALSE POSITIVE` | `POSSIBLE_ECLIPSING_BINARY` | `POSSIBLE_ECLIPSING_BINARY` | `V-shape = 1.54`, `SecSNR = 9.44`, `TPF = 0.119 px (1.39 sig)` |
| **K00803.01 (FP-NT)** | `FALSE POSITIVE` | `POSSIBLE_ECLIPSING_BINARY` | **`POSSIBLE_BACKGROUND_ECLIPSING_BINARY`** | `TPF = 0.641 px (2.92 sig)`, `1D = 32.3 sig`, `V-shape = 1.60`, `Sec/Pri = 0.99` |

---

## 6. Epistemic Distinction: Verified vs. Unresolved & Limitations

1. **Verified Findings:** Event-level odd/even uncertainty resolves `Kepler-1 b`'s `7.36 -> 0.69 sigma` artifact; 2D TPF bootstrap confirms `K00803.01`'s off-target offset (`0.641 px`) and `Kepler-2 b`'s CCD saturation.
2. **Plausible Interpretations:** `K00803.01` is consistent with a background eclipsing binary or off-target blend; `Kepler-2 b`'s `1.79%` secondary is consistent with hot-Jupiter thermal/reflected occultation.
3. **Unresolved Uncertainties:** `Kepler-8 b`, `Kepler-660 b`, and `K00914.01` still lack 2D TPFs in this run; `K00803.01`'s 2D bootstrap significance (`2.92 sigma`) is noisy due to faintness (`Kp = 15.56`, `323 ppm`).
4. **Benchmark Expansion Limitation:** Expanding to new uncached MAST targets was not executed in this phase due to MAST CAOM query latency (`~3–6 min` per target); an **Expanded Blind Benchmark** on unseen Kepler targets is the recommended next step.

---

## 7. Testing & Reproduction

- **All Tests (`pytest tests/ -v`):** **15/15 passed** in `12.88s` (Phase 4 + Phase 5 + Phase 5.1 + Phase 5.2 in `tests/test_vetting_phase5_2.py`).

```powershell
cd experiments\raw_lightcurve
.\.venv\Scripts\python.exe -m pytest tests/ -v
.\.venv\Scripts\python.exe run_vetting_phase5_2.py
```
