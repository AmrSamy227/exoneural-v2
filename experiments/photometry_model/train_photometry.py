#!/usr/bin/env python3
"""
ExoNeural Phase 3: Photometry-Driven Experimental Detection Pipeline
Excludes all koi_fpflag_* vetting flags and post-classification metadata.
Evaluates LightGBM and RandomForest on the exact same held-out test split (n=1,913)
as the production baseline model, plus 5-fold StratifiedGroupKFold by kepid.
"""

import json
import os
import warnings
import joblib
import numpy as np
import pandas as pd
import lightgbm as lgb
from lightgbm import LGBMClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedGroupKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_class_weight

warnings.filterwarnings("ignore")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_PATH = os.path.join(ROOT_DIR, "Data", "Kepler.csv")
BACKEND_DIR = os.path.join(ROOT_DIR, "web", "backend")
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

DISP_MAP = {"FALSE POSITIVE": 0, "CANDIDATE": 1, "CONFIRMED": 2}
CLASS_NAMES = ["FALSE POSITIVE", "CANDIDATE", "CONFIRMED"]

# Genuine photometric, transit, stellar, and difference-image measurements (NO vetting flags)
PHOTOMETRY_BASE_COLS = [
    # Orbital & transit geometry
    "koi_period", "koi_prad", "koi_sma", "koi_incl", "koi_teq",
    "koi_insol", "koi_impact", "koi_duration", "koi_depth", "koi_dor",
    "koi_eccen", "koi_ror",
    # Stellar properties
    "koi_steff", "koi_slogg", "koi_smet", "koi_srad", "koi_smass", "koi_srho",
    # Transit signal-to-noise & photometric event statistics
    "koi_num_transits", "koi_model_snr", "koi_max_sngle_ev", "koi_max_mult_ev",
    "koi_bin_oedp_sig", "koi_kepmag",
    # Pixel/centroid photometric offsets (measured from target pixel files, not vetting flags)
    "koi_fwm_stat_sig", "koi_dicco_msky", "koi_dikco_msky",
]

BASELINE_BASE_COLS = [
    "koi_period", "koi_prad", "koi_sma", "koi_incl", "koi_teq",
    "koi_insol", "koi_impact", "koi_duration", "koi_depth", "koi_dor",
    "koi_eccen", "koi_ror", "koi_steff", "koi_slogg", "koi_smet",
    "koi_srad", "koi_smass", "koi_srho", "koi_num_transits", "koi_count",
    "koi_model_snr", "koi_fpflag_nt", "koi_fpflag_ss", "koi_fpflag_co",
    "koi_fpflag_ec",
]


def engineer_photometry_features(df: pd.DataFrame) -> pd.DataFrame:
    d = df[PHOTOMETRY_BASE_COLS].copy()
    eps = 1e-10
    d["planet_star_radius_ratio"] = d["koi_prad"] / (d["koi_srad"] + eps)
    d["period_duration_ratio"] = d["koi_period"] / (d["koi_duration"] + eps)
    d["star_density_proxy"] = d["koi_smass"] / (d["koi_srad"] ** 3 + eps)
    d["insol_teq_ratio"] = d["koi_insol"] / (d["koi_teq"] + eps)
    d["signal_strength"] = d["koi_depth"] * d["koi_duration"]
    d["duty_cycle"] = (d["koi_duration"] / 24.0) / (d["koi_period"] + eps)
    d["ses_mes_ratio"] = d["koi_max_sngle_ev"] / (d["koi_max_mult_ev"] + eps)
    return d


def engineer_baseline_features(df: pd.DataFrame) -> pd.DataFrame:
    d = df[BASELINE_BASE_COLS].copy()
    eps = 1e-10
    d["planet_star_radius_ratio"] = d["koi_prad"] / (d["koi_srad"] + eps)
    d["period_duration_ratio"] = d["koi_period"] / (d["koi_duration"] + eps)
    d["star_density_proxy"] = d["koi_smass"] / (d["koi_srad"] ** 3 + eps)
    d["insol_teq_ratio"] = d["koi_insol"] / (d["koi_teq"] + eps)
    d["signal_strength"] = d["koi_depth"] * d["koi_duration"]
    d["total_fp_flags"] = (
        d["koi_fpflag_nt"] + d["koi_fpflag_ss"] + d["koi_fpflag_co"] + d["koi_fpflag_ec"]
    )
    return d


