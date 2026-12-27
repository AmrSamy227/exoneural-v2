# EXONEURAL — PHASE 2: SCIENTIFIC VALIDATION & MODEL RELIABILITY AUDIT

**Audit Date:** 2026-12-26  
**Scope:** `Notebook/ExoNeural.ipynb`, `Data/Kepler.csv`, `Data/K2.csv`, `Data/TESS.csv`, `web/backend/*.pkl`, and `web/backend/app.py`  
**Constraint:** Read-only scientific evaluation; no production `.pkl` artifacts or thresholds were modified.

---

## 1. Executive Summary

The deployed ExoNeural model (`web/backend/exoplanet_model_multiclass.pkl`) is a **31-feature LightGBM multiclass classifier** that classifies **Kepler Object of Interest (KOI) catalog records** into `FALSE POSITIVE` (0), `CANDIDATE` (1), and `CONFIRMED` (2).

Key scientific conclusions from reproducing the training pipeline and running independent held-out evaluations:

1. **The 96.31% full-dataset accuracy is NOT a valid generalization metric:** It included the 80% train+validation rows. On the **independent 20% held-out test split (`n = 1,913`)**, accuracy is **93.52%** (`LogLoss = 0.1699`, `weighted F1 = 0.9354`).
2. **Preprocessing leakage is absent, but two structural caveats exist:**
   - `SimpleImputer` and `StandardScaler` were fitted strictly on `X_train` (no preprocessing leakage).
   - **Host-star (`kepid`) overlap:** Row-level `train_test_split` placed `371` host stars in both `train+val` and `test` (`423 / 1,913` test rows = `22.1%`). However, 5-fold `StratifiedGroupKFold` grouped by `kepid` achieved **92.73% (±0.49%)** vs **92.89% (±0.43%)** for row-level `StratifiedKFold`, showing only a `0.16` percentage-point difference.
   - **Target-derived / vetting-pipeline features:** The 4 `koi_fpflag_*` columns (`nt`, `ss`, `co`, `ec`) plus `total_fp_flags` are outputs of the Kepler vetting pipeline. Removing them drops 5-fold `StratifiedGroupKFold` accuracy from **92.73%** to **76.65% (±1.31%)** — a **16.08 percentage-point** drop.
3. **Catalog Classification vs. Raw Transit Detection:** The model classifies pre-extracted KOI catalog parameters and vetting flags; it does **not** detect exoplanets from raw astronomical light curves.
4. **K2 and TESS are NOT compatible** with the current model (`0` exact `koi_*` column overlap, missing vetting flags and transit/stellar ratios).

---

## 2. Training Methodology

From `Notebook/ExoNeural.ipynb`:
- **Dataset:** `Data/Kepler.csv` (9,564 KOI records, 141 columns).
- **Target (`koi_disposition`):**
  - `FALSE POSITIVE` -> `0`: 4,839 records (50.6%)
  - `CANDIDATE` -> `1`: 1,979 records (20.7%)
  - `CONFIRMED` -> `2`: 2,746 records (28.7%)
- **Split Strategy:**
  - `train_test_split(..., test_size=0.2, random_state=42, stratify=y)` -> `7,651` `train+val` / `1,913` `test`.
  - `train_test_split(..., test_size=0.2, random_state=42, stratify=y_temp)` -> `6,120` `train` (64.0%) / `1,531` `val` (16.0%) / `1,913` `test` (20.0%).
- **Preprocessing:** `SimpleImputer(strategy='median')` and `StandardScaler()` fitted on `X_train` (`6,120` rows), then applied to `X_val` and `X_test`.
- **Model:** `LGBMClassifier(objective='multiclass', num_class=3, learning_rate=0.03, num_leaves=31, max_depth=6, min_child_samples=20, subsample=0.8, colsample_bytree=0.8, reg_alpha=0.1, reg_lambda=0.1, n_estimators=500, random_state=42)` with balanced `class_weight` and early stopping (`patience=50` on `X_val`, stopping at `best_iteration=262`).

---

## 3. Leakage Investigation

| Check | Result | Assessment |
| --- | --- | --- |
| **Preprocessing fit scope** | `imputer.fit(X_train)` and `scaler.fit(X_train_imputed)` | **No leakage** |
| **Exact duplicate feature rows** | `0` duplicates across all 9,564 rows | **No duplicate-row leakage** |
| **Same-star (`kepid`) split overlap** | `371` shared `kepid`s; `423/1,913` (`22.1%`) test rows share a host star with `train+val` | **Minor (~0.16% CV impact):** `StratifiedKFold` `92.89%` vs `StratifiedGroupKFold` `92.73%` |
| **Target/vetting-derived inputs** | `koi_fpflag_nt`, `koi_fpflag_ss`, `koi_fpflag_co`, `koi_fpflag_ec`, `total_fp_flags` | **Major scientific dependency:** Removing these drops `StratifiedGroupKFold` accuracy from **92.73%** to **76.65%** |
| **Full-dataset 96.31% metric** | Evaluated on all 9,564 rows (including 80% `train+val`) | **Invalid as generalization metric** (+2.79 pp above held-out test) |

