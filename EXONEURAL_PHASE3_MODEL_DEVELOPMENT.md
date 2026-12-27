# EXONEURAL — PHASE 3: PHOTOMETRY-DRIVEN DETECTION MODEL

**Date:** 2026-12-26  
**Experimental Code & Artifacts:** `experiments/photometry_model/` (`train_photometry.py`, `lgbm_photometry.pkl`, `rf_photometry.pkl`, `imputer_photometry.pkl`, `scaler_photometry.pkl`, `metrics_comparison.json`)  
**Production Impact:** None — all production `.pkl` files in `web/backend/` and API endpoints remain unchanged.

---

## 1. Executive Summary

Phase 2 showed that removing Kepler Robovetter vetting flags (`koi_fpflag_*` and `total_fp_flags`) from the baseline 31-feature model caused 5-fold `StratifiedGroupKFold` accuracy to drop from **92.73%** to **76.65%**.

In Phase 3, we built an isolated, photometry-driven experimental pipeline (`experiments/photometry_model/train_photometry.py`) using **34 genuine orbital, transit, stellar, event-statistic, and pixel-centroid features** from `Data/Kepler.csv` — with **zero** vetting flags (`koi_fpflag_*`) and **zero** system-multiplicity/post-classification metadata (`koi_count`, `koi_score`, `koi_pdisposition`).

Evaluated on the **exact same held-out test set (`n = 1,913`)** as the baseline model:
- **Experimental LightGBM:** **83.43%** accuracy (`Macro F1 = 0.8082`, `Weighted F1 = 0.8366`, `5-fold GroupKFold = 84.02% ± 0.86%`).
- **Experimental RandomForest:** **83.74%** accuracy (`Macro F1 = 0.8067`, `Weighted F1 = 0.8356`, `5-fold GroupKFold = 83.89% ± 1.01%`).
- This recovers **+7.37 percentage points** over simply dropping `koi_fpflag_*` from the baseline (`76.65%` -> `84.02%`), while eliminating target-proxy dependence on Robovetter flags.

---

## 2. Feature Selection Rationale

### Included Features (27 Base + 7 Engineered = 34 Features)

| Category | Features | Scientific Justification |
| --- | --- | --- |
| **Orbital & Transit Geometry (12)** | `koi_period`, `koi_prad`, `koi_sma`, `koi_incl`, `koi_teq`, `koi_insol`, `koi_impact`, `koi_duration`, `koi_depth`, `koi_dor`, `koi_eccen`, `koi_ror` | Physical transit shape, depth, duration, and orbital geometry from light-curve model fits |
| **Stellar Properties (6)** | `koi_steff`, `koi_slogg`, `koi_smet`, `koi_srad`, `koi_smass`, `koi_srho` | Host star temperature, surface gravity, metallicity, radius, mass, and density |
| **Photometric Event Statistics & Magnitude (6)** | `koi_num_transits`, `koi_model_snr`, `koi_max_sngle_ev`, `koi_max_mult_ev`, `koi_bin_oedp_sig`, `koi_kepmag` | Transit SNR, Single/Multiple Event Statistics (SES/MES), odd-even transit depth comparison statistic, and Kepler-band magnitude |
| **Difference-Image Pixel Centroids (3)** | `koi_fwm_stat_sig`, `koi_dicco_msky`, `koi_dikco_msky` | Direct astrometric/photometric centroid offsets measured from target pixel files (helps distinguish background eclipsing binaries without using binary vetting flags) |
| **Engineered Physical Ratios (7)** | `planet_star_radius_ratio`, `period_duration_ratio`, `star_density_proxy`, `insol_teq_ratio`, `signal_strength` (`koi_depth * koi_duration`), `duty_cycle` (`(koi_duration / 24) / koi_period`), `ses_mes_ratio` (`koi_max_sngle_ev / koi_max_mult_ev`) | Dimensionless transit geometry, transit duty cycle, and single-vs-multi-event consistency |

### Excluded Features & Justification

- **`koi_fpflag_nt`, `koi_fpflag_ss`, `koi_fpflag_co`, `koi_fpflag_ec`, `total_fp_flags`:** Binary Robovetter/human vetting decisions (label proxies).
- **`koi_disposition`, `koi_pdisposition`, `koi_score`, `koi_vet_stat`, `koi_vet_date`, `koi_disp_prov`, `koi_comment`:** Target labels, vetting disposition scores, and post-classification metadata.
- **`koi_count`:** Multiplicity count of planets in the system, which reflects how many KOIs survived vetting.
- **`rowid`, `kepid`, `kepoi_name`, `kepler_name`, `ra`, `dec`:** Catalog identifiers and sky coordinates.

---

## 3. Experimental Training Methodology

- **Dataset & Split:** `Data/Kepler.csv` (`9,564` rows) split with `random_state=42`, `stratify=y` into the **identical** `train` (`6,120`), `val` (`1,531`), and `test` (`1,913`) indices used by the baseline model.
- **Leakage-Free Preprocessing:** `SimpleImputer(strategy="median")` and `StandardScaler()` fitted strictly on `X_train` (`6,120` rows), then applied to `X_val` and `X_test`.
- **Models Evaluated:**
  1. `LGBMClassifier` (`objective='multiclass'`, `learning_rate=0.03`, `max_depth=6`, `num_leaves=31`, balanced `class_weight`, early stopping on `X_val` at `best_iteration=338`).
  2. `RandomForestClassifier` (`n_estimators=400`, `max_depth=18`, `min_samples_leaf=3`, `class_weight='balanced'`, `random_state=42`).
- **Grouped Cross-Validation:** 5-fold `StratifiedGroupKFold` grouped by `kepid` to prevent same-star leakage across folds.

---

