"""Unit & integration tests for NASA Exoplanet Archive service and Signal Matching engine."""

import pytest
import requests
from app import app, limiter
from services.exoplanet_archive import ExoplanetArchiveService
from services.signal_matching import (
    match_signal_to_catalog,
    match_signals_batch,
    normalize_epoch_to_bkjd,
)


@pytest.fixture
def client():
    app.config["TESTING"] = True
    limiter.reset()
    with app.test_client() as c:
        yield c


def test_archive_confirmed_candidate_fp_and_empty(monkeypatch):
    svc = ExoplanetArchiveService(cache_ttl_seconds=3600)

    def fake_query(adql):
        if "from cumulative where kepid=6922244" in adql:
            return [{
                "kepid": 6922244, "kepoi_name": "K00010.01", "kepler_name": "Kepler-8 b",
                "koi_disposition": "CONFIRMED", "koi_period": 3.522498, "koi_time0bk": 121.12,
                "koi_duration": 3.19, "koi_depth": 9145.7, "koi_prad": 15.87, "koi_teq": 1680.0,
                "koi_model_snr": 1741.5, "koi_score": 1.0, "koi_vet_stat": "Done", "koi_vet_date": "2018-08-16",
                "ra": 281.28, "dec": 42.45, "koi_kepmag": 13.56,
            }]
        if "from pscomppars" in adql:
            return [{
                "pl_name": "Kepler-8 b", "hostname": "Kepler-8", "pl_letter": "b",
                "pl_rade": 15.87, "pl_bmasse": 187.5, "pl_orbper": 3.5225,
                "pl_trandep": 0.91, "pl_trandur": 3.19, "pl_eqt": 1680.0,
                "sy_dist": 1021.87, "discoverymethod": "Transit", "disc_year": 2010,
            }]
        if "from cumulative where kepid=8552202" in adql:
            return [{
                "kepid": 8552202, "kepoi_name": "K00914.01", "kepler_name": None,
                "koi_disposition": "CANDIDATE", "koi_period": 3.886655,
            }]
        if "from cumulative where kepid=3554600" in adql:
            return [{
                "kepid": 3554600, "kepoi_name": "K00803.01", "kepler_name": None,
                "koi_disposition": "FALSE POSITIVE", "koi_period": 7.544039,
            }]
        return []

    monkeypatch.setattr(svc, "_run_tap_query", fake_query)

    r_conf = svc.get_target_archive(6922244)
    assert r_conf["archive_status"] == "ok"
    assert len(r_conf["confirmed_planets"]) == 1
    assert r_conf["confirmed_planets"][0]["pl_name"] == "Kepler-8 b"
    assert r_conf["koi_objects"][0]["disposition_label"] == "Confirmed Planet"

    # Cache hit check
    r_conf_cached = svc.get_target_archive(6922244)
    assert r_conf_cached["cached"] is True

    r_cand = svc.get_target_archive(8552202)
    assert r_cand["confirmed_planets"] == []
    assert r_cand["koi_objects"][0]["disposition_label"] == "Planet Candidate"

    r_fp = svc.get_target_archive(3554600)
    assert r_fp["koi_objects"][0]["disposition_label"] == "False Positive"

    r_empty = svc.get_target_archive(99999999)
    assert r_empty["archive_status"] == "no_records"
    assert r_empty["confirmed_planets"] == []
    assert r_empty["koi_objects"] == []


def test_archive_timeout_and_invalid_response(monkeypatch):
    svc = ExoplanetArchiveService()

    def raise_timeout(_):
        raise requests.exceptions.ReadTimeout("TAP timed out")

    monkeypatch.setattr(svc, "_run_tap_query", raise_timeout)
    res = svc.get_target_archive(11446443)
    assert res["archive_status"] == "unavailable"
    assert "unavailable" in res["warnings"][0].lower()

    def raise_bad_json(_):
        raise ValueError("Unexpected non-list response")

    monkeypatch.setattr(svc, "_run_tap_query", raise_bad_json)
    res2 = svc.get_target_archive(11446443)
    assert res2["archive_status"] == "unavailable"


def test_archive_endpoint_validation(client):
    r = client.get("/archive/target/0")
    assert r.status_code == 400


