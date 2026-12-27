"""Transit feature extraction directly from processed light curves and BLS results."""

from typing import Dict
import numpy as np


def extract_transit_features(
    time: np.ndarray,
    detrended_flux: np.ndarray,
    bls_result: Dict,
) -> Dict:
    """
    Extract features measured directly from the processed light curve and BLS fit.
    No catalog disposition or Robovetter flags are used.
    """
    period = bls_result["best_period_days"]
    duration_days = bls_result["best_duration_hours"] / 24.0
    t0 = bls_result["best_t0_bkjd"]

    # Phase relative to t0 in [-0.5, 0.5)
    phase = ((time - t0 + 0.5 * period) % period) - 0.5 * period
    in_transit = np.abs(phase) <= 0.5 * duration_days
    out_of_transit = np.abs(phase) > 1.0 * duration_days

    oot_flux = detrended_flux[out_of_transit]
    it_flux = detrended_flux[in_transit]
    oot_std = float(np.std(oot_flux)) if len(oot_flux) > 10 else float(np.std(detrended_flux))
    measured_depth = float(1.0 - np.median(it_flux)) if len(it_flux) > 0 else 0.0

    # Odd vs Even transit depth check (eclipsing binary diagnostic)
    epoch_num = np.round((time - t0) / period).astype(int)
    odd_mask = in_transit & (epoch_num % 2 == 1)
    even_mask = in_transit & (epoch_num % 2 == 0)

    odd_depth = float(1.0 - np.median(detrended_flux[odd_mask])) if odd_mask.sum() >= 3 else np.nan
    even_depth = float(1.0 - np.median(detrended_flux[even_mask])) if even_mask.sum() >= 3 else np.nan

    if np.isfinite(odd_depth) and np.isfinite(even_depth) and oot_std > 0:
        se_odd = oot_std / np.sqrt(max(1, int(odd_mask.sum())))
        se_even = oot_std / np.sqrt(max(1, int(even_mask.sum())))
        odd_even_sigma = float(abs(odd_depth - even_depth) / np.sqrt(se_odd**2 + se_even**2))
    else:
        odd_even_sigma = np.nan

    duty_cycle = float(duration_days / period) if period > 0 else np.nan

    return {
        "detected_period_days": round(float(period), 6),
        "detected_duration_hours": round(float(bls_result["best_duration_hours"]), 4),
        "detected_epoch_bkjd": round(float(t0), 6),
        "bls_depth_ppm": round(float(bls_result["best_depth_ppm"]), 2),
        "measured_depth_ppm": round(measured_depth * 1e6, 2),
        "sde": round(float(bls_result["sde"]), 3),
        "bls_snr": round(float(bls_result["bls_snr"]), 2),
        "observed_transits": int(bls_result["per_transit_count"]),
        "in_transit_cadences": int(in_transit.sum()),
        "oot_scatter_ppm": round(oot_std * 1e6, 2),
        "duty_cycle": round(duty_cycle, 6) if np.isfinite(duty_cycle) else None,
        "odd_depth_ppm": round(odd_depth * 1e6, 2) if np.isfinite(odd_depth) else None,
        "even_depth_ppm": round(even_depth * 1e6, 2) if np.isfinite(even_depth) else None,
        "odd_even_diff_sigma": round(odd_even_sigma, 2) if np.isfinite(odd_even_sigma) else None,
    }
