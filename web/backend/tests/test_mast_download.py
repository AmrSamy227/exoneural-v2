"""Unit tests for NASA MAST retrieval, retries, error classification, and logging."""

import logging
import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import requests
from astroquery.exceptions import RemoteServiceError

from lightcurve_service import LightCurveJobManager
from raw_lightcurve_src.mast_download import (
    MastRetrievalError,
    download_kepler_fits,
    query_kepler_llc_products,
)


def _mock_http_error(status_code: int, text: str = "Server error") -> requests.exceptions.HTTPError:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    err = requests.exceptions.HTTPError(f"HTTP {status_code}", response=resp)
    return err


def test_mast_remote_service_error_retries_and_logs(tmp_path, caplog):
    """STScI RemoteServiceError during query_criteria should retry, log traceback, and raise MastRetrievalError."""
    caplog.set_level(logging.ERROR)
    with patch("astroquery.mast.Observations.query_criteria") as mock_q, patch(
        "raw_lightcurve_src.mast_download.time.sleep"
    ) as mock_sleep:
        mock_q.side_effect = RemoteServiceError(
            "Request failed. If this problem persists, please notify archive[at]stsci.edu."
        )
        with pytest.raises(MastRetrievalError) as exc_info:
            query_kepler_llc_products(11446443, cache_path=str(tmp_path / "cache.json"), retries=3)

    assert exc_info.value.stage == "query_observations"
    assert exc_info.value.kepid == 11446443
    assert "archive[at]stsci.edu" in str(exc_info.value)
    assert mock_q.call_count == 3
    assert mock_sleep.call_count == 2
    assert any("stage=query_observations" in rec.message and rec.exc_info for rec in caplog.records)


def test_mast_empty_search_results_graceful(tmp_path):
    """Empty MAST observation list should fail gracefully without retrying."""
    with patch("astroquery.mast.Observations.query_criteria", return_value=[]) as mock_q, patch(
        "raw_lightcurve_src.mast_download.time.sleep"
    ) as mock_sleep:
        with pytest.raises(MastRetrievalError) as exc_info:
            download_kepler_fits(11446443, raw_dir=str(tmp_path / "raw"), retries=3)

    assert exc_info.value.stage == "empty_results"
    assert mock_q.call_count == 1
    assert mock_sleep.call_count == 0


def test_mast_successful_retrieval_and_cache(tmp_path):
    """Successful MAST query + download should write FITS file and mast_cache.json."""
    fake_products = [
        {
            "productFilename": "kplr011446443-2009131105131_llc.fits",
            "dataURI": "mast:KEPLER/url/test_llc.fits",
            "size": 12345,
            "obs_id": "kplr011446443_lc_Q01",
        }
    ]
    fake_resp = MagicMock()
    fake_resp.raise_for_status.return_value = None
    fake_resp.iter_content.return_value = [b"SIMPLE  =                    T" + b"0" * 15000]

    cache_path = str(tmp_path / "metadata" / "mast_cache.json")
    raw_dir = str(tmp_path / "raw")

    with patch("astroquery.mast.Observations.query_criteria", return_value=[{"obs_id": "1"}]), patch(
        "astroquery.mast.Observations.get_product_list", return_value=fake_products
    ), patch("raw_lightcurve_src.mast_download.requests.Session") as mock_session_cls:
        mock_get = mock_session_cls.return_value.__enter__.return_value.get
        mock_get.return_value = fake_resp
        paths = download_kepler_fits(11446443, raw_dir=raw_dir, cache_path=cache_path, max_quarters=1)

    assert len(paths) == 1
    assert os.path.exists(paths[0])
    assert os.path.exists(cache_path)
    assert mock_get.call_count == 1


