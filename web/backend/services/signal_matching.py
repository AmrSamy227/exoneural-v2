"""
Signal Matching Engine: compares BLS detections from raw light curves
against cataloged NASA Exoplanet Archive KOI entries.
"""

from typing import Any, Dict, List, Optional

BKJD_TO_BJD_OFFSET = 2454833.0


def normalize_epoch_to_bkjd(epoch: Optional[float], system: str = "BKJD") -> Optional[float]:
    """
    Normalize a transit epoch to Kepler Barycentric Julian Date (BKJD = BJD - 2454833.0).
    If `system` is 'BJD' or epoch > 2,000,000, converts BJD -> BKJD.
    """
    if epoch is None:
        return None
    sys_upper = (system or "BKJD").upper()
    if sys_upper == "BJD" or epoch > 2_000_000.0:
        return float(epoch) - BKJD_TO_BJD_OFFSET
    return float(epoch)


def _compute_epoch_phase_diff_days(
    det_t0_bkjd: Optional[float],
    cat_t0_bkjd: Optional[float],
    period_days: float,
) -> Optional[float]:
    """Minimum wrapped phase offset in days between two BKJD epochs at `period_days`."""
    if det_t0_bkjd is None or cat_t0_bkjd is None or period_days <= 0:
        return None
    diff = ((det_t0_bkjd - cat_t0_bkjd + 0.5 * period_days) % period_days) - 0.5 * period_days
    return abs(float(diff))


def _period_tolerance_from_detection(sde: Optional[float], baseline_days: Optional[float]) -> float:
    """
    Compute a physically grounded relative period tolerance.
    Shorter baselines or weaker SDEs have slightly wider uncertainty, bounded in [0.005, 0.02].
    """
    tol = 0.01
    if baseline_days is not None and baseline_days < 60.0:
        tol += 0.005
    if sde is not None and sde < 12.0:
        tol += 0.005
    return min(0.02, max(0.005, tol))


