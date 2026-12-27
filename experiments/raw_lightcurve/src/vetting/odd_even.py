"""Odd vs. Even transit depth comparison for eclipsing binary vetting."""

from typing import Dict
import numpy as np


def analyze_odd_even_transits(
    time: np.ndarray,
    flux: np.ndarray,
    period: float,
    t0: float,
    duration_hours: float,
) -> Dict:
    """Compare odd-numbered vs. even-numbered transit depths and compute significance."""
    duration_days = duration_hours / 24.0
    phase = ((time - t0 + 0.5 * period) % period) - 0.5 * period
    in_transit = np.abs(phase) <= 0.5 * duration_days
    out_of_transit = np.abs(phase) > 1.0 * duration_days

    oot_flux = flux[out_of_transit]
    oot_std = float(np.std(oot_flux)) if len(oot_flux) > 10 else float(np.std(flux))

    epoch_num = np.round((time - t0) / period).astype(int)
    odd_mask = in_transit & (epoch_num % 2 == 1)
    even_mask = in_transit & (epoch_num % 2 == 0)

    n_odd = int(odd_mask.sum())
    n_even = int(even_mask.sum())

    if n_odd < 3 or n_even < 3 or oot_std <= 0:
        return {
            "available": False,
            "n_odd_cadences": n_odd,
            "n_even_cadences": n_even,
            "odd_depth_ppm": None,
            "even_depth_ppm": None,
            "depth_diff_ppm": None,
            "uncertainty_ppm": None,
            "odd_even_sigma": None,
        }

    odd_depth = float(1.0 - np.median(flux[odd_mask]))
    even_depth = float(1.0 - np.median(flux[even_mask]))
    depth_diff = abs(odd_depth - even_depth)

    se_odd = oot_std / np.sqrt(n_odd)
    se_even = oot_std / np.sqrt(n_even)
    unc = float(np.sqrt(se_odd**2 + se_even**2))
    sigma = float(depth_diff / unc) if unc > 0 else 0.0

    return {
        "available": True,
        "n_odd_cadences": n_odd,
        "n_even_cadences": n_even,
        "odd_depth_ppm": round(odd_depth * 1e6, 2),
        "even_depth_ppm": round(even_depth * 1e6, 2),
        "depth_diff_ppm": round(depth_diff * 1e6, 2),
        "uncertainty_ppm": round(unc * 1e6, 2),
        "odd_even_sigma": round(sigma, 2),
    }
