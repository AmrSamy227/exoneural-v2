"""Tests for [PERF] instrumentation, cache hit/miss tracking, and scientific equivalence."""

import glob
import logging
import os
from unittest.mock import patch

from lightcurve_service import LightCurveJobManager
from raw_lightcurve_src.fits_loader import load_kepler_fits_list
from raw_lightcurve_src.vetting.pixel_centroid import analyze_pixel_centroids


def test_perf_instrumentation_and_cache_hit_logged(tmp_path, caplog):
    """Verify [PERF] stage timings, cpu_ms, and cache_hit are recorded for cached KIC 11446443."""
    caplog.set_level(logging.INFO)
    mgr = LightCurveJobManager(
        db_path=str(tmp_path / "jobs.db"),
        jobs_output_dir=str(tmp_path / "outputs"),
        max_workers=1,
    )
    job = mgr.submit_kic_job(11446443, force_refresh=True)
    with patch.object(
        mgr.archive_service,
        "get_target_archive",
        return_value={
            "target_id": 11446443,
            "hostname": "TrES-2",
            "confirmed_planets": [],
            "koi_objects": [],
            "archive_status": "ok",
            "cached": False,
            "warnings": [],
        },
    ):
        mgr._run_kic_pipeline(job["job_id"], 11446443)

    perf = mgr._last_perf.get(job["job_id"])
    assert perf is not None
    assert perf["mast"]["cache_hit"] is True
    for key in (
        "fits_loading_ms",
        "preprocessing_ms",
        "bls_ms",
        "feature_extraction_ms",
        "vetting_ms",
        "plot_generation_ms",
        "archive_matching_ms",
        "result_persistence_ms",
    ):
        assert perf["stages"][key] >= 0.0
    assert perf["total_ms"] > 0.0
    assert perf["cpu_ms"] >= 0.0

    perf_logs = [r.message for r in caplog.records if "[PERF]" in r.message and job["job_id"] in r.message]
    assert any("stage=bls" in m for m in perf_logs)
    assert any("stage=vetting" in m for m in perf_logs)
    assert any("stage=total" in m for m in perf_logs)


def test_preloaded_centroid_matches_fits_centroid_exactly():
    """Single-pass preloaded centroid DataFrame must produce identical results to re-opening FITS."""
    repo_raw = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "experiments", "raw_lightcurve", "data", "raw", "kplr011446443")
    )
    fits_paths = sorted(glob.glob(os.path.join(repo_raw, "*_llc.fits")))[:2]
    assert len(fits_paths) == 2

    raw_df, _ = load_kepler_fits_list(fits_paths)
    res_direct = analyze_pixel_centroids(fits_paths, period=2.4706, t0=122.7633, duration_hours=1.8)
    res_preloaded = analyze_pixel_centroids(
        fits_paths, period=2.4706, t0=122.7633, duration_hours=1.8, preloaded_df=raw_df
    )

    assert res_direct["available"] is True
    assert res_preloaded["available"] is True
    assert res_preloaded["centroid_shift_px"] == res_direct["centroid_shift_px"]
    assert res_preloaded["centroid_shift_sigma"] == res_direct["centroid_shift_sigma"]
    assert res_preloaded["dx_px"] == res_direct["dx_px"]
    assert res_preloaded["dy_px"] == res_direct["dy_px"]