def match_signal_to_catalog(
    detected_signal: Dict[str, Any],
    koi_objects: List[Dict[str, Any]],
    baseline_days: Optional[float] = None,
    epoch_system: str = "BKJD",
) -> Dict[str, Any]:
    """
    Compare a single detected BLS signal against cataloged KOI objects.
    Returns explicit matching outcome without inventing calibrated probabilities.
    """
    signal_id = detected_signal.get("signal_id", "BLS-1")
    det_p = detected_signal.get("detected_period_days")
    det_t0 = normalize_epoch_to_bkjd(detected_signal.get("detected_epoch_bkjd"), system=epoch_system)
    det_dur = detected_signal.get("detected_duration_hours")
    det_depth = detected_signal.get("measured_depth_ppm") or detected_signal.get("bls_depth_ppm")
    sde = detected_signal.get("sde")

    if det_p is None or det_p <= 0:
        return {
            "signal_id": signal_id,
            "outcome": "INSUFFICIENT_DATA",
            "user_summary": "Not enough information to compare this signal.",
            "matched_object_id": None,
            "matched_kepler_name": None,
            "catalog_disposition": None,
            "disposition_label": None,
            "harmonic_ratio": None,
            "period_diff_days": None,
            "period_rel_diff": None,
            "epoch_diff_days": None,
            "supporting_measurements": {},
            "explanation": "Detected period is missing or invalid.",
            "limitations": ["No valid orbital period was measured."],
            "candidate_matches": [],
        }

    if not koi_objects:
        return {
            "signal_id": signal_id,
            "outcome": "NO_KNOWN_MATCH",
            "user_summary": "No matching object was found in the current archive search.",
            "matched_object_id": None,
            "matched_kepler_name": None,
            "catalog_disposition": None,
            "disposition_label": None,
            "harmonic_ratio": None,
            "period_diff_days": None,
            "period_rel_diff": None,
            "epoch_diff_days": None,
            "supporting_measurements": {},
            "explanation": "This signal was detected in the available light-curve data but was not matched to a known object in the archive. Additional observations and independent validation are required.",
            "limitations": ["Archive returned no KOI records for this KIC ID."],
            "candidate_matches": [],
        }

    rel_tol = _period_tolerance_from_detection(sde, baseline_days)
    candidates: List[Dict[str, Any]] = []

    for koi in koi_objects:
        cat_p = koi.get("koi_period")
        if cat_p is None or cat_p <= 0:
            continue

        cat_t0 = normalize_epoch_to_bkjd(koi.get("koi_time0bk"), system="BKJD")
        cat_dur = koi.get("koi_duration")
        cat_depth = koi.get("koi_depth")

        # Test 1:1, 1:2 (detected = 0.5 * catalog), and 2:1 (detected = 2 * catalog)
        harmonic_checks = [
            ("1:1", cat_p),
            ("1:2", 0.5 * cat_p),
            ("2:1", 2.0 * cat_p),
        ]
        best_h = None
        for ratio_label, target_p in harmonic_checks:
            rel_err = abs(det_p - target_p) / target_p
            if rel_err <= rel_tol:
                if best_h is None or rel_err < best_h["rel_err"]:
                    best_h = {"ratio": ratio_label, "target_p": target_p, "rel_err": rel_err}

        if best_h is None:
            continue

        epoch_diff = _compute_epoch_phase_diff_days(det_t0, cat_t0, cat_p)
        dur_diff_h = abs(det_dur - cat_dur) if (det_dur is not None and cat_dur is not None) else None
        depth_ratio = (det_depth / cat_depth) if (det_depth is not None and cat_depth and cat_depth > 0) else None

        if best_h["ratio"] == "1:1":
            # Epoch agreement is required for EXACT_OR_STRONG_MATCH; missing or mismatched epoch -> POSSIBLE_MATCH
            if epoch_diff is not None and epoch_diff <= max(0.25, 0.1 * cat_p):
                outcome = "EXACT_OR_STRONG_MATCH"
            else:
                outcome = "POSSIBLE_MATCH"
        else:
            outcome = "POSSIBLE_HARMONIC_MATCH"

        candidates.append({
            "catalog_object_id": koi.get("kepoi_name"),
            "kepler_name": koi.get("kepler_name"),
            "catalog_disposition": koi.get("koi_disposition"),
            "disposition_label": koi.get("disposition_label"),
            "outcome": outcome,
            "harmonic_ratio": best_h["ratio"],
            "period_diff_days": round(abs(det_p - best_h["target_p"]), 6),
            "period_rel_diff": round(best_h["rel_err"], 6),
            "epoch_diff_days": round(epoch_diff, 4) if epoch_diff is not None else None,
            "supporting_measurements": {
                "detected_period_days": round(det_p, 6),
                "catalog_period_days": round(cat_p, 6),
                "duration_diff_hours": round(dur_diff_h, 3) if dur_diff_h is not None else None,
                "depth_ratio_det_over_cat": round(depth_ratio, 3) if depth_ratio is not None else None,
            },
        })

    if not candidates:
        return {
            "signal_id": signal_id,
            "outcome": "NO_KNOWN_MATCH",
            "user_summary": "No matching object was found in the current archive search.",
            "matched_object_id": None,
            "matched_kepler_name": None,
            "catalog_disposition": None,
            "disposition_label": None,
            "harmonic_ratio": None,
            "period_diff_days": None,
            "period_rel_diff": None,
            "epoch_diff_days": None,
            "supporting_measurements": {"detected_period_days": round(det_p, 6)},
            "explanation": "This signal was detected in the available light-curve data but was not matched to a known object in the archive. Additional observations and independent validation are required.",
            "limitations": [f"Checked {len(koi_objects)} cataloged KOI(s) within relative period tolerance ±{rel_tol*100:.1f}% (1:1, 1:2, 2:1)."],
            "candidate_matches": [],
        }

    # Rank: exact 1:1 before harmonic, then smallest period_rel_diff
    priority = {"EXACT_OR_STRONG_MATCH": 0, "POSSIBLE_MATCH": 1, "POSSIBLE_HARMONIC_MATCH": 2}
    candidates.sort(key=lambda c: (priority.get(c["outcome"], 9), c["period_rel_diff"]))
    best = candidates[0]

    disp = best["catalog_disposition"]
    if best["outcome"] == "POSSIBLE_HARMONIC_MATCH":
        user_summary = f"Possible match — the detected period may be a {best['harmonic_ratio']} harmonic of a known signal ({best['catalog_object_id']})."
    elif disp == "CONFIRMED":
        user_summary = "Matches a previously confirmed planet."
    elif disp == "CANDIDATE":
        user_summary = "Matches a previously reported planet candidate."
    elif disp == "FALSE POSITIVE":
        user_summary = "Matches a previously classified false positive."
    else:
        user_summary = "Matches a previously reported signal in the NASA archive."

    limitations = []
    if len(candidates) > 1:
        limitations.append(f"Multiple catalog objects ({len(candidates)}) matched within tolerance; showing closest period match.")
    if best["epoch_diff_days"] is None:
        limitations.append("Transit epoch comparison was unavailable for this match.")

    return {
        "signal_id": signal_id,
        "outcome": best["outcome"],
        "user_summary": user_summary,
        "matched_object_id": best["catalog_object_id"],
        "matched_kepler_name": best["kepler_name"],
        "catalog_disposition": disp,
        "disposition_label": best["disposition_label"],
        "harmonic_ratio": best["harmonic_ratio"],
        "period_diff_days": best["period_diff_days"],
        "period_rel_diff": best["period_rel_diff"],
        "epoch_diff_days": best["epoch_diff_days"],
        "supporting_measurements": best["supporting_measurements"],
        "explanation": (
            f"Matched {best['catalog_object_id']}"
            + (f" ({best['kepler_name']})" if best.get("kepler_name") else "")
            + f" [{best['disposition_label']}] at {best['harmonic_ratio']} period ratio (rel diff {best['period_rel_diff']*100:.3f}%)."
        ),
        "limitations": limitations,
        "candidate_matches": candidates,
    }


def match_signals_batch(
    detected_signals: List[Dict[str, Any]],
    koi_objects: List[Dict[str, Any]],
    baseline_days: Optional[float] = None,
) -> List[Dict[str, Any]]:
    return [
        match_signal_to_catalog(sig, koi_objects, baseline_days=baseline_days)
        for sig in detected_signals
    ]
