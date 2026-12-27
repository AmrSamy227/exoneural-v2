"""Phase 5.1 Calibrated Transit Vetting Engine (uncertainty- and physics-aware)."""

from typing import Dict, List, Optional


def classify_secondary_eclipse(secondary: Dict, primary_depth_ppm: float) -> Dict:
    """
    Distinguish planetary thermal/reflected occultation from stellar eclipsing-binary secondary.
    - Planetary occultation: secondary_to_primary_ratio < 0.05 AND secondary_depth_ppm < 500
    - Possible stellar companion: secondary_snr >= 4.0 AND (ratio >= 0.05 OR depth >= 1000 ppm)
    """
    if not secondary.get("available"):
        return {"category": "unavailable", "eb_suspicion": False, "note": "Secondary eclipse unavailable"}

    snr = secondary.get("secondary_snr") or 0.0
    ratio = secondary.get("secondary_to_primary_ratio")
    sec_ppm = secondary.get("secondary_depth_ppm") or 0.0

    if snr < 4.0:
        return {
            "category": "none_detected",
            "eb_suspicion": False,
            "note": f"No significant secondary eclipse (SNR={snr:.1f} < 4.0)",
        }

    if ratio is not None and ratio < 0.05 and sec_ppm < 500.0:
        return {
            "category": "planetary_occultation_candidate",
            "eb_suspicion": False,
            "note": (
                f"Weak secondary eclipse (SNR={snr:.1f}, depth={sec_ppm:.0f} ppm, "
                f"ratio={ratio:.4f} < 0.05) consistent with planetary thermal/reflected light"
            ),
        }

    return {
        "category": "stellar_secondary_candidate",
        "eb_suspicion": True,
        "note": (
            f"Deep secondary eclipse near phase {secondary.get('best_secondary_phase')} "
            f"(SNR={snr:.1f}, depth={sec_ppm:.0f} ppm, ratio={ratio})"
        ),
    }


