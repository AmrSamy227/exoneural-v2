"""
NASA Exoplanet Archive TAP Integration Service.
Queries `cumulative` (Kepler Objects of Interest) and `pscomppars` (Planetary Systems
Composite Parameters) via https://exoplanetarchive.ipac.caltech.edu/TAP/sync.
"""

from datetime import datetime, timezone
import logging
import math
import os
import threading
import time
from typing import Any, Dict, List, Optional
import requests

logger = logging.getLogger(__name__)

TAP_SYNC_URL = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"

CUMULATIVE_FIELDS = [
    "kepid",
    "kepoi_name",
    "kepler_name",
    "koi_disposition",
    "koi_period",
    "koi_time0bk",
    "koi_duration",
    "koi_depth",
    "koi_prad",
    "koi_teq",
    "koi_model_snr",
    "koi_score",
    "koi_vet_stat",
    "koi_vet_date",
    "ra",
    "dec",
    "koi_kepmag",
]

PSCOMPPARS_FIELDS = [
    "pl_name",
    "hostname",
    "pl_letter",
    "pl_rade",
    "pl_bmasse",
    "pl_orbper",
    "pl_trandep",
    "pl_trandur",
    "pl_eqt",
    "sy_dist",
    "discoverymethod",
    "disc_year",
    "ra",
    "dec",
]

MAX_COORD_MATCH_ARCSEC = 2.0


def angular_separation_arcsec(ra1_deg: float, dec1_deg: float, ra2_deg: float, dec2_deg: float) -> float:
    """Spherical great-circle angular separation in arcseconds (haversine formula)."""
    ra1, dec1 = math.radians(ra1_deg), math.radians(dec1_deg)
    ra2, dec2 = math.radians(ra2_deg), math.radians(dec2_deg)
    dra = ra2 - ra1
    ddec = dec2 - dec1
    a = math.sin(ddec / 2.0) ** 2 + math.cos(dec1) * math.cos(dec2) * math.sin(dra / 2.0) ** 2
    c = 2.0 * math.asin(min(1.0, math.sqrt(max(0.0, a))))
    return math.degrees(c) * 3600.0

DISPOSITION_LABELS = {
    "CONFIRMED": "Confirmed Planet",
    "CANDIDATE": "Planet Candidate",
    "FALSE POSITIVE": "False Positive",
    "NOT DISPOSITIONED": "Not Yet Classified",
}


def _sanitize_tls_env() -> None:
    for key in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "SSL_CERT_FILE"):
        val = os.environ.get(key)
        if val and not os.path.exists(val):
            del os.environ[key]


def _clean_val(val: Any) -> Any:
    if val is None or val == "":
        return None
    if isinstance(val, float) and (val != val):  # NaN check
        return None
    return val


