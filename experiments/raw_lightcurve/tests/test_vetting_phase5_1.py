"""Unit tests for Phase 5.1 calibrated vetting and 2D TPF difference-image analysis."""

import os
import sys
import numpy as np
from astropy.io import fits

EXP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if EXP_DIR not in sys.path:
    sys.path.insert(0, EXP_DIR)

from src.vetting.calibrated_vetting import classify_secondary_eclipse, run_calibrated_vetting
from src.vetting.tpf_analysis import analyze_tpf_difference_image


def test_secondary_eclipse_planetary_vs_stellar():
    # Hot Jupiter thermal/reflected occultation (<5% ratio, <500 ppm)
    plan_sec = classify_secondary_eclipse(
        {"available": True, "secondary_snr": 12.0, "secondary_to_primary_ratio": 0.018, "secondary_depth_ppm": 120.0, "best_secondary_phase": 0.50},
        primary_depth_ppm=6600.0,
    )
    assert plan_sec["category"] == "planetary_occultation_candidate"
    assert plan_sec["eb_suspicion"] is False

    # Stellar companion secondary eclipse
    eb_sec = classify_secondary_eclipse(
        {"available": True, "secondary_snr": 9.4, "secondary_to_primary_ratio": 0.25, "secondary_depth_ppm": 3500.0, "best_secondary_phase": 0.50},
        primary_depth_ppm=14000.0,
    )
    assert eb_sec["category"] == "stellar_secondary_candidate"
    assert eb_sec["eb_suspicion"] is True


def test_bright_star_and_long_cadence_calibration():
    # Mimics Kepler-1 b: odd_even_sigma=7.36 but only 1.6% relative diff, bright star Kp=11.3
    res = run_calibrated_vetting(
        sde=20.9, bls_snr=172.8, primary_depth_ppm=12571.0, duration_hours=1.2, kepmag=11.3,
        odd_even={"available": True, "odd_even_sigma": 7.36, "odd_depth_ppm": 12637.0, "even_depth_ppm": 12437.0},
        secondary={"available": True, "secondary_snr": 2.4, "secondary_to_primary_ratio": 0.0026, "secondary_depth_ppm": 32.0},
        shape={"v_shape_ratio": 1.28},
        centroid_1d={"available": True, "centroid_shift_sigma": 4.18, "centroid_shift_px": 0.00026},
        tpf_2d={"available": True, "tpf_shift_px": 0.04, "tpf_shift_sigma": 1.2},
        consistency={"available": True, "n_transits_measured": 18, "positive_depth_fraction": 1.0, "depth_cv": 0.07},
    )
    assert res["assessment"] == "PLANETARY_TRANSIT_LIKE"
    assert res["bright_star_saturation_caution"] is True


def test_conflicting_evidence_yields_inconclusive():
    # Single borderline EB indicator (e.g. V-shape only, no secondary, no centroid shift)
    res = run_calibrated_vetting(
        sde=15.0, bls_snr=30.0, primary_depth_ppm=5000.0, duration_hours=3.0, kepmag=13.5,
        odd_even={"available": True, "odd_even_sigma": 0.5, "odd_depth_ppm": 5000.0, "even_depth_ppm": 4980.0},
        secondary={"available": True, "secondary_snr": 1.5, "secondary_to_primary_ratio": 0.01, "secondary_depth_ppm": 50.0},
        shape={"v_shape_ratio": 1.55},
        centroid_1d={"available": True, "centroid_shift_sigma": 0.4, "centroid_shift_px": 0.0001},
        tpf_2d={"available": False},
        consistency={"available": True, "n_transits_measured": 10, "positive_depth_fraction": 1.0, "depth_cv": 0.1},
    )
    assert res["assessment"] == "INCONCLUSIVE"


def test_tpf_difference_image_synthetic_and_missing(tmp_path):
    # Missing file
    miss = analyze_tpf_difference_image(str(tmp_path / "missing.fits"), 2.0, 1.0, 2.0)
    assert miss["available"] is False

    # Synthetic 5x5 TPF with centered transit (no shift)
    n = 240
    t = np.linspace(0.0, 10.0, n)
    period, t0, dur_h = 2.5, 1.0, 2.4
    phase = ((t - t0 + 0.5 * period) % period) - 0.5 * period
    in_tr = np.abs(phase) <= 0.5 * (dur_h / 24.0)

    yy, xx = np.mgrid[0:5, 0:5]
    psf = 1000.0 * np.exp(-((xx - 2.0)**2 + (yy - 2.0)**2) / 1.2)
    cube = np.broadcast_to(psf, (n, 5, 5)).copy()
    cube[in_tr] -= 0.05 * psf  # Transit on target star at (2,2)

    tpf_path = str(tmp_path / "synth_tpf.fits")
    primary = fits.PrimaryHDU()
    primary.header["KEPMAG"] = 13.0
    primary.header["QUARTER"] = 1
    tbl = fits.BinTableHDU.from_columns([
        fits.Column(name="TIME", format="D", array=t),
        fits.Column(name="SAP_QUALITY", format="J", array=np.zeros(n, dtype=int)),
        fits.Column(name="FLUX", format="25E", dim="(5,5)", array=cube.astype(np.float32)),
    ])
    ap = fits.ImageHDU(np.ones((5, 5), dtype=np.int32))
    fits.HDUList([primary, tbl, ap]).writeto(tpf_path, overwrite=True)

    res = analyze_tpf_difference_image(tpf_path, period, t0, dur_h)
    assert res["available"] is True
    assert res["tpf_shift_px"] < 0.05
