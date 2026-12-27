"""Per-transit signal consistency diagnostics."""

from typing import Dict
import numpy as np


def analyze_signal_consistency(
    time: np.ndarray,
    flux: np.ndarray,
    period: float,
    t0: float,
    duration_hours: float,
    sde: float,
    bls_snr: float,
) -> Dict:
    """Measure depth consistency across individual observed transit epochs."""
    duration_days = duration_hours / 24.0
    epoch_idx = np.round((time - t0) / period).astype(int)
    phase_days = (time - t0) - epoch_idx * period
    in_tr = np.abs(phase_days) <= 0.5 * duration_days

    per_transit_depths_ppm = []
    for ep in np.unique(epoch_idx[in_tr]):
        m = (epoch_idx == ep) & in_tr
        if m.sum() >= 2:
            d = float((1.0 - np.median(flux[m])) * 1e6)
            per_transit_depths_ppm.append(d)

    n_measured = len(per_transit_depths_ppm)
    if n_measured < 2:
        return {
            "available": False,
            "n_transits_measured": n_measured,
            "median_transit_depth_ppm": None,
            "depth_cv": None,
            "positive_depth_fraction": None,
            "sde": round(float(sde), 3),
            "bls_snr": round(float(bls_snr), 2),
        }

    arr = np.asarray(per_transit_depths_ppm, dtype=np.float64)
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    robust_std = 1.4826 * mad
    depth_cv = float(robust_std / abs(med)) if abs(med) > 1e-6 else None
    pos_frac = float(np.mean(arr > 0))

    return {
        "available": True,
        "n_transits_measured": n_measured,
        "median_transit_depth_ppm": round(med, 2),
        "depth_iqr_ppm": round(float(np.percentile(arr, 75) - np.percentile(arr, 25)), 2),
        "depth_cv": round(depth_cv, 3) if depth_cv is not None else None,
        "positive_depth_fraction": round(pos_frac, 3),
        "sde": round(float(sde), 3),
        "bls_snr": round(float(bls_snr), 2),
        "per_transit_depths_ppm": [round(float(x), 2) for x in arr],
    }
