#!/usr/bin/env python3
"""
ExoNeural Phase 5.2: Scientific Robustness, Bootstrap TPF Uncertainty & 6-Class Taxonomy
Preserves Phase 4, Phase 5, and Phase 5.1 outputs; saves Phase 5.2 tables separately.
"""

import glob
import json
import logging
import os
import sys
import time
import pandas as pd
from astropy.io import fits

EXP_DIR = os.path.dirname(os.path.abspath(__file__))
if EXP_DIR not in sys.path:
    sys.path.insert(0, EXP_DIR)

from src.mast_download import format_kic_target
from src.vetting.odd_even_v2 import analyze_odd_even_event_level
from src.vetting.secondary_eclipse import search_secondary_eclipse
from src.vetting.transit_shape import analyze_transit_shape
from src.vetting.pixel_centroid import analyze_pixel_centroids
from src.vetting.signal_consistency import analyze_signal_consistency
from src.vetting.tpf_analysis_v2 import analyze_tpf_with_bootstrap
from src.vetting.taxonomy_vetting import run_taxonomy_vetting

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("phase5_2_vetting")


def main():
    t_start = time.perf_counter()
    raw_dir = os.path.join(EXP_DIR, "data", "raw")
    tables_dir = os.path.join(EXP_DIR, "results", "tables")

    det_df = pd.read_csv(os.path.join(tables_dir, "detection_results.csv"))
    p51_df = pd.read_csv(os.path.join(tables_dir, "vetting_results_phase5_1.csv"))
    p51_map = {int(r["kepid"]): r for _, r in p51_df.iterrows()}

    rows_52 = []
    comp_rows = []
    diag_52 = []

    for _, row in det_df.iterrows():
        kepid = int(row["kepid"])
        label = str(row["target_label"])
        kic_str = format_kic_target(kepid)

        clean_df = pd.read_csv(os.path.join(EXP_DIR, "data", "processed", f"{kic_str}_processed.csv"))
        fits_paths = sorted(glob.glob(os.path.join(raw_dir, kic_str, "*_llc.fits")))
        tpf_paths = sorted(glob.glob(os.path.join(raw_dir, kic_str, "tpf", "*_lpd-targ.fits*")))

        kepmag = None
        if fits_paths:
            with fits.open(fits_paths[0], memmap=False) as h:
                kepmag = float(h[0].header["KEPMAG"]) if h[0].header.get("KEPMAG") is not None else None

        time_arr = clean_df["time"].values
        flux_arr = clean_df["detrended_flux"].values
        period = float(row["detected_period_days"])
        t0 = float(row["detected_epoch_bkjd"])
        dur_h = float(row["detected_duration_hours"])
        primary_depth_ppm = float(row["measured_depth_ppm"])
        sde = float(row["sde"])
        bls_snr = float(row["bls_snr"])

        odd_even = analyze_odd_even_event_level(time_arr, flux_arr, period, t0, dur_h)
        secondary = search_secondary_eclipse(time_arr, flux_arr, period, t0, dur_h, primary_depth_ppm)
        shape = analyze_transit_shape(time_arr, flux_arr, period, t0, dur_h)
        centroid_1d = analyze_pixel_centroids(fits_paths, period, t0, dur_h)
        consistency = analyze_signal_consistency(time_arr, flux_arr, period, t0, dur_h, sde, bls_snr)

        tpf_2d = (
            analyze_tpf_with_bootstrap(tpf_paths[0], period, t0, dur_h, n_boot=200, seed=42)
            if tpf_paths
            else {"available": False, "reason": "No cached TPF for target"}
        )

        vetting = run_taxonomy_vetting(
            sde=sde,
            bls_snr=bls_snr,
            primary_depth_ppm=primary_depth_ppm,
            duration_hours=dur_h,
            kepmag=kepmag,
            odd_even=odd_even,
            secondary=secondary,
            shape=shape,
            centroid_1d=centroid_1d,
            tpf_2d=tpf_2d,
            consistency=consistency,
        )

        p51_row = p51_map[kepid]
        rows_52.append({
            "kepid": kepid,
            "kepoi_name": row["kepoi_name"],
            "target_label": label,
            "reference_disposition": row["reference_disposition"],
            "kepmag": kepmag,
            "assessment": vetting["assessment"],
            "confidence": vetting["confidence"],
            "eb_score": vetting["eb_score"],
            "off_target_evidence": vetting["off_target_evidence"],
            "secondary_interpretation": vetting["secondary_interpretation"],
            "n_odd_events": odd_even.get("n_odd_events"),
            "n_even_events": odd_even.get("n_even_events"),
            "event_odd_even_sigma": odd_even.get("event_odd_even_sigma"),
            "event_uncertainty_ppm": odd_even.get("event_uncertainty_ppm"),
            "cadence_odd_even_sigma": odd_even.get("cadence_odd_even_sigma"),
            "secondary_snr": secondary.get("secondary_snr"),
            "secondary_to_primary_ratio": secondary.get("secondary_to_primary_ratio"),
            "v_shape_ratio": shape.get("v_shape_ratio"),
            "centroid_1d_sigma": centroid_1d.get("centroid_shift_sigma"),
            "tpf_2d_available": tpf_2d.get("available"),
            "tpf_2d_shift_px": tpf_2d.get("tpf_shift_px"),
            "tpf_2d_uncertainty_px": tpf_2d.get("tpf_uncertainty_px"),
            "tpf_2d_boot_sigma": tpf_2d.get("tpf_shift_sigma"),
            "tpf_saturated": tpf_2d.get("saturated_pixels"),
        })

        comp_rows.append({
            "kepid": kepid,
            "target_label": label,
            "reference_disposition": row["reference_disposition"],
            "phase5_1_assessment": p51_row["assessment"],
            "phase5_2_assessment": vetting["assessment"],
            "changed": p51_row["assessment"] != vetting["assessment"],
            "event_odd_even_sigma": odd_even.get("event_odd_even_sigma"),
            "tpf_2d_shift_px": tpf_2d.get("tpf_shift_px"),
            "tpf_2d_boot_sigma": tpf_2d.get("tpf_shift_sigma"),
        })

        c1d_json = {k: v for k, v in centroid_1d.items() if k not in ("cx_resid", "cy_resid", "in_tr_mask")}
        diag_52.append({
            "kepid": kepid,
            "target_label": label,
            "kepmag": kepmag,
            "odd_even_v2": odd_even,
            "tpf_2d_v2": tpf_2d,
            "centroid_1d": c1d_json,
            "vetting_phase5_2": vetting,
        })

        logger.info(
            "%s: P5.1=%s -> P5.2=%s | event_OE=%.2f sig (cad=%.2f) | tpf_px=%s (boot_sig=%s)",
            label, p51_row["assessment"], vetting["assessment"],
            odd_even.get("event_odd_even_sigma") or 0.0,
            odd_even.get("cadence_odd_even_sigma") or 0.0,
            tpf_2d.get("tpf_shift_px"), tpf_2d.get("tpf_shift_sigma"),
        )

    pd.DataFrame(rows_52).to_csv(os.path.join(tables_dir, "vetting_results_phase5_2.csv"), index=False)
    pd.DataFrame(comp_rows).to_csv(os.path.join(tables_dir, "vetting_comparison_phase5_1_vs_5_2.csv"), index=False)
    with open(os.path.join(tables_dir, "vetting_diagnostics_phase5_2.json"), "w", encoding="utf-8") as f:
        json.dump({"total_runtime_s": round(time.perf_counter() - t_start, 3), "targets": diag_52}, f, indent=2)

    logger.info("Phase 5.2 complete in %.2fs.", time.perf_counter() - t_start)


if __name__ == "__main__":
    main()
