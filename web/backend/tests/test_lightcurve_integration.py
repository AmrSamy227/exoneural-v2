"""Integration tests for Phase 6 async light-curve detection & vetting endpoints."""

import json
import time
import pytest
from app import app, lc_job_manager, limiter


@pytest.fixture
def client():
    app.config["TESTING"] = True
    limiter.reset()
    with app.test_client() as c:
        yield c


def _wait_for_terminal(client, job_id, timeout_s=30.0):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        r = client.get(f"/api/lightcurve/jobs/{job_id}")
        assert r.status_code == 200
        job = r.get_json()["job"]
        if job["status"] in ("COMPLETED", "FAILED"):
            return job
        time.sleep(0.3)
    pytest.fail(f"Job {job_id} did not reach terminal state within {timeout_s}s")


def test_analyze_validation_errors(client):
    r1 = client.post("/api/lightcurve/analyze", data="not json")
    assert r1.status_code == 400

    r2 = client.post("/api/lightcurve/analyze", data=json.dumps({"kepid": -5}), content_type="application/json")
    assert r2.status_code == 400

    r3 = client.get("/api/lightcurve/jobs/non-existent-id")
    assert r3.status_code == 404


def test_cached_kic_end_to_end_with_tpf_and_plots(client):
    # Force a fresh job using cached Kepler-1 b FITS + cached TPF
    r = client.post(
        "/api/lightcurve/analyze",
        data=json.dumps({"kepid": 11446443, "force_refresh": True}),
        content_type="application/json",
    )
    assert r.status_code == 202
    data = r.get_json()
    job_id = data["job_id"]
    assert data["status"] in ("PENDING", "RUNNING", "COMPLETED")

    # Submitting again without force_refresh reuses the job
    r_reuse = client.post(
        "/api/lightcurve/analyze",
        data=json.dumps({"kepid": 11446443, "force_refresh": False}),
        content_type="application/json",
    )
    assert r_reuse.status_code == 202
    assert r_reuse.get_json()["reused"] is True

    job = _wait_for_terminal(client, job_id, timeout_s=30.0)
    assert job["status"] == "COMPLETED"
    res = job["result"]
    assert res["kepid"] == 11446443
    assert abs(res["detection"]["detected_period_days"] - 2.4706) < 0.02
    assert res["vetting"]["assessment"] == "PLANETARY_TRANSIT_LIKE"
    assert res["diagnostics"]["tpf_2d"]["available"] is True
    assert len(res["series"]["folded_light_curve"]) > 50

    # Verify plot endpoint serves actual PNG bytes
    p_resp = client.get(res["plots"]["bls_diagnostics"])
    assert p_resp.status_code == 200
    assert p_resp.data[:4] == b"\x89PNG"


def test_cached_kic_missing_tpf_graceful(client):
    # Kepler-8 b (6922244) has cached LLC FITS but no cached TPF
    r = client.post(
        "/api/lightcurve/analyze",
        data=json.dumps({"kepid": 6922244, "force_refresh": True}),
        content_type="application/json",
    )
    assert r.status_code == 202
    job = _wait_for_terminal(client, r.get_json()["job_id"], timeout_s=30.0)
    assert job["status"] == "COMPLETED"
    res = job["result"]
    assert res["vetting"]["assessment"] == "PLANETARY_TRANSIT_LIKE"
    assert res["diagnostics"]["tpf_2d"]["available"] is False


def test_failed_fits_upload_transitions_to_failed(client, tmp_path):
    import io
    bad_file = (io.BytesIO(b"not a real fits file"), "broken.fits")
    r = client.post("/api/lightcurve/analyze", data={"file": bad_file}, content_type="multipart/form-data")
    assert r.status_code == 202
    job = _wait_for_terminal(client, r.get_json()["job_id"], timeout_s=15.0)
    assert job["status"] == "FAILED"
    assert job["error"]


def test_real_fits_upload_history_delete_and_persistence(client):
    import os
    from lightcurve_service import LightCurveJobManager

    fits_path = os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "..", "..", "experiments", "raw_lightcurve",
        "data", "raw", "kplr011446443", "kplr011446443-2009131105131_llc.fits"
    ))
    with open(fits_path, "rb") as fh:
        r = client.post(
            "/api/lightcurve/analyze",
            data={"file": (fh, "kplr011446443-2009131105131_llc.fits")},
            content_type="multipart/form-data",
        )
    assert r.status_code == 202
    job_id = r.get_json()["job_id"]
    job = _wait_for_terminal(client, job_id, timeout_s=30.0)
    assert job["status"] == "COMPLETED"
    assert abs(job["result"]["detection"]["detected_period_days"] - 2.470) < 0.02

    # History list contains summary fields
    list_resp = client.get("/api/lightcurve/jobs")
    assert list_resp.status_code == 200
    jobs = list_resp.get_json()["jobs"]
    matched = [j for j in jobs if j["job_id"] == job_id]
    assert len(matched) == 1
    assert matched[0]["n_signals"] >= 1
    assert matched[0]["assessment"] is not None

    # Simulate backend restart: new LightCurveJobManager on same SQLite DB
    restarted_mgr = LightCurveJobManager(db_path=lc_job_manager.db_path, jobs_output_dir=lc_job_manager.jobs_output_dir)
    persisted = restarted_mgr.get_job(job_id)
    assert persisted is not None
    assert persisted["status"] == "COMPLETED"
    assert persisted["result"]["detection"]["detected_period_days"] == job["result"]["detection"]["detected_period_days"]

    # Delete job
    del_resp = client.delete(f"/api/lightcurve/jobs/{job_id}")
    assert del_resp.status_code == 200
    assert client.get(f"/api/lightcurve/jobs/{job_id}").status_code == 404
