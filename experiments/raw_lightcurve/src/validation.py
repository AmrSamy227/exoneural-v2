"""Validation of raw light-curve BLS detections against reference NASA periods."""

from typing import Dict


def evaluate_period_recovery(
    detected_period: float,
    reference_period: float,
    rel_tol: float = 0.02,
) -> Dict:
    """
    Compare detected BLS period against an independent reference orbital period,
    also checking 0.5x and 2x harmonic aliases.
    """
    if reference_period <= 0 or detected_period <= 0:
        return {
            "rel_error": None,
            "harmonic_match": "invalid",
            "period_recovered": False,
        }

    rel_err_1x = abs(detected_period - reference_period) / reference_period
    rel_err_half = abs(detected_period - 0.5 * reference_period) / (0.5 * reference_period)
    rel_err_2x = abs(detected_period - 2.0 * reference_period) / (2.0 * reference_period)

    if rel_err_1x <= rel_tol:
        match_type = "exact_1x"
        recovered = True
    elif rel_err_half <= rel_tol:
        match_type = "half_period_alias"
        recovered = True
    elif rel_err_2x <= rel_tol:
        match_type = "double_period_alias"
        recovered = True
    else:
        match_type = "mismatch"
        recovered = False

    return {
        "rel_error_1x": round(float(rel_err_1x), 6),
        "best_harmonic_rel_error": round(float(min(rel_err_1x, rel_err_half, rel_err_2x)), 6),
        "harmonic_match": match_type,
        "period_recovered": recovered,
    }
