"""Scientific diagnostic plots for raw light curves, BLS periodograms, and folded transits."""

import os
from typing import Dict, List
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def plot_target_diagnostics(
    target_label: str,
    kepid: int,
    raw_df: pd.DataFrame,
    clean_df: pd.DataFrame,
    bls_result: Dict,
    reference_period: float,
    out_path: str,
) -> None:
    """Create a 6-panel diagnostic figure from actual downloaded NASA light-curve data."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig, axes = plt.subplots(3, 2, figsize=(14, 11), constrained_layout=True)
    fig.suptitle(f"{target_label} (KIC {kepid}) — Raw Light Curve & BLS Transit Analysis", fontsize=13, fontweight="bold")

    # 1. Raw PDCSAP_FLUX
    ax = axes[0, 0]
    valid_raw = np.isfinite(raw_df["time"]) & np.isfinite(raw_df["pdcsap_flux"])
    ax.plot(raw_df.loc[valid_raw, "time"], raw_df.loc[valid_raw, "pdcsap_flux"], ".", markersize=1.5, color="#475569", alpha=0.7)
    ax.set_title("1. Raw PDCSAP_FLUX (Downloaded FITS)")
    ax.set_xlabel("Time [BKJD days]")
    ax.set_ylabel("Flux [e-/s]")

    # 2. Cleaned, Normalized Flux + Trend
    ax = axes[0, 1]
    ax.plot(clean_df["time"], clean_df["norm_flux"], ".", markersize=1.5, color="#0284C7", alpha=0.5, label="Normalized")
    ax.plot(clean_df["time"], clean_df["trend"], "-", linewidth=1.2, color="#F59E0B", label="Savitzky-Golay Trend")
    ax.set_title("2. Cleaned & Normalized Flux + Trend")
    ax.set_xlabel("Time [BKJD days]")
    ax.set_ylabel("Relative Flux")
    ax.legend(fontsize=8)

    # 3. Detrended Flux
    ax = axes[1, 0]
    ax.plot(clean_df["time"], clean_df["detrended_flux"], ".", markersize=1.5, color="#0F172A", alpha=0.6)
    ax.axhline(1.0, color="#94A3B8", linestyle="--", linewidth=0.8)
    ax.set_title("3. Detrended Relative Flux")
    ax.set_xlabel("Time [BKJD days]")
    ax.set_ylabel("Detrended Flux")

    # 4. BLS Periodogram
    ax = axes[1, 1]
    p_det = bls_result["best_period_days"]
    ax.plot(bls_result["periods_grid"], bls_result["power_grid"], color="#0EA5E9", linewidth=0.9)
    ax.axvline(p_det, color="#10B981", linestyle="-", linewidth=1.4, label=f"Detected P={p_det:.4f} d (SDE={bls_result['sde']:.1f})")
    if reference_period > 0:
        ax.axvline(reference_period, color="#EF4444", linestyle="--", linewidth=1.2, label=f"Reference P={reference_period:.4f} d")
    ax.set_title("4. BLS Periodogram")
    ax.set_xlabel("Trial Period [days]")
    ax.set_ylabel("BLS Power")
    ax.legend(fontsize=8)

    # 5. Phase-Folded Light Curve + Best-Fit BLS Box Model
    ax = axes[2, 0]
    t = clean_df["time"].values
    f = clean_df["detrended_flux"].values
    t0 = bls_result["best_t0_bkjd"]
    phase = ((t - t0 + 0.5 * p_det) % p_det) / p_det - 0.5
    order = np.argsort(phase)
    ax.plot(phase, f, ".", markersize=1.8, color="#64748B", alpha=0.45, label="Data")
    ax.plot(phase[order], bls_result["model_flux"][order], "-", color="#EF4444", linewidth=1.6, label="BLS Box Model")
    ax.set_xlim(-0.15, 0.15)
    ax.set_title(f"5. Phase-Folded Transit (P={p_det:.5f} d, Depth={bls_result['best_depth_ppm']:.0f} ppm)")
    ax.set_xlabel("Orbital Phase")
    ax.set_ylabel("Detrended Flux")
    ax.legend(fontsize=8)

    # 6. Full Phase-Folded Overview
    ax = axes[2, 1]
    ax.plot(phase, f, ".", markersize=1.4, color="#334155", alpha=0.4)
    ax.plot(phase[order], bls_result["model_flux"][order], "-", color="#10B981", linewidth=1.3)
    ax.set_title("6. Full-Phase Folded Light Curve")
    ax.set_xlabel("Orbital Phase [-0.5, 0.5]")
    ax.set_ylabel("Detrended Flux")

    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def plot_period_comparison(results: List[Dict], out_path: str) -> None:
    """Plot detected BLS periods vs known reference periods across all benchmark targets."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig, ax = plt.subplots(figsize=(7.5, 6), constrained_layout=True)

    ref_p = [r["reference_period_days"] for r in results]
    det_p = [r["detected_period_days"] for r in results]
    max_p = max(max(ref_p), max(det_p)) * 1.15

    ax.plot([0, max_p], [0, max_p], "k--", alpha=0.5, label="1:1 Exact Recovery")
    ax.plot([0, max_p], [0, 0.5 * max_p], ":", color="#94A3B8", label="0.5x Alias")

    colors = {"CONFIRMED": "#10B981", "CANDIDATE": "#F59E0B", "FALSE POSITIVE": "#EF4444"}
    for r in results:
        c = colors.get(r["reference_disposition"], "#0EA5E9")
        ax.scatter(r["reference_period_days"], r["detected_period_days"], color=c, s=80, zorder=3)
        ax.annotate(r["target_label"], (r["reference_period_days"], r["detected_period_days"]),
                    textcoords="offset points", xytext=(6, 4), fontsize=8)

    ax.set_title("Detected BLS Period vs. NASA Reference Orbital Period")
    ax.set_xlabel("Reference Period [days]")
    ax.set_ylabel("Detected BLS Period [days]")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
