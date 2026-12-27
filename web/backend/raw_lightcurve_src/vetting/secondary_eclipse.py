"""Secondary eclipse search around orbital phase 0.5."""

from typing import Dict
import numpy as np


def search_secondary_eclipse(
    time: np.ndarray,
    flux: np.ndarray,
    period: float,
    t0: float,
    duration_hours: float,
    primary_depth_ppm: float,
    phase_window: float = 0.15,
) -> Dict:
    """
    Search for a secondary eclipse near phase 0.5 (in [0.5 - phase_window, 0.5 + phase_window])
    using a sliding box window of width `duration_hours / 24 / period`.
    """
    duration_days = duration_hours / 24.0
    half_dur_phase = 0.5 * (duration_days / period)

    # Fold phase into [0, 1) with primary transit at phase 0
    phase_01 = ((time - t0) / period) % 1.0
    # Out-of-transit & out-of-secondary baseline
    baseline_mask = (np.abs(((phase_01 + 0.5) % 1.0) - 0.5) > 2.0 * half_dur_phase) & (
        np.abs(phase_01 - 0.5) > (phase_window + half_dur_phase)
    )
    oot_flux = flux[baseline_mask] if baseline_mask.sum() > 20 else flux
    oot_std = float(np.std(oot_flux))

    # Scan candidate secondary centers around phase 0.5
    grid_centers = np.linspace(0.5 - phase_window, 0.5 + phase_window, 61)
    best_snr = -np.inf
    best_phase = 0.5
    best_depth = 0.0
    best_unc = 0.0
    best_n = 0

    for center in grid_centers:
        in_sec = np.abs(phase_01 - center) <= half_dur_phase
        n_sec = int(in_sec.sum())
        if n_sec < 3:
            continue
        depth = float(1.0 - np.median(flux[in_sec]))
        unc = oot_std / np.sqrt(n_sec) if oot_std > 0 else 1e-6
        snr = depth / unc if unc > 0 else 0.0
        if snr > best_snr:
            best_snr = snr
            best_phase = float(center)
            best_depth = depth
            best_unc = float(unc)
            best_n = n_sec

    if best_snr == -np.inf:
        return {
            "available": False,
            "best_secondary_phase": None,
            "secondary_depth_ppm": None,
            "secondary_uncertainty_ppm": None,
            "secondary_snr": None,
            "secondary_to_primary_ratio": None,
        }

    sec_ppm = best_depth * 1e6
    ratio = float(sec_ppm / primary_depth_ppm) if primary_depth_ppm > 0 else None

    return {
        "available": True,
        "best_secondary_phase": round(best_phase, 4),
        "n_secondary_cadences": best_n,
        "secondary_depth_ppm": round(sec_ppm, 2),
        "secondary_uncertainty_ppm": round(best_unc * 1e6, 2),
        "secondary_snr": round(float(best_snr), 2),
        "secondary_to_primary_ratio": round(ratio, 4) if ratio is not None else None,
    }
