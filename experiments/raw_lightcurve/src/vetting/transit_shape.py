"""Quantitative transit shape analysis (V-shape vs U-shape, symmetry, OOT scatter)."""

from typing import Dict
import numpy as np


def analyze_transit_shape(
    time: np.ndarray,
    flux: np.ndarray,
    period: float,
    t0: float,
    duration_hours: float,
) -> Dict:
    """
    Measure quantitative transit morphology:
    - v_shape_ratio = inner_depth / outer_depth (close to 1.0 = flat-bottom U-shape; >1.4 = V-shaped/grazing)
    - asymmetry_ratio = |left_depth - right_depth| / full_depth
    """
    duration_days = duration_hours / 24.0
    phase_days = ((time - t0 + 0.5 * period) % period) - 0.5 * period
    in_transit = np.abs(phase_days) <= 0.5 * duration_days
    out_of_transit = np.abs(phase_days) > 1.0 * duration_days

    oot_std_ppm = float(np.std(flux[out_of_transit]) * 1e6) if out_of_transit.sum() > 10 else float(np.std(flux) * 1e6)

    inner_mask = np.abs(phase_days) <= 0.25 * duration_days
    outer_mask = (np.abs(phase_days) > 0.25 * duration_days) & (np.abs(phase_days) <= 0.5 * duration_days)
    left_mask = (phase_days >= -0.5 * duration_days) & (phase_days < 0.0)
    right_mask = (phase_days > 0.0) & (phase_days <= 0.5 * duration_days)

    full_depth = float(1.0 - np.median(flux[in_transit])) if in_transit.sum() >= 3 else np.nan
    inner_depth = float(1.0 - np.median(flux[inner_mask])) if inner_mask.sum() >= 3 else np.nan
    outer_depth = float(1.0 - np.median(flux[outer_mask])) if outer_mask.sum() >= 3 else np.nan
    left_depth = float(1.0 - np.median(flux[left_mask])) if left_mask.sum() >= 3 else np.nan
    right_depth = float(1.0 - np.median(flux[right_mask])) if right_mask.sum() >= 3 else np.nan

    if np.isfinite(inner_depth) and np.isfinite(outer_depth) and outer_depth > 1e-6:
        v_shape_ratio = float(inner_depth / outer_depth)
        shape_class = "V-shaped" if v_shape_ratio > 1.45 else "U-shaped"
    else:
        v_shape_ratio = None
        shape_class = "undetermined"

    if np.isfinite(left_depth) and np.isfinite(right_depth) and np.isfinite(full_depth) and full_depth > 1e-6:
        asymmetry_ratio = float(abs(left_depth - right_depth) / full_depth)
    else:
        asymmetry_ratio = None

    return {
        "duration_hours": round(float(duration_hours), 3),
        "full_depth_ppm": round(full_depth * 1e6, 2) if np.isfinite(full_depth) else None,
        "inner_depth_ppm": round(inner_depth * 1e6, 2) if np.isfinite(inner_depth) else None,
        "outer_depth_ppm": round(outer_depth * 1e6, 2) if np.isfinite(outer_depth) else None,
        "v_shape_ratio": round(v_shape_ratio, 3) if v_shape_ratio is not None else None,
        "shape_class": shape_class,
        "asymmetry_ratio": round(asymmetry_ratio, 3) if asymmetry_ratio is not None else None,
        "oot_scatter_ppm": round(oot_std_ppm, 2),
    }
