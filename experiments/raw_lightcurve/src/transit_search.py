"""Periodic transit search using Astropy BoxLeastSquares (BLS)."""

from typing import Dict, Optional
from astropy.timeseries import BoxLeastSquares
import numpy as np


def run_bls_search(
    time: np.ndarray,
    flux: np.ndarray,
    min_period: float = 0.5,
    max_period: Optional[float] = None,
    durations_hours: Optional[np.ndarray] = None,
    frequency_factor: float = 5.0,
) -> Dict:
    """
    Execute a Box Least Squares (BLS) periodogram search on detrended relative flux.
    """
    baseline = float(np.max(time) - np.min(time))
    if max_period is None:
        max_period = min(30.0, max(2.0, baseline / 2.2))

    if durations_hours is None:
        durations_hours = np.array([0.8, 1.2, 1.8, 2.5, 3.5, 4.5, 6.0, 8.0])
    durations_days = durations_hours / 24.0
    durations_days = durations_days[durations_days < min_period * 0.8]
    if len(durations_days) == 0:
        durations_days = np.array([0.05, 0.1, 0.15])

    bls = BoxLeastSquares(time, flux)
    periodogram = bls.autopower(
        durations_days,
        minimum_period=min_period,
        maximum_period=max_period,
        frequency_factor=frequency_factor,
    )

    powers = np.asarray(periodogram.power, dtype=np.float64)
    periods = np.asarray(periodogram.period, dtype=np.float64)
    best_idx = int(np.nanargmax(powers))

    best_period = float(periods[best_idx])
    best_duration_days = float(periodogram.duration[best_idx])
    best_t0 = float(periodogram.transit_time[best_idx])
    best_depth = float(periodogram.depth[best_idx])
    best_power = float(powers[best_idx])

    # Signal Detection Efficiency (SDE) = (peak - median) / std
    med_power = float(np.nanmedian(powers))
    std_power = float(np.nanstd(powers))
    sde = (best_power - med_power) / std_power if std_power > 0 else 0.0

    # Compute BLS model & SNR from out-of-transit scatter and in-transit cadence count
    stats = bls.compute_stats(best_period, best_duration_days, best_t0)
    phase = ((time - best_t0 + 0.5 * best_period) % best_period) - 0.5 * best_period
    in_transit = np.abs(phase) <= 0.5 * best_duration_days
    out_of_transit = ~in_transit
    oot_std = float(np.std(flux[out_of_transit])) if out_of_transit.sum() > 10 else float(np.std(flux))
    n_it = int(in_transit.sum())
    bls_snr = float(best_depth / (oot_std / np.sqrt(n_it))) if oot_std > 0 and n_it > 0 else 0.0

    model_flux = bls.model(time, best_period, best_duration_days, best_t0)

    return {
        "best_period_days": best_period,
        "best_duration_hours": best_duration_days * 24.0,
        "best_t0_bkjd": best_t0,
        "best_depth_rel": best_depth,
        "best_depth_ppm": best_depth * 1e6,
        "bls_power": best_power,
        "sde": float(sde),
        "bls_snr": bls_snr,
        "periods_grid": periods,
        "power_grid": powers,
        "model_flux": np.asarray(model_flux, dtype=np.float64),
        "per_transit_count": int(np.sum(np.asarray(stats["per_transit_count"]) > 0)),
    }