---

## 4. Independent Evaluation Metrics

Reproducing the exact 31-feature split (`random_state=42`, `n_test = 1,913`) yielded **identical** results for both the deployed `web/backend/` artifacts and a freshly trained clean model:

- **Held-Out Test Accuracy:** `93.52%`
- **Multi-class Log Loss:** `0.1699`
- **Macro Avg F1:** `0.9131` | **Weighted Avg F1:** `0.9354`
- **5-Fold `StratifiedKFold` CV Accuracy:** `92.89% (±0.43%)`
- **5-Fold `StratifiedGroupKFold` (by `kepid`) CV Accuracy:** `92.73% (±0.49%)`
- **5-Fold `StratifiedGroupKFold` WITHOUT `koi_fpflag_*`:** `76.65% (±1.31%)`

---

## 5. Confusion Matrix & Per-Class Performance

Evaluated on the held-out test split (`n = 1,913`):

### Confusion Matrix (Rows = Actual, Columns = Predicted)

| Actual \ Predicted | FALSE POSITIVE (0) | CANDIDATE (1) | CONFIRMED (2) | Support |
| --- | ---: | ---: | ---: | ---: |
| **FALSE POSITIVE (0)** | **959** | 9 | 0 | 968 |
| **CANDIDATE (1)** | 2 | **342** | 52 | 396 |
| **CONFIRMED (2)** | 4 | 57 | **488** | 549 |

### Per-Class Metrics

| Class | Precision | Recall | F1-Score | Support |
| --- | ---: | ---: | ---: | ---: |
| `FALSE POSITIVE` | 0.9938 | 0.9907 | 0.9922 | 968 |
| `CANDIDATE` | 0.8382 | 0.8636 | 0.8507 | 396 |
| `CONFIRMED` | 0.9037 | 0.8889 | 0.8962 | 549 |

**Key Observations:**
- **False Positives:** `0` false positives were misclassified as `CONFIRMED`; `9` were misclassified as `CANDIDATE`.
- **Missed Confirmed Planets:** `57` of `549` (`10.38%`) confirmed exoplanets were downgraded to `CANDIDATE`, and `4` (`0.73%`) were misclassified as `FALSE POSITIVE`.
- **Class Imbalance:** `CANDIDATE` is the smallest class (`20.7%`) and has the lowest F1 (`0.8507`), with `52` candidates promoted to `CONFIRMED`.

---

## 6. Feature Engineering Verification

All 31 features in `web/backend/exoplanet_model_multiclass.pkl`, `imputer.pkl`, and `scaler.pkl` were verified against `Notebook/ExoNeural.ipynb` (Cell 20) and `scaler.pkl.mean_`:

- **25 Base Features (exact order):** `koi_period`, `koi_prad`, `koi_sma`, `koi_incl`, `koi_teq`, `koi_insol`, `koi_impact`, `koi_duration`, `koi_depth`, `koi_dor`, `koi_eccen`, `koi_ror`, `koi_steff`, `koi_slogg`, `koi_smet`, `koi_srad`, `koi_smass`, `koi_srho`, `koi_num_transits`, `koi_count`, `koi_model_snr`, `koi_fpflag_nt`, `koi_fpflag_ss`, `koi_fpflag_co`, `koi_fpflag_ec`.
- **6 Engineered Features:**
  1. `planet_star_radius_ratio = koi_prad / (koi_srad + 1e-10)`
  2. `period_duration_ratio = koi_period / (koi_duration + 1e-10)`
  3. `star_density_proxy = koi_smass / (koi_srad**3 + 1e-10)`
  4. `insol_teq_ratio = koi_insol / (koi_teq + 1e-10)`
  5. `signal_strength = koi_depth * koi_duration` (Verified against `web/backend/scaler.pkl` `mean_ = 155223.37`, matching `Kepler.csv` mean `170490.68`, NOT `koi_depth * koi_model_snr` whose mean is `44.12M`.)
  6. `total_fp_flags = koi_fpflag_nt + koi_fpflag_ss + koi_fpflag_co + koi_fpflag_ec`

**Retraining Assessment:** Because the corrected `signal_strength = koi_depth * koi_duration` matches the exact formula used to train `web/backend/exoplanet_model_multiclass.pkl` and `web/backend/scaler.pkl`, **retraining is not required** for the 31-feature Kepler KOI model.

---

## 7. Model & Artifact Consistency

| Artifact | `web/backend/` SHA-256 (prefix) | `Notebook/` SHA-256 (prefix) | Features | Consistent Set? |
| --- | --- | --- | ---: | --- |
| `exoplanet_model_multiclass.pkl` | `86b5ae1fc221a440` | `aae720f369af39be` | 31 | `web/backend/` forms a consistent 31-feature set |
| `imputer.pkl` | `cd4f548fd0a69a83` | `941c3c02be3ab509` | 31 | Matches `web/backend/` model |
| `scaler.pkl` | `6ace5231c97e3ecd` | `41802776110941d0` | 31 | `web/backend/` `signal_strength` mean = `155223.37`; `Notebook/` mean = `0.709` |
| `lightgbm_model.pkl` | Present in `web/backend/` | — | 9 | **Unused legacy artifact** (different schema) |

