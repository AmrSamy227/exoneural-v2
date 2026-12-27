"""6-panel vetting diagnostic plots saved under results/vetting/."""

import os
from typing import Dict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def plot_vetting_diagnostics(
    target_label: str,
    kepid: int,
    time: np.ndarray,
    flux: np.ndarray,
    period: float,
    t0: float,
    duration_hours: float,
    odd_even: Dict,
    secondary: Dict,
    shape: Dict,
    centroid: Dict,
    consistency: Dict,
    vetting: Dict,
    out_path: str,
) -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig, axes = plt.subplots(3, 2, figsize=(14, 11), constrained_layout=True)
    fig.suptitle(
        f"{target_label} (KIC {kepid}) — Vetting: {vetting['assessment']} (conf={vetting['confidence']})",
        fontsize=12.5,
        fontweight="bold",
    )

    duration_days = duration_hours / 24.0
    phase_days = ((time - t0 + 0.5 * period) % period) - 0.5 * period
    phase_01 = ((time - t0) / period) % 1.0

    # 1. Primary transit
    ax = axes[0, 0]
    m1 = np.abs(phase_days) <= 2.5 * duration_days
    ax.plot(phase_days[m1] * 24.0, (flux[m1] - 1.0) * 1e6, ".", markersize=2.5, color="#0284C7", alpha=0.65)
    ax.axhline(0.0, color="#94A3B8", linestyle="--", linewidth=0.8)
    ax.set_title(f"1. Primary Transit (Shape: {shape['shape_class']}, V-ratio={shape.get('v_shape_ratio')})")
    ax.set_xlabel("Time from Mid-Transit [hours]")
    ax.set_ylabel("Relative Flux [ppm]")

    # 2. Odd vs Even
    ax = axes[0, 1]
    epoch_num = np.round((time - t0) / period).astype(int)
    odd_m = m1 & (epoch_num % 2 == 1)
    even_m = m1 & (epoch_num % 2 == 0)
    ax.plot(phase_days[odd_m] * 24.0, (flux[odd_m] - 1.0) * 1e6, ".", markersize=2.5, color="#10B981", alpha=0.65, label=f"Odd ({odd_even.get('odd_depth_ppm')} ppm)")
    ax.plot(phase_days[even_m] * 24.0, (flux[even_m] - 1.0) * 1e6, ".", markersize=2.5, color="#F59E0B", alpha=0.65, label=f"Even ({odd_even.get('even_depth_ppm')} ppm)")
    ax.set_title(f"2. Odd vs. Even Transits (diff={odd_even.get('odd_even_sigma')} sigma)")
    ax.set_xlabel("Time from Mid-Transit [hours]")
    ax.set_ylabel("Relative Flux [ppm]")
    ax.legend(fontsize=8)

    # 3. Secondary eclipse around phase 0.5
    ax = axes[1, 0]
    m_sec = np.abs(phase_01 - 0.5) <= 0.18
    ax.plot(phase_01[m_sec], (flux[m_sec] - 1.0) * 1e6, ".", markersize=2.2, color="#6366F1", alpha=0.6)
    if secondary.get("best_secondary_phase") is not None:
        ax.axvline(secondary["best_secondary_phase"], color="#EF4444", linestyle="--", label=f"Best phase={secondary['best_secondary_phase']:.3f} (SNR={secondary['secondary_snr']})")
        ax.legend(fontsize=8)
    ax.set_title("3. Secondary Eclipse Search (Phase ~0.5)")
    ax.set_xlabel("Orbital Phase")
    ax.set_ylabel("Relative Flux [ppm]")

    # 4. Per-transit depth consistency
    ax = axes[1, 1]
    depths = consistency.get("per_transit_depths_ppm") or []
    if depths:
        ax.bar(range(1, len(depths) + 1), depths, color="#0EA5E9", alpha=0.8)
        ax.axhline(np.median(depths), color="#10B981", linestyle="--", label=f"Median={np.median(depths):.0f} ppm")
        ax.legend(fontsize=8)
    ax.set_title(f"4. Transit Depth Consistency (CV={consistency.get('depth_cv')})")
    ax.set_xlabel("Transit Epoch #")
    ax.set_ylabel("Measured Depth [ppm]")

    # 5. Pixel centroid shift (1D MOM_CENTR1/2)
    ax = axes[2, 0]
    if centroid.get("available"):
        in_tr = centroid["in_tr_mask"]
        ax.plot(centroid["cx_resid"][~in_tr], centroid["cy_resid"][~in_tr], ".", markersize=2, color="#94A3B8", alpha=0.4, label="Out-of-transit")
        ax.plot(centroid["cx_resid"][in_tr], centroid["cy_resid"][in_tr], ".", markersize=4, color="#EF4444", alpha=0.8, label="In-transit")
        ax.set_title(f"5. 1D Centroid Shift ({centroid['centroid_shift_px']:.5f} px, {centroid['centroid_shift_sigma']:.1f} sigma)")
        ax.set_xlabel("MOM_CENTR1 Residual [px]")
        ax.set_ylabel("MOM_CENTR2 Residual [px]")
        ax.legend(fontsize=8)
    else:
        ax.text(0.5, 0.5, "Centroid data unavailable", ha="center", va="center")
        ax.set_title("5. Pixel Centroid Diagnostics")

    # 6. Diagnostic text summary
    ax = axes[2, 1]
    ax.axis("off")
    lines = [
        f"Assessment: {vetting['assessment']} (conf={vetting['confidence']})",
        f"Explanation: {vetting['explanation']}",
        "",
        "Supporting:",
        *[f"  + {s}" for s in vetting["supporting_evidence"][:4]],
        "Contradicting:",
        *[f"  - {c}" for c in vetting["contradicting_evidence"][:4]],
    ]
    ax.text(0.02, 0.95, "\n".join(lines), va="top", ha="left", fontsize=8.5, family="monospace", wrap=True)
    ax.set_title("6. Transparent Vetting Summary")

    fig.savefig(out_path, dpi=150)
    plt.close(fig)
