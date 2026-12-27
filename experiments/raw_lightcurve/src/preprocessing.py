"""Reproducible light-curve cleaning, normalization, gap segmentation, and detrending."""

from typing import Dict, Tuple
import numpy as np
import pandas as pd
from scipy.signal import savgol_filter


def preprocess_light_curve(
    df: pd.DataFrame,
    flux_col: str = "pdcsap_flux",
    gap_threshold_days: float = 0.5,
    savgol_window_cadences: int = 97,
    upper_sigma: float = 4.0,
) -> Tuple[pd.DataFrame, Dict]:
    """
    Clean and detrend a Kepler light curve without removing transit dips.

    Steps:
    1. Filter cadences with non-zero SAP_QUALITY flags.
    2. Drop NaN/non-finite/non-positive time or flux measurements.
    3. Segment light curve across gaps > `gap_threshold_days`.
    4. Normalize each segment by its median flux.
    5. Remove positive-only flux outliers (> `upper_sigma` MAD above 1.0) so deep transits
       (negative dips) are preserved.
    6. Detrend slow stellar/instrumental variability per segment using a robust iterative
       Savitzky-Golay filter (masking deep negative dips during trend estimation).
    """
    n_raw = int(len(df))
    work = df.copy()

    # 1. Quality filtering
    quality_mask = work["quality"] == 0
    n_quality_rejected = int((~quality_mask).sum())
    work = work.loc[quality_mask].copy()

    # 2. Finite & positive flux check
    valid_mask = (
        np.isfinite(work["time"])
        & np.isfinite(work[flux_col])
        & (work[flux_col] > 0)
    )
    n_invalid_rejected = int((~valid_mask).sum())
    work = work.loc[valid_mask].sort_values("time").reset_index(drop=True)

    if len(work) < 50:
        raise ValueError(f"Insufficient valid cadences after cleaning ({len(work)})")

    # 3. Segment across time gaps
    dt = np.diff(work["time"].values, prepend=work["time"].values[0])
    segment_ids = np.cumsum(dt > gap_threshold_days)
    work["segment_id"] = segment_ids

    # 4. Per-segment median normalization
    work["norm_flux"] = work.groupby("segment_id")[flux_col].transform(lambda s: s / np.nanmedian(s))

    # 5. Upper-tail outlier clipping (preserve negative transit dips!)
    mad = np.median(np.abs(work["norm_flux"].values - 1.0))
    sigma_est = 1.4826 * mad if mad > 0 else np.std(work["norm_flux"].values)
    upper_limit = 1.0 + upper_sigma * max(sigma_est, 1e-6)
    outlier_mask = work["norm_flux"] > upper_limit
    n_upper_outliers = int(outlier_mask.sum())
    work = work.loc[~outlier_mask].reset_index(drop=True)

    # 6. Per-segment iterative Savitzky-Golay detrending (masking points >2.5 sigma below trend)
    trend_all = np.ones(len(work), dtype=np.float64)
    for seg_id, idx in work.groupby("segment_id").groups.items():
        seg_idx = np.asarray(list(idx))
        y = work.loc[seg_idx, "norm_flux"].values.copy()
        n_seg = len(y)

        win = min(savgol_window_cadences, n_seg if n_seg % 2 == 1 else n_seg - 1)
        if win < 11:
            trend_all[seg_idx] = np.median(y)
            continue

        # Initial smooth trend
        trend = savgol_filter(y, window_length=win, polyorder=2, mode="interp")
        # One-step mask of negative transit dips before re-smoothing
        resid = y - trend
        r_mad = np.median(np.abs(resid - np.median(resid)))
        r_sig = 1.4826 * r_mad if r_mad > 0 else np.std(resid)
        dip_mask = resid < -2.5 * max(r_sig, 1e-6)
        if dip_mask.any() and (~dip_mask).sum() >= 11:
            y_masked = y.copy()
            y_masked[dip_mask] = trend[dip_mask]
            trend = savgol_filter(y_masked, window_length=win, polyorder=2, mode="interp")

        trend_all[seg_idx] = np.where(trend > 0, trend, 1.0)

    work["trend"] = trend_all
    work["detrended_flux"] = work["norm_flux"] / work["trend"]

    stats = {
        "n_raw_cadences": n_raw,
        "n_quality_rejected": n_quality_rejected,
        "n_invalid_rejected": n_invalid_rejected,
        "n_upper_outliers_rejected": n_upper_outliers,
        "n_clean_cadences": int(len(work)),
        "n_segments": int(work["segment_id"].nunique()),
        "baseline_days": round(float(work["time"].max() - work["time"].min()), 3),
        "detrended_std_ppm": round(float(np.std(work["detrended_flux"].values) * 1e6), 2),
    }
    return work, stats