The `web/backend/` trio (`exoplanet_model_multiclass.pkl`, `imputer.pkl`, `scaler.pkl`) is internally consistent and reproduces the exact clean 31-feature training run (`93.52%` held-out accuracy). `Notebook/ExoNeural.ipynb` was later edited to drop `koi_eccen` (30 features), explaining why the `Notebook/` `.pkl` hashes differ.

---

## 8. Known-Object Validation & Probability Calibration

### Probability Calibration (Held-Out Test Set, `n = 1,913`)
- **10-Bin Expected Calibration Error (ECE):** `0.0078`
- **Multi-class Brier Score:** `0.0977`
- **Mean Predicted Confidence:** `0.9341` vs **Actual Accuracy:** `0.9352`
- **Interpretation:** On in-distribution Kepler KOI records, `predict_proba()` scores are well-calibrated and can legitimately be interpreted as class confidence.

### Known-Object Checks
| Object | In Held-Out Test? | Actual Disposition | Predicted Class | Probabilities `[FP, Cand, Conf]` |
| --- | --- | --- | --- | --- |
| `Kepler-22 b` | **Yes** (`in_test=True`) | `CONFIRMED` | `CONFIRMED` | `[0.0020, 0.1890, 0.8090]` |
| `Kepler-10 b` | No (`in_test=False`) | `CONFIRMED` | `CONFIRMED` | `[0.0015, 0.0883, 0.9102]` |
| `Kepler-186 f` | No (`in_test=False`) | `CONFIRMED` | `CONFIRMED` | `[0.0007, 0.1176, 0.8817]` |

---

## 9. Kepler / K2 / TESS Multi-Mission Compatibility

- **Exact `koi_*` Column Overlap:** `0 / 25` in `K2.csv`, `0 / 25` in `TESS.csv`.
- **Schema & Scientific Differences:**
  - `K2.csv` uses Exoplanet Archive planetary-system columns (`pl_orbper`, `pl_rade`, `pl_orbsmax`, `pl_eqt`, `pl_insol`, `st_teff`, `st_rad`, `st_mass`, `disposition` including `REFUTED`) and lacks Kepler vetting flags (`koi_fpflag_*`), `koi_dor`, `koi_ror`, `koi_num_transits`, and `koi_model_snr`.
  - `TESS.csv` uses TOI columns (`pl_orbper`, `pl_trandurh`, `pl_trandep`, `pl_rade`, `pl_eqt`, `st_teff`, `st_rad`, `tfopwg_disp` with `PC/FP/CP/KP/APC/FA`) and likewise lacks `koi_fpflag_*`, `koi_sma`, `koi_incl`, `koi_impact`, `koi_dor`, `koi_ror`, `koi_smet`, `koi_smass`, `koi_srho`, and `koi_model_snr`.
- **Conclusion:** Simply renaming columns is scientifically invalid because key transit geometry, stellar density, and Kepler-specific vetting flags do not exist in K2 or TESS. Separate mission-specific models (or a shared physical-feature subset trained without `koi_fpflag_*`) are required.

---

## 10. Scientific Limitations

1. **Catalog Vetting Classifier, Not Raw Light-Curve Detector:** The model classifies pre-tabulated KOI catalog parameters and relies heavily on Kepler Robovetter false-positive flags (`92.73%` -> `76.65%` without them).
2. **Kepler-Only Generalization:** Trained exclusively on `Data/Kepler.csv`; cannot be applied to `K2.csv`, `TESS.csv`, or unvetted raw light curves without retraining on common physical features.
3. **UI Model-Selection Mismatch:** The frontend still presents `XGBoost`, `RandomForest`, and `Ensemble` options, whereas the backend only executes `LightGBM`.

---

## 11. Recommended Next Steps

1. **Clarify Scientific Scope in UI/Docs:** Explicitly label ExoNeural as a **Kepler KOI Catalog Classifier** (not a raw light-curve transit detector) and disable or implement the non-LightGBM model options in `PredictionForm.tsx`.
2. **Train a Vetting-Flag-Free Physical Model (Optional):** If cross-mission (`Kepler` + `K2` + `TESS`) inference is desired, train a dedicated model on harmonized physical/transit features without `koi_fpflag_*` using `StratifiedGroupKFold` by host star.
3. **Sync Notebook & Production Artifacts:** Update `Notebook/ExoNeural.ipynb` so it reproduces the exact 31-feature `web/backend/` pipeline (including `koi_eccen`) or re-export a unified versioned artifact bundle.
4. **Production Hardening:** Configure Redis for `Flask-Limiter` when running multiple Gunicorn workers and verify environment parity on Render/Vercel.
