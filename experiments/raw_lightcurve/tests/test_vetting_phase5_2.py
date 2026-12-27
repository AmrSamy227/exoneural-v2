"""Unit and synthetic tests for Phase 5.2 event-level stats, bootstrap TPF, and 6-class taxonomy."""

import os
import sys
import numpy as np
from astropy.io import fits

EXP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if EXP_DIR not in sys.path:
    sys.path.insert(0, EXP_DIR)

from src.vetting.odd_even_v2 import analyze_odd_even_event_level
from src.vetting.tpf_analysis_v2 import analyze_tpf_with_bootstrap
from src.vetting.taxonomy_vetting import run_taxonomy_vetting


def test_event_level_odd_even_unequal_events_and_correlated_noise():
    rng = np.random.default_rng(123)
    t = np.arange(0.0, 45.0, 0.02)
    period, t0, dur_h = 3.0, 1.0, 2.4
    ep = np.round((t - t0) / period).astype(int)
    in_tr = np.abs((t - t0) - ep * period) <= 0.5 * (dur_h / 24.0)

    # Correlated per-event depth jitter (~500 ppm) around 10,000 ppm, plus tiny OOT scatter (80 ppm)
    flux = 1.0 + rng.normal(0.0, 0.00008, len(t))
    for e in np.unique(ep[in_tr]):
        if e == 4:
            continue  # Skip one even event -> unequal odd vs even event count
        m = (ep == e) & in_tr
        jitter = rng.normal(0.0, 0.0005)
        flux[m] -= (0.010 + jitter)

    res = analyze_odd_even_event_level(t, flux, period, t0, dur_h)
    assert res["available"] is True
    assert res["n_odd_events"] != res["n_even_events"]
    assert res["event_uncertainty_ppm"] > res["cadence_uncertainty_ppm"]
    assert res["event_odd_even_sigma"] < 3.0


def test_tpf_bootstrap_off_target_and_saturated(tmp_path):
    n = 200
    t = np.linspace(0.0, 10.0, n)
    period, t0, dur_h = 2.5, 1.0, 2.4
    in_tr = np.abs(((t - t0 + 0.5 * period) % period) - 0.5 * period) <= 0.5 * (dur_h / 24.0)
    yy, xx = np.mgrid[0:6, 0:6]

    # Target star at (2,2), background eclipsing star at (4,2)
    target_psf = 5000.0 * np.exp(-((xx - 2.0)**2 + (yy - 2.0)**2) / 1.0)
    bg_psf = 800.0 * np.exp(-((xx - 4.0)**2 + (yy - 2.0)**2) / 1.0)
    rng = np.random.default_rng(9)
    cube = np.broadcast_to(target_psf + bg_psf, (n, 6, 6)).copy() + rng.normal(0.0, 2.0, (n, 6, 6))
    cube[in_tr] -= 0.5 * bg_psf  # Dimming occurs at (4,2), shifted +2 px from target

    p_off = str(tmp_path / "off_target.fits")
    hdr = fits.PrimaryHDU()
    hdr.header["KEPMAG"] = 14.5
    hdr.header["QUARTER"] = 2
    tbl = fits.BinTableHDU.from_columns([
        fits.Column(name="TIME", format="D", array=t),
        fits.Column(name="SAP_QUALITY", format="J", array=np.zeros(n, dtype=int)),
        fits.Column(name="FLUX", format="36E", dim="(6,6)", array=cube.astype(np.float32)),
    ])
    ap = fits.ImageHDU(np.ones((6, 6), dtype=np.int32))
    fits.HDUList([hdr, tbl, ap]).writeto(p_off, overwrite=True)

    res = analyze_tpf_with_bootstrap(p_off, period, t0, dur_h, n_boot=50, seed=42)
    assert res["available"] is True
    assert res["tpf_shift_px"] > 1.0
    assert res["tpf_shift_sigma"] > 3.0
    assert res["saturated_pixels"] is False

    # Saturated bright star check
    hdr.header["KEPMAG"] = 9.5
    p_sat = str(tmp_path / "saturated.fits")
    fits.HDUList([hdr, tbl, ap]).writeto(p_sat, overwrite=True)
    res_sat = analyze_tpf_with_bootstrap(p_sat, period, t0, dur_h, n_boot=30, seed=42)
    assert res_sat["saturated_pixels"] is True


def test_taxonomy_six_classes():
    base_cons = {"available": True, "n_transits_measured": 10, "positive_depth_fraction": 1.0, "depth_cv": 0.1}
    base_oe = {"available": True, "event_odd_even_sigma": 0.5, "event_uncertainty_ppm": 100.0, "odd_depth_ppm": 5000.0, "even_depth_ppm": 4950.0}
    no_sec = {"available": True, "secondary_snr": 1.5, "secondary_to_primary_ratio": 0.01, "secondary_depth_ppm": 50.0}
    u_shape = {"v_shape_ratio": 1.1}
    on_tpf = {"available": True, "tpf_shift_px": 0.08, "tpf_uncertainty_px": 0.1, "tpf_shift_sigma": 0.8, "saturated_pixels": False}
    off_tpf = {"available": True, "tpf_shift_px": 0.65, "tpf_uncertainty_px": 0.15, "tpf_shift_sigma": 4.2, "saturated_pixels": False}
    on_c1d = {"available": True, "centroid_shift_px": 0.0001, "centroid_shift_sigma": 0.5}

    # 1. Off-target contaminant (centroid offset, NO EB indicators)
    c_off = run_taxonomy_vetting(15.0, 20.0, 500.0, 3.0, 14.0, base_oe, no_sec, u_shape, on_c1d, off_tpf, base_cons)
    assert c_off["assessment"] == "POSSIBLE_OFF_TARGET_CONTAMINANT"

    # 2. Background eclipsing binary (centroid offset + V-shape + stellar secondary)
    eb_sec = {"available": True, "secondary_snr": 8.0, "secondary_to_primary_ratio": 0.3, "secondary_depth_ppm": 3000.0, "best_secondary_phase": 0.5}
    c_beb = run_taxonomy_vetting(30.0, 50.0, 10000.0, 3.0, 14.0, base_oe, eb_sec, {"v_shape_ratio": 1.6}, on_c1d, off_tpf, base_cons)
    assert c_beb["assessment"] == "POSSIBLE_BACKGROUND_ECLIPSING_BINARY"

    # 3. On-target eclipsing binary
    c_eb = run_taxonomy_vetting(30.0, 50.0, 10000.0, 3.0, 14.0, base_oe, eb_sec, {"v_shape_ratio": 1.6}, on_c1d, on_tpf, base_cons)
    assert c_eb["assessment"] == "POSSIBLE_ECLIPSING_BINARY"

    # 4. Planetary transit-like (even with planetary occultation)
    plan_sec = {"available": True, "secondary_snr": 12.0, "secondary_to_primary_ratio": 0.018, "secondary_depth_ppm": 120.0, "best_secondary_phase": 0.5}
    c_pl = run_taxonomy_vetting(20.0, 100.0, 6600.0, 3.5, 12.5, base_oe, plan_sec, u_shape, on_c1d, on_tpf, base_cons)
    assert c_pl["assessment"] == "PLANETARY_TRANSIT_LIKE"

    # 5. Conflicting / single borderline indicator -> INCONCLUSIVE
    c_inc = run_taxonomy_vetting(15.0, 20.0, 5000.0, 3.0, 14.0, base_oe, no_sec, {"v_shape_ratio": 1.55}, on_c1d, {"available": False}, base_cons)
    assert c_inc["assessment"] == "INCONCLUSIVE"