def test_mast_http_503_retries_then_succeeds(tmp_path):
    """Transient HTTP 503 during FITS download should retry and succeed on recovery."""
    fake_products = [
        {
            "productFilename": "kplr011446443-2009131105131_llc.fits",
            "dataURI": "mast:KEPLER/url/test_llc.fits",
            "size": 12345,
            "obs_id": "kplr011446443_lc_Q01",
        }
    ]
    fail_resp = MagicMock()
    fail_resp.raise_for_status.side_effect = _mock_http_error(503, "Service Unavailable")

    ok_resp = MagicMock()
    ok_resp.raise_for_status.return_value = None
    ok_resp.iter_content.return_value = [b"FITS" * 4000]

    with patch("astroquery.mast.Observations.query_criteria", return_value=[{"obs_id": "1"}]), patch(
        "astroquery.mast.Observations.get_product_list", return_value=fake_products
    ), patch("raw_lightcurve_src.mast_download.requests.Session") as mock_session_cls, patch(
        "raw_lightcurve_src.mast_download.time.sleep"
    ) as mock_sleep:
        mock_get = mock_session_cls.return_value.__enter__.return_value.get
        mock_get.side_effect = [fail_resp, ok_resp]
        paths = download_kepler_fits(11446443, raw_dir=str(tmp_path / "raw"), retries=3)

    assert len(paths) == 1
    assert mock_get.call_count == 2
    assert mock_sleep.call_count == 1


def test_mast_http_404_no_retry_and_cleans_part_file(tmp_path):
    """Permanent HTTP 404 should not retry and must not leave .part files behind."""
    fake_products = [
        {
            "productFilename": "kplr011446443-2009131105131_llc.fits",
            "dataURI": "mast:KEPLER/url/missing.fits",
            "size": 12345,
            "obs_id": "kplr011446443_lc_Q01",
        }
    ]
    not_found_resp = MagicMock()
    not_found_resp.raise_for_status.side_effect = _mock_http_error(404, "Not Found")

    raw_dir = tmp_path / "raw"
    with patch("astroquery.mast.Observations.query_criteria", return_value=[{"obs_id": "1"}]), patch(
        "astroquery.mast.Observations.get_product_list", return_value=fake_products
    ), patch("raw_lightcurve_src.mast_download.requests.Session") as mock_session_cls, patch(
        "raw_lightcurve_src.mast_download.time.sleep"
    ) as mock_sleep:
        mock_get = mock_session_cls.return_value.__enter__.return_value.get
        mock_get.return_value = not_found_resp
        with pytest.raises(MastRetrievalError) as exc_info:
            download_kepler_fits(11446443, raw_dir=str(raw_dir), retries=3)

    assert exc_info.value.http_status == 404
    assert exc_info.value.stage == "fits_download"
    assert mock_get.call_count == 1
    assert mock_sleep.call_count == 0
    assert list((raw_dir / "kplr011446443").glob("*.part")) == []


def test_mast_network_timeout_and_job_failure_logging(tmp_path, caplog):
    """Network timeout during download should clean .part file, log traceback, and mark job FAILED."""
    caplog.set_level(logging.ERROR)
    fake_products = [
        {
            "productFilename": "kplr011446443-2009131105131_llc.fits",
            "dataURI": "mast:KEPLER/url/timeout.fits",
            "size": 12345,
            "obs_id": "kplr011446443_lc_Q01",
        }
    ]
    mgr = LightCurveJobManager(
        db_path=str(tmp_path / "jobs.db"),
        raw_data_dir=str(tmp_path / "raw"),
        jobs_output_dir=str(tmp_path / "outputs"),
        max_workers=1,
    )
    job = mgr.submit_kic_job(11446443, force_refresh=True)
    # Wait for background thread or run _run_kic_pipeline deterministically
    with patch("astroquery.mast.Observations.query_criteria", return_value=[{"obs_id": "1"}]), patch(
        "astroquery.mast.Observations.get_product_list", return_value=fake_products
    ), patch("raw_lightcurve_src.mast_download.requests.Session") as mock_session_cls, patch(
        "raw_lightcurve_src.mast_download.time.sleep"
    ):
        mock_session_cls.return_value.__enter__.return_value.get.side_effect = requests.exceptions.Timeout(
            "Read timed out"
        )
        mgr._run_kic_pipeline(job["job_id"], 11446443)

    stored = mgr.get_job(job["job_id"])
    assert stored is not None
    assert stored["status"] == "FAILED"
    assert stored["stage"] == "Failed"
    assert "timed out" in stored["error"].lower()
    assert any("failed at stage=fits_download" in rec.message and rec.exc_info for rec in caplog.records)


