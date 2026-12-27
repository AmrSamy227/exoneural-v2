#!/usr/bin/env python3
"""
ExoNeural Phase 5: Transit Vetting & False-Positive Classification Benchmark
Runs on the 7 cached Phase 4 targets without modifying Phase 4 results or production models.
"""

import glob
import json
import logging
import os
import sys
import time
import pandas as pd

EXP_DIR = os.path.dirname(os.path.abspath(__file__))
if EXP_DIR not in sys.path:
    sys.path.insert(0, EXP_DIR)

from src.mast_download import format_kic_target
from src.vetting.odd_even import analyze_odd_even_transits
from src.vetting.secondary_eclipse import search_secondary_eclipse
from src.vetting.transit_shape import analyze_transit_shape
from src.vetting.pixel_centroid import analyze_pixel_centroids
from src.vetting.signal_consistency import analyze_signal_consistency
from src.vetting.vetting_engine import run_vetting_assessment
from src.vetting.visualization import plot_vetting_diagnostics

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("phase5_vetting")


def main():
    t_start = time.perf_counter()
    det_csv = os.path.join(EXP_DIR, "results", "tables", "detection_results.csv")
    if not os.path.exists(det_csv):
        raise FileNotFoundError(f"Phase 4 results not found: {det_csv}")

    det_df = pd.read_csv(det_csv)
    vetting_dir = os.path.join(EXP_DIR, "results", "vetting")
    tables_dir = os.path.join(EXP_DIR, "results", "tables")
    os.makedirs(vetting_dir, exist_ok=True)
    os.makedirs(tables_dir, exist_ok=True)

    vetting_rows = []
    full_diagnostics = []

    for _, row in det_df.iterrows():
        kepid = int(row["kepid"])
        label = str(row["target_label"])
        kic_str = format_kic_target(kepid)

        proc_csv = os.path.join(EXP_DIR, "data", "processed", f"{kic_str}_processed.csv")
        clean_df = pd.read_csv(proc_csv)
        fits_paths = sorted(glob.glob(os.path.join(EXP_DIR, "data", "raw", kic_str, "*_llc.fits")))

        time_arr = clean_df["time"].values
        flux_arr = clean_df["detrended_flux"].values
        period = float(row["detected_period_days"])
        t0 = float(row["detected_epoch_bkjd"])
        dur_h = float(row["detected_duration_hours"])
        primary_depth_ppm = float(row["measured_depth_ppm"])
        sde = float(row["sde"])
        bls_snr = float(row["bls_snr"])

        t0_v = time.perf_counter()
        odd_even = analyze_odd_even_transits(time_arr, flux_arr, period, t0, dur_h)
        secondary = search_secondary_eclipse(time_arr, flux_arr, period, t0, dur_h, primary_depth_ppm)
        shape = analyze_transit_shape(time_arr, flux_arr, period, t0, dur_h)
        centroid = analyze_pixel_centroids(fits_paths, period, t0, dur_h)
        consistency = analyze_signal_consistency(time_arr, flux_arr, period, t0, dur_h, sde, bls_snr)
        vetting = run_vetting_assessment(
            sde=sde,
            bls_snr=bls_snr,
            primary_depth_ppm=primary_depth_ppm,
            odd_even=odd_even,
            secondary=secondary,
            shape=shape,
            centroid=centroid,
            consistency=consistency,
        )
        elapsed_s = round(time.perf_counter() - t0_v, 3)

        plot_path = os.path.join(vetting_dir, f"{kic_str}_vetting.png")
        plot_vetting_diagnostics(
            target_label=label,
            kepid=kepid,
            time=time_arr,
            flux=flux_arr,
            period=period,
            t0=t0,
            duration_hours=dur_h,
            odd_even=odd_even,
            secondary=secondary,
            shape=shape,
            centroid=centroid,
            consistency=consistency,
            vetting=vetting,
            out_path=plot_path,
        )

        # Strip large numpy arrays before JSON serialization
        centroid_json = {k: v for k, v in centroid.items() if k not in ("cx_resid", "cy_resid", "in_tr_mask")}

        vetting_rows.append({
            "kepid": kepid,
            "kepoi_name": row["kepoi_name"],
            "target_label": label,
            "reference_disposition": row["reference_disposition"],
            "assessment": vetting["assessment"],
            "confidence": vetting["confidence"],
            "eb_flag_count": vetting["eb_flag_count"],
            "artifact_flag_count": vetting["artifact_flag_count"],
            "odd_even_sigma": odd_even.get("odd_even_sigma"),
            "secondary_snr": secondary.get("secondary_snr"),
            "secondary_to_primary_ratio": secondary.get("secondary_to_primary_ratio"),
            "v_shape_ratio": shape.get("v_shape_ratio"),
            "shape_class": shape.get("shape_class"),
            "centroid_shift_px": centroid.get("centroid_shift_px"),
            "centroid_shift_sigma": centroid.get("centroid_shift_sigma"),
            "depth_cv": consistency.get("depth_cv"),
            "sde": sde,
            "bls_snr": bls_snr,
            "vetting_runtime_s": elapsed_s,
        })

        full_diagnostics.append({
            "kepid": kepid,
            "target_label": label,
            "reference_disposition": row["reference_disposition"],
            "odd_even": odd_even,
            "secondary_eclipse": secondary,
            "transit_shape": shape,
            "pixel_centroid": centroid_json,
            "signal_consistency": consistency,
            "vetting_assessment": vetting,
        })

        logger.info(
            "%s -> %s (conf=%.2f, OE=%.2f sig, SecSNR=%.1f, V=%.2f, Cent=%.1f sig)",
            label,
            vetting["assessment"],
            vetting["confidence"],
            odd_even.get("odd_even_sigma") or 0.0,
            secondary.get("secondary_snr") or 0.0,
            shape.get("v_shape_ratio") or 0.0,
            centroid.get("centroid_shift_sigma") or 0.0,
        )

    v_df = pd.DataFrame(vetting_rows)
    v_df.to_csv(os.path.join(tables_dir, "vetting_results.csv"), index=False)

    comp_cols = [
        "kepid", "target_label", "reference_disposition", "assessment", "confidence",
        "odd_even_sigma", "secondary_snr", "v_shape_ratio", "centroid_shift_sigma", "sde", "bls_snr",
    ]
    v_df[comp_cols].to_csv(os.path.join(tables_dir, "benchmark_comparison.csv"), index=False)

    with open(os.path.join(tables_dir, "vetting_diagnostics.json"), "w", encoding="utf-8") as f:
        json.dump({
            "total_runtime_s": round(time.perf_counter() - t_start, 3),
            "targets": full_diagnostics,
        }, f, indent=2)

    logger.info("Phase 5 vetting complete in %.2fs.", time.perf_counter() - t_start)


if __name__ == "__main__":
    main()
