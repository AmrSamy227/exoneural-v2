"""Event-level and cadence-level odd/even transit depth comparison."""

from typing import Dict
import numpy as np


def analyze_odd_even_event_level(
    time: np.ndarray,
    flux: np.ndarray,
    period: float,
    t0: float,
    duration_hours: float,
) -> Dict:
    """
    Compute odd vs. even transit depths using event-level (per-transit) statistics
    to account for correlated intra-transit noise and long-cadence sampling jitter.
    Also reports cadence-level OOT-scatter uncertainty for comparison.
    """
    duration_days = duration_hours / 24.0
    epoch_num = np.round((time - t0) / period).astype(int)
    phase_days = (time - t0) - epoch_num * period
    in_transit = np.abs(phase_days) <= 0.5 * duration_days
    out_of_transit = np.abs(phase_days) > 1.0 * duration_days

    oot_std = float(np.std(flux[out_of_transit])) if out_of_transit.sum() > 10 else float(np.std(flux))
    odd_cad_mask = in_transit & (epoch_num % 2 == 1)
    even_cad_mask = in_transit & (epoch_num % 2 == 0)

    odd_events = []
    even_events = []
    for ep in np.unique(epoch_num[in_transit]):
        m = (epoch_num == ep) & in_transit
        if m.sum() >= 1:
            depth_ppm = float((1.0 - np.median(flux[m])) * 1e6)
            if ep % 2 == 1:
                odd_events.append(depth_ppm)
            else:
                even_events.append(depth_ppm)

    n_odd_ev = len(odd_events)
    n_even_ev = len(even_events)
    n_odd_cad = int(odd_cad_mask.sum())
    n_even_cad = int(even_cad_mask.sum())

    if n_odd_ev < 2 or n_even_ev < 2 or n_odd_cad < 3 or n_even_cad < 3:
        return {
            "available": False,
            "n_odd_events": n_odd_ev,
            "n_even_events": n_even_ev,
            "n_odd_cadences": n_odd_cad,
            "n_even_cadences": n_even_cad,
            "odd_depth_ppm": None,
            "even_depth_ppm": None,
            "event_uncertainty_ppm": None,
            "event_odd_even_sigma": None,
            "cadence_uncertainty_ppm": None,
            "cadence_odd_even_sigma": None,
        }

    odd_arr = np.asarray(odd_events, dtype=np.float64)
    even_arr = np.asarray(even_events, dtype=np.float64)

    odd_med = float(np.median(odd_arr))
    even_med = float(np.median(even_arr))
    diff_ppm = abs(odd_med - even_med)

    se_odd_ev = float(np.std(odd_arr, ddof=1) / np.sqrt(n_odd_ev))
    se_even_ev = float(np.std(even_arr, ddof=1) / np.sqrt(n_even_ev))
    event_unc = float(np.hypot(se_odd_ev, se_even_ev))
    event_sig = float(diff_ppm / event_unc) if event_unc > 0 else 0.0

    # Cadence-level reference (oot_std * sqrt(1/n_odd + 1/n_even))
    cad_unc = float(oot_std * 1e6 * np.sqrt(1.0 / n_odd_cad + 1.0 / n_even_cad)) if oot_std > 0 else 0.0
    cad_odd = float((1.0 - np.median(flux[odd_cad_mask])) * 1e6)
    cad_even = float((1.0 - np.median(flux[even_cad_mask])) * 1e6)
    cad_sig = float(abs(cad_odd - cad_even) / cad_unc) if cad_unc > 0 else 0.0

    return {
        "available": True,
        "n_odd_events": n_odd_ev,
        "n_even_events": n_even_ev,
        "n_odd_cadences": n_odd_cad,
        "n_even_cadences": n_even_cad,
        "odd_depth_ppm": round(odd_med, 2),
        "even_depth_ppm": round(even_med, 2),
        "depth_diff_ppm": round(diff_ppm, 2),
        "event_uncertainty_ppm": round(event_unc, 2),
        "event_odd_even_sigma": round(event_sig, 2),
        "cadence_uncertainty_ppm": round(cad_unc, 2),
        "cadence_odd_even_sigma": round(cad_sig, 2),
    }
