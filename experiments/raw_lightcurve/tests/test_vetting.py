"""Unit and synthetic tests for Phase 5 transit vetting diagnostics (isolated from NASA benchmark)."""

import os
import sys
import numpy as np
import pytest

EXP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if EXP_DIR not in sys.path:
    sys.path.insert(0, EXP_DIR)

from src.vetting.odd_even import analyze_odd_even_transits
from src.vetting.secondary_eclipse import search_secondary_eclipse
from src.vetting.transit_shape import analyze_transit_shape
from src.vetting.pixel_centroid import analyze_pixel_centroids
from src.vetting.signal_consistency import analyze_signal_consistency
from src.vetting.vetting_engine import run_vetting_assessment


def test_odd_even_detects_alternating_depths():
    rng = np.random.default_rng(7)
    t = np.arange(0.0, 60.0, 0.02)
    period, dur, t0 = 3.0, 0.12, 1.0
    flux = 1.0 + rng.normal(0.0, 0.0003, len(t))
    ep = np.round((t - t0) / period).astype(int)
    in_tr = np.abs((t - t0) - ep * period) <= 0.5 * dur
    flux[in_tr & (ep % 2 == 1)] -= 0.010  # 10,000 ppm odd
    flux[in_tr & (ep % 2 == 0)] -= 0.004  # 4,000 ppm even

    res = analyze_odd_even_transits(t, flux, period, t0, dur * 24.0)
    assert res["available"] is True
    assert res["odd_even_sigma"] > 10.0


def test_secondary_eclipse_detection():
    rng = np.random.default_rng(11)
    t = np.arange(0.0, 60.0, 0.02)
    period, dur, t0 = 4.0, 0.15, 0.5
    flux = 1.0 + rng.normal(0.0, 0.0003, len(t))
    p01 = ((t - t0) / period) % 1.0
    hd = 0.5 * (dur / period)
    in_pri = np.abs(((p01 + 0.5) % 1.0) - 0.5) <= hd
    in_sec = np.abs(p01 - 0.5) <= hd
    flux[in_pri] -= 0.012
    flux[in_sec] -= 0.003

    res = search_secondary_eclipse(t, flux, period, t0, dur * 24.0, primary_depth_ppm=12000.0)
    assert res["available"] is True
    assert abs(res["best_secondary_phase"] - 0.5) < 0.03
    assert res["secondary_snr"] > 5.0


def test_transit_shape_u_vs_v():
    t = np.arange(0.0, 40.0, 0.01)
    period, dur, t0 = 4.0, 0.2, 1.0
    phase = ((t - t0 + 0.5 * period) % period) - 0.5 * period
    in_tr = np.abs(phase) <= 0.5 * dur

    # Flat U-shape
    f_u = np.ones_like(t)
    f_u[in_tr] = 0.99
    res_u = analyze_transit_shape(t, f_u, period, t0, dur * 24.0)
    assert res_u["shape_class"] == "U-shaped"

    # Sharp V-shape
    f_v = np.ones_like(t)
    f_v[in_tr] = 1.0 - 0.02 * (1.0 - np.abs(phase[in_tr]) / (0.5 * dur))
    res_v = analyze_transit_shape(t, f_v, period, t0, dur * 24.0)
    assert res_v["shape_class"] == "V-shaped"
    assert res_v["v_shape_ratio"] > 1.45


def test_missing_pixel_centroid_graceful(tmp_path):
    from astropy.io import fits
    p = str(tmp_path / "no_centroid.fits")
    t = np.linspace(0, 10, 100)
    tbl = fits.BinTableHDU.from_columns([
        fits.Column(name="TIME", format="D", array=t),
        fits.Column(name="SAP_QUALITY", format="J", array=np.zeros(100, dtype=int)),
    ])
    fits.HDUList([fits.PrimaryHDU(), tbl]).writeto(p, overwrite=True)
    res = analyze_pixel_centroids([p], period=2.0, t0=1.0, duration_hours=2.0)
    assert res["available"] is False


def test_vetting_engine_rules_and_inconclusive():
    planetary = run_vetting_assessment(
        sde=18.0, bls_snr=50.0, primary_depth_ppm=8000.0,
        odd_even={"available": True, "odd_even_sigma": 0.5},
        secondary={"available": True, "secondary_snr": 1.2, "secondary_to_primary_ratio": 0.01},
        shape={"v_shape_ratio": 1.05},
        centroid={"available": True, "centroid_shift_sigma": 0.8, "centroid_shift_px": 0.0002},
        consistency={"available": True, "n_transits_measured": 10, "positive_depth_fraction": 1.0, "depth_cv": 0.1},
    )
    assert planetary["assessment"] == "PLANETARY_TRANSIT_LIKE"

    eb = run_vetting_assessment(
        sde=40.0, bls_snr=120.0, primary_depth_ppm=15000.0,
        odd_even={"available": True, "odd_even_sigma": 6.5, "odd_depth_ppm": 15000.0, "even_depth_ppm": 10000.0},
        secondary={"available": True, "secondary_snr": 8.0, "secondary_to_primary_ratio": 0.25, "best_secondary_phase": 0.5},
        shape={"v_shape_ratio": 1.6},
        centroid={"available": False},
        consistency={"available": True, "n_transits_measured": 8, "positive_depth_fraction": 1.0, "depth_cv": 0.2},
    )
    assert eb["assessment"] == "POSSIBLE_ECLIPSING_BINARY"

    inconclusive = run_vetting_assessment(
        sde=9.0, bls_snr=8.0, primary_depth_ppm=500.0,
        odd_even={"available": False},
        secondary={"available": False},
        shape={"v_shape_ratio": None},
        centroid={"available": False},
        consistency={"available": True, "n_transits_measured": 3, "positive_depth_fraction": 1.0, "depth_cv": 0.2},
    )
    assert inconclusive["assessment"] == "INCONCLUSIVE"
    assert "odd_even_depth" in inconclusive["missing_diagnostics"]