## 4. Same-Test-Set Comparison (`n = 1,913`)

| Metric | Baseline LightGBM (31 feat, w/ `fpflag`) | Experimental LightGBM (34 feat, no `fpflag`) | Experimental RandomForest (34 feat, no `fpflag`) |
| --- | ---: | ---: | ---: |
| **Test Accuracy** | **93.52%** | 83.43% | 83.74% |
| **5-Fold `StratifiedGroupKFold`** | 92.73% (±0.49%) | **84.02%** (±0.86%) | 83.89% (±1.01%) |
| **Macro Precision** | 0.9119 | 0.7995 | 0.8091 |
| **Macro Recall** | 0.9144 | 0.8151 | 0.8078 |
| **Macro F1** | 0.9131 | 0.8082 | 0.8067 |
| **Weighted F1** | 0.9354 | 0.8366 | 0.8356 |
| **Recall: `FALSE POSITIVE`** | 99.07% | 85.33% | 87.40% |
| **Recall: `CANDIDATE`** | 86.36% | 67.93% | 61.87% |
| **Recall: `CONFIRMED`** | 88.89% | **91.26%** | **93.08%** |
| **FP -> `CONFIRMED` Count** | **0** / 968 (0.00%) | 13 / 968 (1.34%) | 17 / 968 (1.76%) |
| **Overall FP Misclass. Rate** | 0.93% | 14.67% | 12.60% |
| **Log Loss** | 0.1699 | 0.3893 | 0.4039 |
| **10-Bin ECE** | 0.0078 | 0.0328 | 0.0444 |
| **Multiclass Brier Score** | 0.0977 | 0.2286 | 0.2316 |

### Confusion Matrices (`[FP, Cand, Conf]`)

- **Baseline LightGBM:** `[[959, 9, 0], [2, 342, 52], [4, 57, 488]]`
- **Experimental LightGBM:** `[[826, 129, 13], [74, 269, 53], [11, 37, 501]]`
- **Experimental RandomForest:** `[[846, 105, 17], [96, 245, 55], [18, 20, 511]]`

### Key Trade-Offs & Top Features

- **Confirmed Planet Recall Improved:** Both photometry-driven models achieved higher `CONFIRMED` recall (`91.26%` LightGBM, `93.08%` RF) than the baseline (`88.89%`).
- **False-Positive Separation Trade-Off:** Without `koi_fpflag_*`, overall FP misclassification rose from `0.93%` to `14.67%` (LightGBM) / `12.60%` (RF), though severe `FP -> CONFIRMED` errors remained low (`1.34%` / `1.76%` of FPs). Most FP errors went to `CANDIDATE` (`129` / `105`), which is scientifically safer than falsely confirming them.
- **Top 10 Features (Experimental LightGBM):** `koi_dikco_msky` (1521), `koi_model_snr` (1413), `koi_max_mult_ev` (1204), `koi_duration` (1162), `koi_kepmag` (1159), `koi_prad` (1148), `koi_dicco_msky` (1133), `koi_srho` (1106), `koi_impact` (1101), `ses_mes_ratio` (1079).

---

## 5. Raw Light Curve Data Availability & Proposed Pipeline

### Local Data Inspection
- `Data/` contains **only** catalog-level CSV tables (`Kepler.csv`, `K2.csv`, `TESS.csv`).
- **No raw time-series light curves** (e.g., `.fits` flux/time arrays from Kepler Q1–Q17 DR25, K2, or TESS SPOC/QLP) exist anywhere in the repository.

### Authoritative Archive & Proposed Experimental Architecture *(Not Implemented)*

To perform genuine **raw light-curve transit detection**, light curves must be acquired from **NASA MAST** (`https://mast.stsci.edu` via `lightkurve` or `astroquery.mast`) for Kepler `KIC` / K2 `EPIC` / TESS `TIC` targets:

1. **Ingestion:** Fetch `PDCSAP_FLUX` and `SAP_FLUX` time series per quarter/sector from MAST FITS files.
2. **Quality & Outlier Filtering:** Apply mission `QUALITY` bitmasks, remove `NaN`/infinite cadences, and clip non-physical positive flux spikes.
3. **Detrending:** Remove stellar rotation and instrumental systematics using Savitzky-Golay / biweight (`wotan`) or Gaussian-process detrending while preserving transit-scale dips.
4. **Transit Signal Search:** Run **Box Least Squares (BLS)** or **Transit Least Squares (TLS)** periodograms to identify periodic transit candidates (`period`, `t0`, `duration`, `depth`, `SDE`/`SNR`).
5. **Transit Feature Extraction:** Compute phase-folded odd/even depth differences, secondary-eclipse checks, V-shape vs U-shape transit fit (`koi_impact`, `koi_ror`), and pixel-level centroid shifts from Target Pixel Files (TPFs).
6. **Candidate Classification:** Feed extracted physical transit + TPF features (or a 1D-CNN / Transformer directly on phase-folded global + local views) into a calibrated classifier.

---

## 6. Limitations & Recommended Next Steps

1. **Do Not Replace Production Yet:** Keep `web/backend/exoplanet_model_multiclass.pkl` as the production baseline for Kepler KOI catalog classification (`0` FP->Confirmed errors on test), while keeping `experiments/photometry_model/` as the vetting-independent benchmark.
2. **Probability Calibration for Experimental Model:** Apply `CalibratedClassifierCV` (isotonic/Platt) if deploying the photometry-driven model, as its ECE (`0.0328`) is higher than the baseline (`0.0078`).
3. **Acquire Real Light Curves for Phase 4:** Download a benchmark subset of Kepler Q1–Q17 DR25 FITS light curves from NASA MAST to prototype and validate the BLS/TLS + 1D-CNN raw-signal detection pipeline.