def test_signal_matching_outcomes_and_epoch_normalization():
    # BJD -> BKJD normalization check
    assert abs(normalize_epoch_to_bkjd(2454955.764, system="BJD") - 122.764) < 1e-4
    assert abs(normalize_epoch_to_bkjd(2454955.764, system="BKJD") - 122.764) < 1e-4  # auto-detect BJD > 2e6

    kois = [
        {"kepoi_name": "K00001.01", "kepler_name": "Kepler-1 b", "koi_disposition": "CONFIRMED", "disposition_label": "Confirmed Planet", "koi_period": 2.470613, "koi_time0bk": 122.764, "koi_duration": 1.74, "koi_depth": 14231.0},
        {"kepoi_name": "K00001.02", "kepler_name": None, "koi_disposition": "CANDIDATE", "disposition_label": "Planet Candidate", "koi_period": 12.0, "koi_time0bk": None, "koi_duration": None, "koi_depth": None},
    ]

    # 1. Exact 1:1 match
    m_exact = match_signal_to_catalog({"signal_id": "BLS-1", "detected_period_days": 2.4704, "detected_epoch_bkjd": 122.76, "sde": 20.9}, kois, baseline_days=44.4)
    assert m_exact["outcome"] == "EXACT_OR_STRONG_MATCH"
    assert m_exact["matched_object_id"] == "K00001.01"

    # 2. Harmonic 1:2 match
    m_harm = match_signal_to_catalog({"signal_id": "BLS-2", "detected_period_days": 6.0, "detected_epoch_bkjd": None, "sde": 15.0}, kois)
    assert m_harm["outcome"] == "POSSIBLE_HARMONIC_MATCH"
    assert m_harm["harmonic_ratio"] == "1:2"
    assert m_harm["matched_object_id"] == "K00001.02"

    # 3. No known match
    m_none = match_signal_to_catalog({"signal_id": "BLS-3", "detected_period_days": 5.123, "sde": 14.0}, kois)
    assert m_none["outcome"] == "NO_KNOWN_MATCH"

    # 4. Exact period with incompatible epoch -> POSSIBLE_MATCH (NOT EXACT_OR_STRONG_MATCH)
    m_bad_ep = match_signal_to_catalog({"signal_id": "BLS-4", "detected_period_days": 2.4704, "detected_epoch_bkjd": 124.0, "sde": 20.0}, kois)
    assert m_bad_ep["outcome"] == "POSSIBLE_MATCH"

    # 5. Exact period with missing epoch -> POSSIBLE_MATCH (NOT EXACT_OR_STRONG_MATCH)
    m_no_ep = match_signal_to_catalog({"signal_id": "BLS-5", "detected_period_days": 2.4704, "detected_epoch_bkjd": None, "sde": 20.0}, kois)
    assert m_no_ep["outcome"] == "POSSIBLE_MATCH"

    # 6. Multiple detected signals batch
    batch = match_signals_batch([
        {"signal_id": "BLS-1", "detected_period_days": 2.4704, "detected_epoch_bkjd": 2454955.764, "sde": 20.0},
        {"signal_id": "BLS-2", "detected_period_days": 19.5, "sde": 11.0},
    ], kois)
    assert len(batch) == 2
    assert batch[0]["outcome"] == "EXACT_OR_STRONG_MATCH"
    assert batch[1]["outcome"] == "NO_KNOWN_MATCH"


def test_coordinate_fallback_angular_separation_and_ambiguity(monkeypatch):
    from services.exoplanet_archive import angular_separation_arcsec
    # RA wraparound near 0/360
    sep_wrap = angular_separation_arcsec(359.9999, 10.0, 0.0001, 10.0)
    assert sep_wrap < 1.0

    svc = ExoplanetArchiveService()

    # Rejects nearby unrelated star at 5.0 arcsec away, accepts within 2.0 arcsec
    def fake_nearby_unrelated(adql):
        if "from cumulative" in adql:
            return [{"kepid": 11446443, "kepoi_name": "K00001.01", "kepler_name": "Kepler-1 b", "koi_disposition": "CONFIRMED", "ra": 286.80847, "dec": 49.316399}]
        if "pl_name in" in adql:
            return []
        if "from pscomppars" in adql:
            return [{"pl_name": "Unrelated Star b", "hostname": "Unrelated Star", "ra": 286.80847, "dec": 49.316399 + (5.0 / 3600.0)}]
        return []

    monkeypatch.setattr(svc, "_run_tap_query", fake_nearby_unrelated)
    res_unrel = svc.get_target_archive(11446443, force_refresh=True)
    assert res_unrel["confirmed_planets"] == []

    # Rejects ambiguous multiple distinct host stars within 2.0 arcsec
    def fake_ambiguous(adql):
        if "from cumulative" in adql:
            return [{"kepid": 11446443, "kepoi_name": "K00001.01", "kepler_name": "Kepler-1 b", "koi_disposition": "CONFIRMED", "ra": 286.80847, "dec": 49.316399}]
        if "pl_name in" in adql:
            return []
        if "from pscomppars" in adql:
            return [
                {"pl_name": "Host A b", "hostname": "Host A", "ra": 286.80847, "dec": 49.316399},
                {"pl_name": "Host B b", "hostname": "Host B", "ra": 286.80847, "dec": 49.316399 + (0.5 / 3600.0)},
            ]
        return []

    monkeypatch.setattr(svc, "_run_tap_query", fake_ambiguous)
    res_ambig = svc.get_target_archive(11446443, force_refresh=True)
    assert res_ambig["confirmed_planets"] == []
    assert any("rejected" in w.lower() for w in res_ambig["warnings"])
