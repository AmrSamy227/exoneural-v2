"""Transparent rule-based transit vetting engine (no catalog/Robovetter leakage)."""

from typing import Dict, List


VETTING_CATEGORIES = (
    "PLANETARY_TRANSIT_LIKE",
    "POSSIBLE_ECLIPSING_BINARY",
    "POSSIBLE_INSTRUMENTAL_ARTIFACT",
    "INCONCLUSIVE",
)


def run_vetting_assessment(
    sde: float,
    bls_snr: float,
    primary_depth_ppm: float,
    odd_even: Dict,
    secondary: Dict,
    shape: Dict,
    centroid: Dict,
    consistency: Dict,
) -> Dict:
    """
    Combine physical light-curve diagnostics into a transparent vetting assessment.
    Does not use any catalog disposition or Robovetter flags.
    """
    supporting: List[str] = []
    contradicting: List[str] = []
    available: List[str] = []
    missing: List[str] = []

    eb_flags = 0
    artifact_flags = 0

    # 1. Signal significance & consistency
    if sde >= 8.0 and bls_snr >= 7.0:
        supporting.append(f"Strong periodic BLS signal (SDE={sde:.2f}, SNR={bls_snr:.1f})")
    else:
        contradicting.append(f"Weak/marginal periodic BLS signal (SDE={sde:.2f}, SNR={bls_snr:.1f})")
        artifact_flags += 1

    if consistency.get("available"):
        available.append("signal_consistency")
        n_tr = consistency["n_transits_measured"]
        pos_frac = consistency["positive_depth_fraction"]
        cv = consistency.get("depth_cv")
        if n_tr >= 3 and pos_frac is not None and pos_frac >= 0.8:
            supporting.append(f"Consistent positive dips across {n_tr} transits ({pos_frac*100:.0f}%)")
        elif n_tr < 3 or (pos_frac is not None and pos_frac < 0.6):
            contradicting.append(f"Inconsistent or sparse transits (n={n_tr}, pos_frac={pos_frac})")
            artifact_flags += 1
        if cv is not None and cv > 0.6:
            contradicting.append(f"High transit-to-transit depth scatter (CV={cv:.2f})")
            artifact_flags += 1
    else:
        missing.append("signal_consistency")

    # 2. Odd/Even depth comparison
    if odd_even.get("available"):
        available.append("odd_even_depth")
        oe_sig = odd_even["odd_even_sigma"]
        if oe_sig >= 3.0:
            contradicting.append(
                f"Significant odd/even depth difference ({oe_sig:.2f} sigma: "
                f"odd={odd_even['odd_depth_ppm']:.0f} vs even={odd_even['even_depth_ppm']:.0f} ppm)"
            )
            eb_flags += 1
        else:
            supporting.append(f"Odd/even depths consistent ({oe_sig:.2f} sigma)")
    else:
        missing.append("odd_even_depth")

    # 3. Secondary eclipse check
    if secondary.get("available"):
        available.append("secondary_eclipse")
        sec_snr = secondary["secondary_snr"]
        sec_ratio = secondary["secondary_to_primary_ratio"]
        if sec_snr >= 4.0 and sec_ratio is not None and sec_ratio >= 0.05:
            contradicting.append(
                f"Significant secondary eclipse near phase {secondary['best_secondary_phase']:.2f} "
                f"(SNR={sec_snr:.1f}, depth ratio={sec_ratio:.3f})"
            )
            eb_flags += 1
        else:
            supporting.append(f"No significant secondary eclipse (SNR={sec_snr:.1f})")
    else:
        missing.append("secondary_eclipse")

    # 4. Transit shape & physical depth
    if shape.get("v_shape_ratio") is not None:
        available.append("transit_shape")
        v_rat = shape["v_shape_ratio"]
        if v_rat > 1.45:
            contradicting.append(f"V-shaped grazing profile (inner/outer ratio={v_rat:.2f})")
            eb_flags += 1
        else:
            supporting.append(f"U-shaped/flat-bottomed profile (inner/outer ratio={v_rat:.2f})")
    else:
        missing.append("transit_shape")

    if primary_depth_ppm > 30_000:
        contradicting.append(f"Very deep eclipse ({primary_depth_ppm:.0f} ppm > 3% stellar flux)")
        eb_flags += 1

    # 5. Pixel centroid shift (1D MOM_CENTR1/2)
    if centroid.get("available"):
        available.append("pixel_centroid_1d")
        c_sig = centroid["centroid_shift_sigma"]
        if c_sig >= 4.0:
            contradicting.append(
                f"In-transit centroid shift detected ({centroid['centroid_shift_px']:.5f} px, {c_sig:.1f} sigma)"
            )
            eb_flags += 1
        else:
            supporting.append(f"No significant centroid shift ({c_sig:.1f} sigma)")
    else:
        missing.append("pixel_centroid_1d")

    # Missing 2D TPF difference imaging is always noted for transparency
    missing.append("tpf_2d_difference_imaging")

    # Decision logic
    if eb_flags >= 2 or (eb_flags == 1 and (
        (secondary.get("available") and (secondary.get("secondary_snr") or 0) >= 5.0)
        or (odd_even.get("available") and (odd_even.get("odd_even_sigma") or 0) >= 5.0)
    )):
        assessment = "POSSIBLE_ECLIPSING_BINARY"
        confidence = min(0.95, 0.55 + 0.15 * eb_flags)
        explanation = "Signal exhibits eclipsing-binary or blend indicators (secondary eclipse, odd/even asymmetry, V-shape, or centroid shift)."
    elif artifact_flags >= 2 or (sde < 7.0 and bls_snr < 6.0):
        assessment = "POSSIBLE_INSTRUMENTAL_ARTIFACT"
        confidence = min(0.90, 0.50 + 0.15 * artifact_flags)
        explanation = "Detected periodic signal is weak or inconsistent across individual epochs, consistent with noise or instrumental systematics."
    elif len(available) >= 3 and eb_flags == 0 and artifact_flags == 0:
        assessment = "PLANETARY_TRANSIT_LIKE"
        confidence = 0.85
        explanation = "Periodic dip is consistent across transits with no significant secondary eclipse, odd/even asymmetry, or centroid shift."
    else:
        assessment = "INCONCLUSIVE"
        confidence = 0.45
        explanation = "Signal shows mixed or borderline diagnostics requiring higher-cadence photometry or 2D Target Pixel File vetting."

    return {
        "assessment": assessment,
        "confidence": round(confidence, 2),
        "eb_flag_count": eb_flags,
        "artifact_flag_count": artifact_flags,
        "supporting_evidence": supporting,
        "contradicting_evidence": contradicting,
        "available_diagnostics": available,
        "missing_diagnostics": missing,
        "explanation": explanation,
    }
