#!/usr/bin/env python3
"""
ExoNeural Phase 4: Reproducible Raw Light-Curve Transit Detection Benchmark
Downloads real Kepler long-cadence FITS files from NASA MAST, preprocesses
PDCSAP_FLUX, runs Box Least Squares (BLS), extracts transit features,
validates against independent reference periods, and saves plots & tables.
"""

import json
import logging
import os
import sys
import time
import pandas as pd

EXP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(EXP_DIR, "..", ".."))
if EXP_DIR not in sys.path:
    sys.path.insert(0, EXP_DIR)

from src.mast_download import download_kepler_fits, format_kic_target
from src.fits_loader import load_kepler_fits_list
from src.preprocessing import preprocess_light_curve
from src.transit_search import run_bls_search
from src.feature_extraction import extract_transit_features
from src.validation import evaluate_period_recovery
from src.visualization import plot_target_diagnostics, plot_period_comparison

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("raw_lightcurve_experiment")

# Reproducible benchmark targets (reference periods/dispositions used ONLY for evaluation)
BENCHMARK_TARGETS = [
    {"kepid": 11446443, "kepoi_name": "K00001.01", "label": "Kepler-1 b"},
    {"kepid": 10666592, "kepoi_name": "K00002.01", "label": "Kepler-2 b"},
    {"kepid": 6922244, "kepoi_name": "K00010.01", "label": "Kepler-8 b"},
    {"kepid": 10526549, "kepoi_name": "K00746.01", "label": "Kepler-660 b"},
    {"kepid": 8552202, "kepoi_name": "K00914.01", "label": "K00914.01 (Cand)"},
    {"kepid": 10419211, "kepoi_name": "K00742.01", "label": "K00742.01 (FP-EB)"},
    {"kepid": 3554600, "kepoi_name": "K00803.01", "label": "K00803.01 (FP-NT)"},
]


def load_reference_catalog() -> pd.DataFrame:
    kepler_csv = os.path.join(ROOT_DIR, "Data", "Kepler.csv")
    return pd.read_csv(kepler_csv, comment="#", low_memory=False)


