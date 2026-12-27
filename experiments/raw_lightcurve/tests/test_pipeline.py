"""Unit and synthetic signal tests for the raw light-curve pipeline (isolated from NASA benchmark)."""

import os
import sys
import numpy as np
import pandas as pd
import pytest
from astropy.io import fits

EXP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if EXP_DIR not in sys.path:
    sys.path.insert(0, EXP_DIR)

from src.fits_loader import load_single_kepler_fits
from src.preprocessing import preprocess_light_curve
from src.transit_search import run_bls_search
from src.feature_extraction import extract_transit_features
from src.validation import evaluate_period_recovery
from src.mast_download import format_kic_target


def _write_synthetic_kepler_fits(path: str, time: np.ndarray, flux: np.ndarray, quality: np.ndarray) -> None:
    primary = fits.PrimaryHDU()
    primary.header["KEPLERID"] = 99999999
    primary.header["OBJECT"] = "SYNTHETIC-TEST"
    primary.header["TELESCOP"] = "Kepler"
    primary.header["QUARTER"] = 1

    cols = [
        fits.Column(name="TIME", format="D", array=time),
        fits.Column(name="PDCSAP_FLUX", format="D", array=flux),
        fits.Column(name="PDCSAP_FLUX_ERR", format="D", array=np.full_like(flux, 1e-4)),
        fits.Column(name="SAP_FLUX", format="D", array=flux),
        fits.Column(name="SAP_QUALITY", format="J", array=quality),
    ]
    tbl = fits.BinTableHDU.from_columns(cols)
    tbl.header["BJDREFI"] = 2454833.0
    fits.HDUList([primary, tbl]).writeto(path, overwrite=True)


def test_kic_formatting():
    assert format_kic_target(11446443) == "kplr011446443"


def test_fits_loading_and_quality_filtering(tmp_path):
    n = 400
    t = np.linspace(100.0, 110.0, n)
    flux = np.ones(n) * 10000.0
    qual = np.zeros(n, dtype=np.int64)
    qual[10:15] = 16  # Bad quality cadences
    flux[20] = np.nan  # Missing measurement
    flux[25] = 50000.0  # Positive cosmic-ray spike

    fpath = str(tmp_path / "synth_llc.fits")
    _write_synthetic_kepler_fits(fpath, t, flux, qual)

    df, meta = load_single_kepler_fits(fpath)
    assert meta["kepid"] == 99999999
    assert len(df) == n

    clean, stats = preprocess_light_curve(df, savgol_window_cadences=51)
    assert stats["n_quality_rejected"] == 5
    assert stats["n_invalid_rejected"] == 1
    assert stats["n_upper_outliers_rejected"] >= 1
    assert np.all(np.isfinite(clean["detrended_flux"]))


def test_synthetic_bls_period_recovery():
    """Controlled synthetic transit test (clearly labeled synthetic, separate from NASA data)."""
    rng = np.random.default_rng(42)
    t = np.arange(0.0, 90.0, 0.02043)  # ~30-min Kepler cadence over 90 days
    true_period = 4.25
    true_duration = 0.14  # days (~3.36 hrs)
    true_depth = 0.01  # 10,000 ppm
    t0 = 1.5

    # Smooth stellar variability + Gaussian noise + periodic box transit
    stellar_trend = 1.0 + 0.002 * np.sin(2 * np.pi * t / 12.0)
    noise = rng.normal(0.0, 0.0005, size=len(t))
    phase = ((t - t0 + 0.5 * true_period) % true_period) - 0.5 * true_period
    in_transit = np.abs(phase) <= 0.5 * true_duration
    flux = stellar_trend + noise
    flux[in_transit] -= true_depth

    raw_df = pd.DataFrame({
        "time": t,
        "pdcsap_flux": flux * 10000.0,
        "sap_flux": flux * 10000.0,
        "quality": np.zeros(len(t), dtype=int),
    })

    clean_df, _ = preprocess_light_curve(raw_df, savgol_window_cadences=97)
    bls_res = run_bls_search(clean_df["time"].values, clean_df["detrended_flux"].values, min_period=0.5, max_period=15.0)
    feats = extract_transit_features(clean_df["time"].values, clean_df["detrended_flux"].values, bls_res)
    val = evaluate_period_recovery(feats["detected_period_days"], true_period)

    assert val["period_recovered"] is True
    assert val["harmonic_match"] == "exact_1x"
    assert abs(feats["detected_period_days"] - true_period) < 0.02
    assert feats["sde"] > 5.0
    assert 7000.0 <= feats["bls_depth_ppm"] <= 12000.0
