"""Phase 5.2 False-Positive Taxonomy Vetting Engine."""

from typing import Dict, List, Optional
from src.vetting.calibrated_vetting import classify_secondary_eclipse

PHASE5_2_TAXONOMY = (
    "PLANETARY_TRANSIT_LIKE",
    "POSSIBLE_ECLIPSING_BINARY",
    "POSSIBLE_BACKGROUND_ECLIPSING_BINARY",
    "POSSIBLE_OFF_TARGET_CONTAMINANT",
    "POSSIBLE_INSTRUMENTAL_ARTIFACT",
    "INCONCLUSIVE",
)


def run_taxonomy_vetting(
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
    6-class scientific vetting engine separating on-target eclipsing binaries,
    background eclipsing binaries, unidentified off-target contaminants,
    instrumental artifacts, planetary-like transits, and inconclusive cases.
    """
    supporting: List[str] = []
    contradicting: List[str] = []
    cautions: List[str] = []
    available: List[str] = []
    missing: List[str] = []

    eb_score = 0.0
    artifact_flags = 0
    off_target_evidence = False

    # 1. Signal strength & transit consistency
    if sde >= 8.0 and bls_snr >= 7.0:
        supporting.append(f"Periodic BLS signal (SDE={sde:.2f}, SNR={bls_snr:.1f})")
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

    # 2. Event-level Odd/Even comparison
    if odd_even.get("available"):
        available.append("odd_even_event_level")
        oe_sig = odd_even["event_odd_even_sigma"]
        odd_d = odd_even["odd_depth_ppm"]
        even_d = odd_even["even_depth_ppm"]
        mean_d = max(1.0, 0.5 * (abs(odd_d) + abs(even_d)))
        rel_diff = abs(odd_d - even_d) / mean_d
        if oe_sig >= 3.0 and rel_diff >= 0.05:
            contradicting.append(f"Event-level alternating odd/even depths ({oe_sig:.2f} sigma, {rel_diff*100:.1f}% diff)")
            eb_score += 1.5
        else:
            supporting.append(f"Event-level odd/even depths consistent ({oe_sig:.2f} sigma, unc={odd_even['event_uncertainty_ppm']:.0f} ppm)")
    else:
        missing.append("odd_even_event_level")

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
            supporting.append(f"U-shaped profile (inner/outer ratio={v_rat:.2f})")
    else:
        missing.append("transit_shape")

    if primary_depth_ppm > 30_000:
        contradicting.append(f"Very deep eclipse ({primary_depth_ppm:.0f} ppm > 3% stellar flux)")
        eb_score += 1.0

    # 5. Centroid diagnostics (2D TPF bootstrap + 1D MOM_CENTR)
    is_saturated = (kepmag is not None and kepmag <= 11.3) or bool(tpf_2d and tpf_2d.get("saturated_pixels"))
    if tpf_2d and tpf_2d.get("available"):
        available.append("tpf_2d_bootstrap")
        tpf_px = tpf_2d["tpf_shift_px"]
        tpf_sig = tpf_2d.get("tpf_shift_sigma") or 0.0
        if is_saturated:
            cautions.append(f"TPF aperture contains saturated pixels (Kp={kepmag}); 2D shift={tpf_px:.3f} px ({tpf_sig:.2f} sigma) treated with caution")
        elif tpf_sig >= 2.5 and tpf_px >= 0.35:
            contradicting.append(f"2D TPF off-target centroid shift ({tpf_px:.3f} +/- {tpf_2d.get('tpf_uncertainty_px')} px, {tpf_sig:.2f} sigma)")
            off_target_evidence = True
        else:
            supporting.append(f"2D TPF centroid consistent with target ({tpf_px:.3f} px, {tpf_sig:.2f} sigma)")
    else:
        missing.append("tpf_2d_bootstrap")

    if centroid_1d.get("available"):
        available.append("pixel_centroid_1d")
        c_sig = centroid_1d["centroid_shift_sigma"]
        c_px = centroid_1d["centroid_shift_px"]
        if is_saturated and c_px < 0.002:
            cautions.append(f"1D MOM_CENTR shift ({c_px:.5f} px, {c_sig:.1f} sigma) discounted due to bright-star saturation")
        elif c_sig >= 4.0 and c_px >= 0.0005:
            contradicting.append(f"1D flux-weighted centroid shift ({c_px:.5f} px, {c_sig:.1f} sigma)")
            off_target_evidence = True
        else:
            supporting.append(f"1D centroid consistent with target ({c_px:.5f} px, {c_sig:.1f} sigma)")
    else:
        missing.append("pixel_centroid_1d")

    # 6. Taxonomy decision
    if off_target_evidence and eb_score >= 1.5:
        assessment = "POSSIBLE_BACKGROUND_ECLIPSING_BINARY"
        confidence = 0.85
        explanation = "Significant off-target centroid displacement combined with eclipsing-binary indicators (e.g., V-shape, deep secondary) points to a background eclipsing binary."
    elif off_target_evidence:
        assessment = "POSSIBLE_OFF_TARGET_CONTAMINANT"
        confidence = 0.75
        explanation = "Centroid displacement indicates an off-target contaminating source without conclusive binary-star indicators."
    elif eb_score >= 2.0:
        assessment = "POSSIBLE_ECLIPSING_BINARY"
        confidence = min(0.95, 0.55 + 0.12 * eb_score)
        explanation = "On-target (or unlocalized) signal exhibits multiple eclipsing-binary indicators."
    elif artifact_flags >= 2 or (sde < 7.0 and bls_snr < 6.0):
        assessment = "POSSIBLE_INSTRUMENTAL_ARTIFACT"
        confidence = min(0.90, 0.50 + 0.15 * artifact_flags)
        explanation = "Signal is weak or inconsistent across epochs, consistent with noise or instrumental systematics."
    elif eb_score > 0 or artifact_flags > 0:
        assessment = "INCONCLUSIVE"
        confidence = 0.50
        explanation = "Conflicting or single borderline indicator detected; follow-up required."
    elif len(available) >= 3:
        assessment = "PLANETARY_TRANSIT_LIKE"
        confidence = 0.85
        explanation = "Consistent U-shaped transits on target with no significant stellar secondary, event-level odd/even asymmetry, or centroid offset."
    else:
        assessment = "INCONCLUSIVE"
        confidence = 0.45
        explanation = "Insufficient diagnostic coverage."

    return {
        "assessment": assessment,
        "confidence": round(confidence, 2),
        "eb_score": round(eb_score, 2),
        "off_target_evidence": off_target_evidence,
        "artifact_flag_count": artifact_flags,
        "secondary_interpretation": sec_interp["category"],
        "saturated_caution": is_saturated,
        "supporting_evidence": supporting,
        "contradicting_evidence": contradicting,
        "cautions": cautions,
        "available_diagnostics": available,
        "missing_diagnostics": missing,
        "explanation": explanation,
    }