def run_calibrated_vetting(
    sde: float,
    bls_snr: float,
    primary_depth_ppm: float,
    duration_hours: float,
    kepmag: Optional[float],
    odd_even: Dict,
    secondary: Dict,
    shape: Dict,
    centroid_1d: Dict,
    tpf_2d: Optional[Dict],
    consistency: Dict,
) -> Dict:
    """
    Calibrated Phase 5.1 vetting rules:
    - Odd/even requires BOTH statistical significance (>=3.0 sigma) AND physical relative
      depth difference (>=5% of primary depth) to guard against 30-min cadence sampling jitter.
    - Secondary eclipse separates planetary occultations (<5% ratio, <500 ppm) from stellar EBs.
    - Bright-star saturation (KEPMAG <= 11.3) lowers 1D MOM_CENTR reliability; 2D TPF difference
      imaging takes precedence when available.
    - A single borderline indicator without corroboration yields INCONCLUSIVE rather than EB.
    """
    supporting: List[str] = []
    contradicting: List[str] = []
    cautions: List[str] = []
    available: List[str] = []
    missing: List[str] = []

    eb_score = 0.0
    artifact_flags = 0

    # 1. Periodic BLS signal & transit consistency
    if sde >= 8.0 and bls_snr >= 7.0:
        supporting.append(f"Strong periodic BLS signal (SDE={sde:.2f}, SNR={bls_snr:.1f})")
    else:
        contradicting.append(f"Weak periodic BLS signal (SDE={sde:.2f}, SNR={bls_snr:.1f})")
        artifact_flags += 1

    if consistency.get("available"):
        available.append("signal_consistency")
        n_tr = consistency["n_transits_measured"]
        pos_frac = consistency["positive_depth_fraction"]
        cv = consistency.get("depth_cv")
        if n_tr >= 3 and pos_frac is not None and pos_frac >= 0.8:
            supporting.append(f"Consistent positive dips across {n_tr} transits ({pos_frac*100:.0f}%)")
        else:
            contradicting.append(f"Inconsistent transits (n={n_tr}, pos_frac={pos_frac})")
            artifact_flags += 1
        if cv is not None and cv > 0.55:
            contradicting.append(f"High transit-to-transit depth scatter (CV={cv:.2f})")
            artifact_flags += 1
    else:
        missing.append("signal_consistency")

    # 2. Odd/Even comparison (with relative depth floor & long-cadence check)
    if odd_even.get("available"):
        available.append("odd_even_depth")
        oe_sig = odd_even["odd_even_sigma"]
        odd_d = odd_even["odd_depth_ppm"]
        even_d = odd_even["even_depth_ppm"]
        mean_d = max(1.0, 0.5 * (abs(odd_d) + abs(even_d)))
        rel_diff = abs(odd_d - even_d) / mean_d

        if oe_sig >= 3.0 and rel_diff >= 0.05:
            contradicting.append(
                f"Alternating odd/even depths ({oe_sig:.2f} sigma, {rel_diff*100:.1f}% rel diff)"
            )
            eb_score += 1.0
        elif oe_sig >= 3.0 and rel_diff < 0.05:
            cautions.append(
                f"Odd/even statistical diff ({oe_sig:.2f} sigma) is <5% of depth ({rel_diff*100:.1f}%) "
                f"— consistent with 30-min cadence sampling jitter (dur={duration_hours:.2f}h)"
            )
            supporting.append(f"Odd/even depths physically consistent ({rel_diff*100:.1f}% rel diff)")
        else:
            supporting.append(f"Odd/even depths consistent ({oe_sig:.2f} sigma, {rel_diff*100:.1f}% rel diff)")
    else:
        missing.append("odd_even_depth")

    # 3. Secondary eclipse (planetary occultation vs stellar companion)
    sec_interp = classify_secondary_eclipse(secondary, primary_depth_ppm)
    if secondary.get("available"):
        available.append("secondary_eclipse")
        if sec_interp["eb_suspicion"]:
            contradicting.append(sec_interp["note"])
            sec_ratio = secondary.get("secondary_to_primary_ratio") or 0.0
            eb_score += 1.5 if sec_ratio >= 0.20 else 1.0
        else:
            supporting.append(sec_interp["note"])
    else:
        missing.append("secondary_eclipse")

    # 4. Transit shape & physical depth
    if shape.get("v_shape_ratio") is not None:
        available.append("transit_shape")
        v_rat = shape["v_shape_ratio"]
        if v_rat > 1.45:
            contradicting.append(f"V-shaped grazing profile (inner/outer ratio={v_rat:.2f})")
            eb_score += 1.0
        else:
            supporting.append(f"U-shaped/flat-bottomed profile (inner/outer ratio={v_rat:.2f})")
    else:
        missing.append("transit_shape")

    if primary_depth_ppm > 30_000:
        contradicting.append(f"Very deep eclipse ({primary_depth_ppm:.0f} ppm > 3% stellar flux)")
        eb_score += 1.0

    # 5. Centroid diagnostics (prefer 2D TPF difference image; account for bright-star saturation)
    is_bright_saturated = kepmag is not None and kepmag <= 11.3
    if tpf_2d and tpf_2d.get("available"):
        available.append("tpf_2d_difference_imaging")
        tpf_px = tpf_2d["tpf_shift_px"]
        tpf_sig = tpf_2d["tpf_shift_sigma"]
        if tpf_px >= 0.35 and tpf_sig >= 3.5:
            contradicting.append(f"2D TPF difference-image centroid shift ({tpf_px:.3f} px, {tpf_sig:.1f} sigma)")
            eb_score += 1.5
        elif is_bright_saturated and tpf_px < 0.35:
            supporting.append(f"2D TPF centroid stable ({tpf_px:.3f} px) despite bright-star saturation (Kp={kepmag:.2f})")
        else:
            supporting.append(f"2D TPF difference-image centroid stable ({tpf_px:.3f} px, {tpf_sig:.1f} sigma)")
    else:
        missing.append("tpf_2d_difference_imaging")

    if centroid_1d.get("available"):
        available.append("pixel_centroid_1d")
        c_sig = centroid_1d["centroid_shift_sigma"]
        c_px = centroid_1d["centroid_shift_px"]
        if is_bright_saturated and c_px < 0.002:
            cautions.append(
                f"1D MOM_CENTR shift ({c_px:.5f} px, {c_sig:.1f} sigma) discounted due to bright-star saturation (Kp={kepmag:.2f} <= 11.3)"
            )
        elif c_sig >= 4.0 and c_px >= 0.0005:
            contradicting.append(f"1D flux-weighted centroid shift ({c_px:.5f} px, {c_sig:.1f} sigma)")
            eb_score += 1.0
        else:
            supporting.append(f"1D centroid stable ({c_px:.5f} px, {c_sig:.1f} sigma)")
    else:
        missing.append("pixel_centroid_1d")

    # Calibrated decision logic
    if eb_score >= 2.0:
        assessment = "POSSIBLE_ECLIPSING_BINARY"
        confidence = min(0.95, 0.55 + 0.12 * eb_score)
        explanation = "Multiple independent diagnostics indicate an eclipsing binary or background blend."
    elif artifact_flags >= 2 or (sde < 7.0 and bls_snr < 6.0):
        assessment = "POSSIBLE_INSTRUMENTAL_ARTIFACT"
        confidence = min(0.90, 0.50 + 0.15 * artifact_flags)
        explanation = "Periodic signal is weak or inconsistent across epochs, consistent with noise/systematics."
    elif eb_score > 0 or artifact_flags > 0:
        assessment = "INCONCLUSIVE"
        confidence = 0.50
        explanation = "Conflicting or single borderline indicator detected; follow-up vetting required."
    elif len(available) >= 3:
        assessment = "PLANETARY_TRANSIT_LIKE"
        confidence = 0.85
        explanation = "Consistent U-shaped transits with no significant stellar secondary eclipse, odd/even asymmetry, or centroid offset."
    else:
        assessment = "INCONCLUSIVE"
        confidence = 0.45
        explanation = "Insufficient diagnostic coverage to classify reliably."

    return {
        "assessment": assessment,
        "confidence": round(confidence, 2),
        "eb_score": round(eb_score, 2),
        "artifact_flag_count": artifact_flags,
        "secondary_interpretation": sec_interp["category"],
        "bright_star_saturation_caution": is_bright_saturated,
        "supporting_evidence": supporting,
        "contradicting_evidence": contradicting,
        "cautions": cautions,
        "available_diagnostics": available,
        "missing_diagnostics": missing,
        "explanation": explanation,
    }