def test_scoped_portal_timeout_restored_on_error(tmp_path):
    """Astroquery portal timeout must be restored even when MAST query raises."""
    from astroquery.mast import Observations

    orig_timeout = Observations._portal_api_connection.TIMEOUT
    with patch("astroquery.mast.Observations.query_criteria") as mock_q, patch(
        "raw_lightcurve_src.mast_download.time.sleep"
    ):
        mock_q.side_effect = RuntimeError("Simulated MAST error")
        with pytest.raises(MastRetrievalError):
            query_kepler_llc_products(11446443, cache_path=str(tmp_path / "cache.json"), timeout=25, retries=1)

    assert Observations._portal_api_connection.TIMEOUT == orig_timeout


def test_cached_fits_not_redownloaded_when_second_file_retries(tmp_path):
    """Valid cached FITS files must not be re-downloaded when another quarter retries."""
    raw_dir = tmp_path / "raw"
    target_dir = raw_dir / "kplr011446443"
    target_dir.mkdir(parents=True)
    cached_file = target_dir / "kplr011446443-2009131105131_llc.fits"
    cached_file.write_bytes(b"CACHED_FITS" * 2000)

    fake_products = [
        {
            "productFilename": "kplr011446443-2009131105131_llc.fits",
            "dataURI": "mast:KEPLER/url/q1.fits",
            "size": 22000,
            "obs_id": "q1",
        },
        {
            "productFilename": "kplr011446443-2009166043257_llc.fits",
            "dataURI": "mast:KEPLER/url/q2.fits",
            "size": 22000,
            "obs_id": "q2",
        },
    ]
    fail_resp = MagicMock()
    fail_resp.raise_for_status.side_effect = _mock_http_error(502, "Bad Gateway")
    ok_resp = MagicMock()
    ok_resp.raise_for_status.return_value = None
    ok_resp.iter_content.return_value = [b"Q2_FITS" * 3000]

    with patch("astroquery.mast.Observations.query_criteria", return_value=[{"obs_id": "1"}]), patch(
        "astroquery.mast.Observations.get_product_list", return_value=fake_products
    ), patch("raw_lightcurve_src.mast_download.requests.Session") as mock_session_cls, patch(
        "raw_lightcurve_src.mast_download.time.sleep"
    ):
        mock_get = mock_session_cls.return_value.__enter__.return_value.get
        mock_get.side_effect = [fail_resp, ok_resp]
        paths = download_kepler_fits(11446443, raw_dir=str(raw_dir), max_quarters=2, retries=3)

    assert len(paths) == 2
    assert mock_get.call_count == 2  # q1 skipped (cached); q2 failed once then succeeded


def test_user_error_does_not_leak_internal_server_paths(tmp_path, caplog):
    """Generic OSError paths must be logged server-side, not leaked in user-facing error."""
    caplog.set_level(logging.ERROR)
    with patch("astroquery.mast.Observations.query_criteria") as mock_q, patch(
        "raw_lightcurve_src.mast_download.time.sleep"
    ):
        mock_q.side_effect = OSError("Missing bundle at /var/secret/internal/ca.crt")
        with pytest.raises(MastRetrievalError) as exc_info:
            query_kepler_llc_products(11446443, cache_path=str(tmp_path / "cache.json"), retries=1)

    assert "/var/secret/internal/ca.crt" not in str(exc_info.value)
    assert any("/var/secret/internal/ca.crt" in str(rec.exc_info[1]) for rec in caplog.records if rec.exc_info)