class ExoplanetArchiveService:
    """Queries and caches NASA Exoplanet Archive records for Kepler KIC targets."""

    def __init__(
        self,
        tap_url: str = TAP_SYNC_URL,
        connect_timeout: float = 8.0,
        read_timeout: float = 15.0,
        cache_ttl_seconds: int = 3600,
    ):
        self.tap_url = tap_url
        self.timeout = (connect_timeout, read_timeout)
        self.cache_ttl_seconds = cache_ttl_seconds
        self._cache: Dict[int, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    def _run_tap_query(self, adql: str) -> List[Dict[str, Any]]:
        _sanitize_tls_env()
        resp = requests.get(
            self.tap_url,
            params={"query": adql, "format": "json"},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list):
            raise ValueError("Unexpected non-list response from NASA Exoplanet Archive TAP API")
        return data

    def _normalize_koi(self, row: Dict[str, Any]) -> Dict[str, Any]:
        raw_disp = (_clean_val(row.get("koi_disposition")) or "NOT DISPOSITIONED").upper()
        return {
            "kepid": _clean_val(row.get("kepid")),
            "kepoi_name": _clean_val(row.get("kepoi_name")),
            "kepler_name": _clean_val(row.get("kepler_name")),
            "koi_disposition": raw_disp,
            "disposition_label": DISPOSITION_LABELS.get(raw_disp, "Not Yet Classified"),
            "koi_period": _clean_val(row.get("koi_period")),
            "koi_time0bk": _clean_val(row.get("koi_time0bk")),
            "koi_duration": _clean_val(row.get("koi_duration")),
            "koi_depth": _clean_val(row.get("koi_depth")),
            "koi_prad": _clean_val(row.get("koi_prad")),
            "koi_teq": _clean_val(row.get("koi_teq")),
            "koi_model_snr": _clean_val(row.get("koi_model_snr")),
            "koi_score": _clean_val(row.get("koi_score")),
            "koi_vet_stat": _clean_val(row.get("koi_vet_stat")),
            "koi_vet_date": _clean_val(row.get("koi_vet_date")),
            "ra": _clean_val(row.get("ra")),
            "dec": _clean_val(row.get("dec")),
            "koi_kepmag": _clean_val(row.get("koi_kepmag")),
        }

    def _normalize_planet(self, row: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "pl_name": _clean_val(row.get("pl_name")),
            "hostname": _clean_val(row.get("hostname")),
            "pl_letter": _clean_val(row.get("pl_letter")),
            "pl_rade": _clean_val(row.get("pl_rade")),
            "pl_bmasse": _clean_val(row.get("pl_bmasse")),
            "pl_orbper": _clean_val(row.get("pl_orbper")),
            "pl_trandep": _clean_val(row.get("pl_trandep")),
            "pl_trandur": _clean_val(row.get("pl_trandur")),
            "pl_eqt": _clean_val(row.get("pl_eqt")),
            "sy_dist": _clean_val(row.get("sy_dist")),
            "discoverymethod": _clean_val(row.get("discoverymethod")),
            "disc_year": _clean_val(row.get("disc_year")),
            "ra": _clean_val(row.get("ra")),
            "dec": _clean_val(row.get("dec")),
        }

    def get_target_archive(self, kepid: int, force_refresh: bool = False) -> Dict[str, Any]:
        kepid_int = int(kepid)
        if kepid_int <= 0:
            raise ValueError("KIC ID must be a positive integer")

        now_mono = time.monotonic()
        with self._lock:
            cached = self._cache.get(kepid_int)
            if cached and not force_refresh and (now_mono - cached["_cached_at"]) < self.cache_ttl_seconds:
                payload = dict(cached["data"])
                payload["cached"] = True
                return payload

        retrieved_at = datetime.now(timezone.utc).isoformat()
        warnings: List[str] = []

        try:
            q_cum = f"select {','.join(CUMULATIVE_FIELDS)} from cumulative where kepid={kepid_int}"
            cum_rows = self._run_tap_query(q_cum)
        except Exception as exc:
            logger.warning("NASA Archive cumulative query failed for KIC %d: %s", kepid_int, exc)
            return {
                "target_id": kepid_int,
                "source": "NASA Exoplanet Archive (TAP)",
                "retrieved_at": retrieved_at,
                "confirmed_planets": [],
                "koi_objects": [],
                "hostname": None,
                "kepmag": None,
                "archive_status": "unavailable",
                "cached": False,
                "warnings": [f"NASA Exoplanet Archive unavailable: {exc}"],
            }

        koi_objects = [self._normalize_koi(r) for r in cum_rows]
        confirmed_planets: List[Dict[str, Any]] = []
        hostname: Optional[str] = None
        kepmag: Optional[float] = next((k["koi_kepmag"] for k in koi_objects if k["koi_kepmag"] is not None), None)

        kepler_names = sorted({k["kepler_name"] for k in koi_objects if k.get("kepler_name")})
        has_confirmed_koi = any(k["koi_disposition"] == "CONFIRMED" for k in koi_objects)

        if kepler_names or has_confirmed_koi:
            try:
                ps_rows: List[Dict[str, Any]] = []
                if kepler_names:
                    in_clause = ",".join("'" + n.replace("'", "''") + "'" for n in kepler_names)
                    q_ps = f"select {','.join(PSCOMPPARS_FIELDS)} from pscomppars where pl_name in ({in_clause})"
                    ps_rows = self._run_tap_query(q_ps)

                # Fallback for alias names (e.g. Kepler-1 b -> TrES-2 b) using spherical angular separation
                if not ps_rows and koi_objects:
                    ra0 = koi_objects[0].get("ra")
                    dec0 = koi_objects[0].get("dec")
                    if ra0 is not None and dec0 is not None:
                        box_deg = 0.002  # prefilter box; strict angular filter applied below
                        cos_dec = max(0.1, abs(math.cos(math.radians(dec0))))
                        dra_deg = min(1.0, box_deg / cos_dec)
                        ra_low = (ra0 - dra_deg) % 360.0
                        ra_high = (ra0 + dra_deg) % 360.0
                        if ra_low <= ra_high:
                            ra_cond = f"ra between {ra_low} and {ra_high}"
                        else:
                            ra_cond = f"(ra >= {ra_low} or ra <= {ra_high})"
                        dec_low = max(-90.0, dec0 - box_deg)
                        dec_high = min(90.0, dec0 + box_deg)
                        q_cone = (
                            f"select {','.join(PSCOMPPARS_FIELDS)} from pscomppars "
                            f"where {ra_cond} and dec between {dec_low} and {dec_high}"
                        )
                        raw_cone = self._run_tap_query(q_cone)
                        within_radius = []
                        for row in raw_cone:
                            r_ra = _clean_val(row.get("ra"))
                            r_dec = _clean_val(row.get("dec"))
                            if r_ra is None or r_dec is None:
                                continue
                            sep = angular_separation_arcsec(ra0, dec0, float(r_ra), float(r_dec))
                            if sep <= MAX_COORD_MATCH_ARCSEC:
                                row_copy = dict(row)
                                row_copy["_sep_arcsec"] = round(sep, 4)
                                within_radius.append(row_copy)

                        distinct_hosts = {r.get("hostname") for r in within_radius if r.get("hostname")}
                        if len(distinct_hosts) > 1:
                            warnings.append(
                                f"Coordinate fallback rejected: {len(distinct_hosts)} distinct host stars found within {MAX_COORD_MATCH_ARCSEC} arcsec of ({ra0:.5f}, {dec0:.5f})."
                            )
                        elif within_radius:
                            ps_rows = within_radius
                            seps = sorted({r["_sep_arcsec"] for r in within_radius})
                            warnings.append(
                                f"Confirmed planet matched in pscomppars via spherical angular separation ({seps[0]:.4f} arcsec from KOI ({ra0:.5f}, {dec0:.5f})); primary discovery name differs from Kepler alias."
                            )

                confirmed_planets = [self._normalize_planet(r) for r in ps_rows]
                if confirmed_planets:
                    hostname = confirmed_planets[0].get("hostname")
            except Exception as exc:
                logger.warning("NASA Archive pscomppars query failed for KIC %d: %s", kepid_int, exc)
                warnings.append(f"Confirmed planet details from pscomppars unavailable: {exc}")

        if not koi_objects and not confirmed_planets:
            archive_status = "no_records"
        else:
            archive_status = "ok"

        result = {
            "target_id": kepid_int,
            "source": "NASA Exoplanet Archive (TAP: cumulative, pscomppars)",
            "retrieved_at": retrieved_at,
            "confirmed_planets": confirmed_planets,
            "koi_objects": koi_objects,
            "hostname": hostname,
            "kepmag": kepmag,
            "archive_status": archive_status,
            "cached": False,
            "warnings": warnings,
        }

        with self._lock:
            self._cache[kepid_int] = {"_cached_at": now_mono, "data": dict(result)}

        return result