def main():
    t_start = time.perf_counter()
    raw_dir = os.path.join(EXP_DIR, "data", "raw")
    proc_dir = os.path.join(EXP_DIR, "data", "processed")
    meta_dir = os.path.join(EXP_DIR, "data", "metadata")
    plots_dir = os.path.join(EXP_DIR, "results", "plots")
    tables_dir = os.path.join(EXP_DIR, "results", "tables")
    for d in (raw_dir, proc_dir, meta_dir, plots_dir, tables_dir):
        os.makedirs(d, exist_ok=True)

    cache_path = os.path.join(meta_dir, "mast_cache.json")
    ref_df = load_reference_catalog()

    results = []
    target_metadata = []
    failures = []

    for tgt in BENCHMARK_TARGETS:
        kepid = tgt["kepid"]
        kepoi = tgt["kepoi_name"]
        label = tgt["label"]
        t_tgt = time.perf_counter()

        ref_row = ref_df[ref_df["kepoi_name"] == kepoi].iloc[0]
        ref_period = float(ref_row["koi_period"])
        ref_depth = float(ref_row["koi_depth"])
        ref_disp = str(ref_row["koi_disposition"])

        logger.info("=== Processing %s (KIC %d, %s) ===", label, kepid, ref_disp)
        try:
            t0 = time.perf_counter()
            fits_paths = download_kepler_fits(kepid, raw_dir=raw_dir, cache_path=cache_path, max_quarters=2)
            t_download = time.perf_counter() - t0

            t1 = time.perf_counter()
            raw_df, fits_metas = load_kepler_fits_list(fits_paths)
            clean_df, prep_stats = preprocess_light_curve(raw_df, flux_col="pdcsap_flux")
            t_prep = time.perf_counter() - t1

            proc_csv = os.path.join(proc_dir, f"{format_kic_target(kepid)}_processed.csv")
            clean_df.to_csv(proc_csv, index=False)

            t2 = time.perf_counter()
            bls_res = run_bls_search(clean_df["time"].values, clean_df["detrended_flux"].values)
            features = extract_transit_features(clean_df["time"].values, clean_df["detrended_flux"].values, bls_res)
            val_res = evaluate_period_recovery(features["detected_period_days"], ref_period)
            t_bls = time.perf_counter() - t2

            plot_path = os.path.join(plots_dir, f"{format_kic_target(kepid)}_diagnostics.png")
            plot_target_diagnostics(label, kepid, raw_df, clean_df, bls_res, ref_period, plot_path)

            total_tgt_s = time.perf_counter() - t_tgt
            row_out = {
                "kepid": kepid,
                "kepoi_name": kepoi,
                "target_label": label,
                "reference_disposition": ref_disp,
                "reference_period_days": round(ref_period, 6),
                "reference_depth_ppm": round(ref_depth, 2),
                **features,
                **val_res,
                "n_quarters_used": len(fits_paths),
                "n_clean_cadences": prep_stats["n_clean_cadences"],
                "baseline_days": prep_stats["baseline_days"],
                "download_s": round(t_download, 2),
                "preprocess_s": round(t_prep, 2),
                "bls_s": round(t_bls, 2),
                "total_s": round(total_tgt_s, 2),
            }
            results.append(row_out)
            target_metadata.append({
                "kepid": kepid,
                "kepoi_name": kepoi,
                "target_label": label,
                "fits_files": fits_metas,
                "preprocessing_stats": prep_stats,
            })
            logger.info(
                "  -> Detected P=%.5f d (ref=%.5f d, %s), SDE=%.2f, SNR=%.1f, time=%.2fs",
                features["detected_period_days"], ref_period, val_res["harmonic_match"],
                features["sde"], features["bls_snr"], total_tgt_s,
            )
        except Exception as exc:
            logger.error("Failed target %s (KIC %d): %s", label, kepid, exc)
            failures.append({"kepid": kepid, "label": label, "error": str(exc)})

    if results:
        res_df = pd.DataFrame(results)
        res_df.to_csv(os.path.join(tables_dir, "detection_results.csv"), index=False)
        plot_period_comparison(results, os.path.join(plots_dir, "period_recovery_comparison.png"))

    with open(os.path.join(meta_dir, "target_metadata.json"), "w", encoding="utf-8") as f:
        json.dump(target_metadata, f, indent=2)

    n_total = len(results)
    n_recovered = sum(1 for r in results if r["period_recovered"])
    conf_or_cand = [r for r in results if r["reference_disposition"] in ("CONFIRMED", "CANDIDATE")]
    n_cc_recovered = sum(1 for r in conf_or_cand if r["period_recovered"])

    val_metrics = {
        "total_targets_attempted": len(BENCHMARK_TARGETS),
        "total_targets_succeeded": n_total,
        "total_targets_failed": len(failures),
        "period_recovered_all": n_recovered,
        "period_recovery_rate_all": round(n_recovered / n_total, 4) if n_total else 0.0,
        "period_recovered_confirmed_candidate": n_cc_recovered,
        "period_recovery_rate_confirmed_candidate": round(n_cc_recovered / len(conf_or_cand), 4) if conf_or_cand else 0.0,
        "failures": failures,
    }
    with open(os.path.join(tables_dir, "validation_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(val_metrics, f, indent=2)

    summary = {
        "total_runtime_s": round(time.perf_counter() - t_start, 2),
        "validation_metrics": val_metrics,
        "results": results,
    }
    with open(os.path.join(tables_dir, "experiment_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    logger.info("Phase 4 experiment complete in %.2fs. Recovered %d/%d periods.",
                summary["total_runtime_s"], n_recovered, n_total)


if __name__ == "__main__":
    main()
