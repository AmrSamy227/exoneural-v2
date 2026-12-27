#!/usr/bin/env python3
"""
ExoNeural Phase 5.1: Calibrated Vetting & 2D TPF Pixel Validation
Preserves all Phase 4 and Phase 5 outputs; saves Phase 5.1 tables and TPF plots separately.
"""

import glob
import json
import logging
import os
import sys
import time
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from astropy.io import fits

EXP_DIR = os.path.dirname(os.path.abspath(__file__))
if EXP_DIR not in sys.path:
    sys.path.insert(0, EXP_DIR)

from src.mast_download import format_kic_target
from src.vetting.odd_even import analyze_odd_even_transits
from src.vetting.secondary_eclipse import search_secondary_eclipse
from src.vetting.transit_shape import analyze_transit_shape
from src.vetting.pixel_centroid import analyze_pixel_centroids
from src.vetting.signal_consistency import analyze_signal_consistency
from src.vetting.tpf_analysis import download_kepler_tpf, analyze_tpf_difference_image
from src.vetting.calibrated_vetting import run_calibrated_vetting

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("phase5_1_vetting")

TPF_PRIORITY_KEPIDS = {11446443, 10666592, 10419211, 3554600}


def plot_tpf_difference(label: str, kepid: int, tpf_res: dict, out_path: str) -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.2), constrained_layout=True)
    fig.suptitle(
        f"{label} (KIC {kepid}) — 2D TPF Difference Image (shift={tpf_res['tpf_shift_px']:.3f} px, {tpf_res['tpf_shift_sigma']:.1f} sigma)",
        fontsize=11.5,
        fontweight="bold",
    )

    oot_cx, oot_cy = tpf_res["oot_centroid"]
    dif_cx, dif_cy = tpf_res["diff_centroid"]

    titles = ["1. Median Out-of-Transit Image", "2. Median In-Transit Image", "3. Difference Image (OOT - InTransit)"]
    imgs = [tpf_res["oot_img"], tpf_res["in_img"], tpf_res["diff_img"]]
    cmaps = ["viridis", "viridis", "inferno"]

    for ax, title, img, cmap in zip(axes, titles, imgs, cmaps):
        im = ax.imshow(img, origin="lower", cmap=cmap)
        ax.scatter([oot_cx], [oot_cy], marker="+", s=90, color="#38BDF8", linewidths=1.8, label="OOT Centroid")
        ax.scatter([dif_cx], [dif_cy], marker="x", s=70, color="#EF4444", linewidths=1.8, label="Diff Centroid")
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("Pixel X")
        ax.set_ylabel("Pixel Y")
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    axes[2].legend(fontsize=8, loc="upper right")

    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main():
    t_start = time.perf_counter()
    raw_dir = os.path.join(EXP_DIR, "data", "raw")
    tables_dir = os.path.join(EXP_DIR, "results", "tables")
    p51_plot_dir = os.path.join(EXP_DIR, "results", "vetting_phase5_1")
    os.makedirs(p51_plot_dir, exist_ok=True)

    det_df = pd.read_csv(os.path.join(tables_dir, "detection_results.csv"))
    p5_df = pd.read_csv(os.path.join(tables_dir, "vetting_results.csv"))
    p5_map = {int(r["kepid"]): r for _, r in p5_df.iterrows()}

    rows_51 = []
    comp_rows = []
    diag_51 = []

    for _, row in det_df.iterrows():
        kepid = int(row["kepid"])
        label = str(row["target_label"])
        kic_str = format_kic_target(kepid)

        clean_df = pd.read_csv(os.path.join(EXP_DIR, "data", "processed", f"{kic_str}_processed.csv"))
        fits_paths = sorted(glob.glob(os.path.join(raw_dir, kic_str, "*_llc.fits")))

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

        odd_even = analyze_odd_even_transits(time_arr, flux_arr, period, t0, dur_h)
        secondary = search_secondary_eclipse(time_arr, flux_arr, period, t0, dur_h, primary_depth_ppm)
        shape = analyze_transit_shape(time_arr, flux_arr, period, t0, dur_h)
        centroid_1d = analyze_pixel_centroids(fits_paths, period, t0, dur_h)
        consistency = analyze_signal_consistency(time_arr, flux_arr, period, t0, dur_h, sde, bls_snr)

        tpf_2d = {"available": False, "reason": "Not in priority TPF sample"}
        if kepid in TPF_PRIORITY_KEPIDS:
            try:
                tpf_paths = download_kepler_tpf(kepid, raw_dir=raw_dir, max_files=1)
                if tpf_paths:
                    tpf_2d = analyze_tpf_difference_image(tpf_paths[0], period, t0, dur_h)
                    if tpf_2d.get("available"):
                        plot_tpf_difference(
                            label, kepid, tpf_2d,
                            os.path.join(p51_plot_dir, f"{kic_str}_tpf_diff.png"),
                        )
                else:
                    tpf_2d = {"available": False, "reason": "No TPF product returned by MAST"}
            except Exception as exc:
                logger.warning("TPF retrieval/analysis failed for %s: %s", label, exc)
                tpf_2d = {"available": False, "reason": str(exc)}

        vetting = run_calibrated_vetting(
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

        p5_row = p5_map[kepid]
        rows_51.append({
            "kepid": kepid,
            "kepoi_name": row["kepoi_name"],
            "target_label": label,
            "reference_disposition": row["reference_disposition"],
            "kepmag": kepmag,
            "assessment": vetting["assessment"],
            "confidence": vetting["confidence"],
            "eb_score": vetting["eb_score"],
            "secondary_interpretation": vetting["secondary_interpretation"],
            "bright_star_saturation_caution": vetting["bright_star_saturation_caution"],
            "odd_even_sigma": odd_even.get("odd_even_sigma"),
            "secondary_snr": secondary.get("secondary_snr"),
            "secondary_to_primary_ratio": secondary.get("secondary_to_primary_ratio"),
            "v_shape_ratio": shape.get("v_shape_ratio"),
            "centroid_1d_sigma": centroid_1d.get("centroid_shift_sigma"),
            "tpf_2d_available": tpf_2d.get("available"),
            "tpf_2d_shift_px": tpf_2d.get("tpf_shift_px"),
            "tpf_2d_shift_sigma": tpf_2d.get("tpf_shift_sigma"),
        })

        comp_rows.append({
            "kepid": kepid,
            "target_label": label,
            "reference_disposition": row["reference_disposition"],
            "phase5_assessment": p5_row["assessment"],
            "phase5_confidence": p5_row["confidence"],
            "phase5_1_assessment": vetting["assessment"],
            "phase5_1_confidence": vetting["confidence"],
            "changed": p5_row["assessment"] != vetting["assessment"],
            "secondary_interpretation": vetting["secondary_interpretation"],
            "tpf_2d_shift_px": tpf_2d.get("tpf_shift_px"),
        })

        tpf_json = {k: v for k, v in tpf_2d.items() if k not in ("oot_img", "in_img", "diff_img")}
        c1d_json = {k: v for k, v in centroid_1d.items() if k not in ("cx_resid", "cy_resid", "in_tr_mask")}
        diag_51.append({
            "kepid": kepid,
            "target_label": label,
            "kepmag": kepmag,
            "tpf_2d": tpf_json,
            "centroid_1d": c1d_json,
            "vetting_phase5_1": vetting,
        })

        logger.info(
            "%s: Phase5=%s -> Phase5.1=%s (eb_score=%.2f, sec=%s, tpf_px=%s)",
            label, p5_row["assessment"], vetting["assessment"],
            vetting["eb_score"], vetting["secondary_interpretation"], tpf_2d.get("tpf_shift_px"),
        )

    pd.DataFrame(rows_51).to_csv(os.path.join(tables_dir, "vetting_results_phase5_1.csv"), index=False)
    pd.DataFrame(comp_rows).to_csv(os.path.join(tables_dir, "vetting_comparison_phase5_vs_5_1.csv"), index=False)
    with open(os.path.join(tables_dir, "vetting_diagnostics_phase5_1.json"), "w", encoding="utf-8") as f:
        json.dump({"total_runtime_s": round(time.perf_counter() - t_start, 3), "targets": diag_51}, f, indent=2)

    logger.info("Phase 5.1 complete in %.2fs.", time.perf_counter() - t_start)


if __name__ == "__main__":
    main()