def compute_ece(probs: np.ndarray, preds: np.ndarray, y_true: np.ndarray, n_bins: int = 10) -> float:
    conf = probs.max(axis=1)
    corr = (preds == y_true).astype(float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        m = (conf > bins[i]) & (conf <= bins[i + 1])
        if m.sum() > 0:
            ece += (m.sum() / len(conf)) * abs(corr[m].mean() - conf[m].mean())
    return float(ece)


def evaluate_predictions(name: str, y_true: np.ndarray, preds: np.ndarray, probs: np.ndarray) -> dict:
    cm = confusion_matrix(y_true, preds)
    fp_total = cm[0].sum()
    fp_as_confirmed = int(cm[0, 2])
    fp_rate_overall = float((cm[0, 1] + cm[0, 2]) / fp_total) if fp_total else 0.0
    brier = float(np.mean(np.sum((probs - np.eye(3)[y_true]) ** 2, axis=1)))
    ece = compute_ece(probs, preds, y_true)
    per_class_recall = recall_score(y_true, preds, average=None)

    return {
        "model": name,
        "accuracy": round(float(accuracy_score(y_true, preds)), 4),
        "macro_precision": round(float(precision_score(y_true, preds, average="macro")), 4),
        "macro_recall": round(float(recall_score(y_true, preds, average="macro")), 4),
        "macro_f1": round(float(f1_score(y_true, preds, average="macro")), 4),
        "weighted_f1": round(float(f1_score(y_true, preds, average="weighted")), 4),
        "per_class_recall": {
            CLASS_NAMES[i]: round(float(per_class_recall[i]), 4) for i in range(3)
        },
        "fp_misclassified_as_confirmed": fp_as_confirmed,
        "fp_misclassification_rate": round(fp_rate_overall, 4),
        "log_loss": round(float(log_loss(y_true, probs)), 4),
        "ece_10bin": round(ece, 4),
        "brier_score": round(brier, 4),
        "confusion_matrix": cm.tolist(),
        "classification_report": classification_report(y_true, preds, target_names=CLASS_NAMES, digits=4),
    }


def main():
    df = pd.read_csv(DATA_PATH, comment="#", low_memory=False)
    y = df["koi_disposition"].map(DISP_MAP)
    groups = df["kepid"]

    X_base = engineer_baseline_features(df)
    X_phot = engineer_photometry_features(df)

    # Exact same split indices as the baseline model (random_state=42, stratify=y)
    idx_all = np.arange(len(df))
    idx_temp, idx_test = train_test_split(idx_all, test_size=0.2, random_state=42, stratify=y)
    idx_train, idx_val = train_test_split(idx_temp, test_size=0.2, random_state=42, stratify=y.iloc[idx_temp])

    y_train = y.iloc[idx_train].values
    y_val = y.iloc[idx_val].values
    y_test = y.iloc[idx_test].values

    # 1. Baseline model evaluation on idx_test
    b_imp = joblib.load(os.path.join(BACKEND_DIR, "imputer.pkl"))
    b_scl = joblib.load(os.path.join(BACKEND_DIR, "scaler.pkl"))
    b_mod = joblib.load(os.path.join(BACKEND_DIR, "exoplanet_model_multiclass.pkl"))
    Xb_test_i = pd.DataFrame(b_imp.transform(X_base.iloc[idx_test]), columns=X_base.columns)
    Xb_test_s = pd.DataFrame(b_scl.transform(Xb_test_i), columns=X_base.columns)
    baseline_metrics = evaluate_predictions(
        "Baseline LightGBM (31 features, with koi_fpflag_*)",
        y_test,
        b_mod.predict(Xb_test_s),
        b_mod.predict_proba(Xb_test_s),
    )

    # 2. Experimental photometry-driven preprocessing (fit strictly on train)
    X_tr = X_phot.iloc[idx_train]
    X_va = X_phot.iloc[idx_val]
    X_te = X_phot.iloc[idx_test]

    imputer = SimpleImputer(strategy="median").fit(X_tr)
    X_tr_i = pd.DataFrame(imputer.transform(X_tr), columns=X_phot.columns, index=X_tr.index)
    X_va_i = pd.DataFrame(imputer.transform(X_va), columns=X_phot.columns, index=X_va.index)
    X_te_i = pd.DataFrame(imputer.transform(X_te), columns=X_phot.columns, index=X_te.index)

    scaler = StandardScaler().fit(X_tr_i)
    X_tr_s = pd.DataFrame(scaler.transform(X_tr_i), columns=X_phot.columns, index=X_tr.index)
    X_va_s = pd.DataFrame(scaler.transform(X_va_i), columns=X_phot.columns, index=X_va.index)
    X_te_s = pd.DataFrame(scaler.transform(X_te_i), columns=X_phot.columns, index=X_te.index)

    classes = np.unique(y_train)
    cw = dict(zip(classes, compute_class_weight("balanced", classes=classes, y=y_train)))

    # Model A: Experimental LightGBM (photometry-driven)
    lgbm_exp = LGBMClassifier(
        objective="multiclass",
        num_class=3,
        metric="multi_logloss",
        learning_rate=0.03,
        num_leaves=31,
        max_depth=6,
        min_child_samples=20,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_alpha=0.1,
        reg_lambda=0.1,
        class_weight=cw,
        n_estimators=800,
        random_state=42,
        verbose=-1,
    )
    lgbm_exp.fit(
        X_tr_s, y_train,
        eval_set=[(X_va_s, y_val)],
        callbacks=[lgb.early_stopping(50, verbose=False)],
    )
    lgbm_metrics = evaluate_predictions(
        f"Experimental LightGBM (34 photometry features, no fpflags, iter={lgbm_exp.best_iteration_})",
        y_test,
        lgbm_exp.predict(X_te_s),
        lgbm_exp.predict_proba(X_te_s),
    )

    # Model B: Experimental RandomForest (photometry-driven)
    rf_exp = RandomForestClassifier(
        n_estimators=400,
        max_depth=18,
        min_samples_leaf=3,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    rf_exp.fit(X_tr_s, y_train)
    rf_metrics = evaluate_predictions(
        "Experimental RandomForest (34 photometry features, no fpflags)",
        y_test,
        rf_exp.predict(X_te_s),
        rf_exp.predict_proba(X_te_s),
    )

    # 3. 5-fold StratifiedGroupKFold (grouped by kepid) on full dataset
    sgkf = StratifiedGroupKFold(n_splits=5)
    lgbm_pipe = Pipeline([
        ("imp", SimpleImputer(strategy="median")),
        ("scl", StandardScaler()),
        ("clf", LGBMClassifier(
            objective="multiclass", num_class=3, learning_rate=0.03, num_leaves=31,
            max_depth=6, min_child_samples=20, subsample=0.8, colsample_bytree=0.8,
            reg_alpha=0.1, reg_lambda=0.1, class_weight="balanced",
            n_estimators=lgbm_exp.best_iteration_, random_state=42, verbose=-1,
        )),
    ])
    rf_pipe = Pipeline([
        ("imp", SimpleImputer(strategy="median")),
        ("scl", StandardScaler()),
        ("clf", RandomForestClassifier(
            n_estimators=400, max_depth=18, min_samples_leaf=3,
            class_weight="balanced", random_state=42, n_jobs=-1,
        )),
    ])
    lgbm_gkf = cross_val_score(lgbm_pipe, X_phot, y, groups=groups, cv=sgkf, scoring="accuracy")
    rf_gkf = cross_val_score(rf_pipe, X_phot, y, groups=groups, cv=sgkf, scoring="accuracy")

    # Save experimental artifacts (isolated in experiments/photometry_model/)
    joblib.dump(lgbm_exp, os.path.join(OUT_DIR, "lgbm_photometry.pkl"))
    joblib.dump(rf_exp, os.path.join(OUT_DIR, "rf_photometry.pkl"))
    joblib.dump(imputer, os.path.join(OUT_DIR, "imputer_photometry.pkl"))
    joblib.dump(scaler, os.path.join(OUT_DIR, "scaler_photometry.pkl"))

    # Top 10 feature importances for Experimental LightGBM
    importances = sorted(
        zip(X_phot.columns, lgbm_exp.feature_importances_.tolist()),
        key=lambda x: x[1],
        reverse=True,
    )[:10]

    summary = {
        "n_train": int(len(idx_train)),
        "n_val": int(len(idx_val)),
        "n_test": int(len(idx_test)),
        "n_photometry_features": int(X_phot.shape[1]),
        "photometry_features": list(X_phot.columns),
        "baseline": baseline_metrics,
        "experimental_lgbm": lgbm_metrics,
        "experimental_rf": rf_metrics,
        "group_kfold_5_accuracy": {
            "experimental_lgbm_mean": round(float(lgbm_gkf.mean()), 4),
            "experimental_lgbm_std": round(float(lgbm_gkf.std()), 4),
            "experimental_rf_mean": round(float(rf_gkf.mean()), 4),
            "experimental_rf_std": round(float(rf_gkf.std()), 4),
        },
        "top_10_features_lgbm": importances,
    }
    with open(os.path.join(OUT_DIR, "metrics_comparison.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("=== SAME-TEST-SET COMPARISON (n=1,913) ===")
    for m in [baseline_metrics, lgbm_metrics, rf_metrics]:
        print(f"\n{m['model']}")
        print(f"  Acc={m['accuracy']*100:.2f}% | MacroF1={m['macro_f1']:.4f} | WeightedF1={m['weighted_f1']:.4f} | LogLoss={m['log_loss']:.4f} | ECE={m['ece_10bin']:.4f} | Brier={m['brier_score']:.4f}")
        print(f"  FP->Confirmed={m['fp_misclassified_as_confirmed']} | FP_Rate={m['fp_misclassification_rate']*100:.2f}% | Recall={m['per_class_recall']}")
        print(f"  CM={m['confusion_matrix']}")
    print("\n5-Fold StratifiedGroupKFold (by kepid):")
    print(f"  Experimental LightGBM: {lgbm_gkf.mean()*100:.2f}% (+/- {lgbm_gkf.std()*100:.2f}%)")
    print(f"  Experimental RF:       {rf_gkf.mean()*100:.2f}% (+/- {rf_gkf.std()*100:.2f}%)")
    print("\nTop 10 Features (Experimental LightGBM):", importances)


if __name__ == "__main__":
    main()
